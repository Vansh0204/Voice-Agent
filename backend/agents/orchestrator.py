"""
Main LLM orchestration agent, optimized for ultra-low latency (<450ms).
Uses the modern google-genai SDK and aggressive yielding.
"""

import asyncio
import os
import time
from typing import AsyncIterator, Optional, List, Dict, Any

from google import genai
from google.genai import types

from backend.config import settings
from backend.agents.prompts import get_system_prompt
from backend.agents.tools.definitions import TOOLS
from backend.agents.tools.executor import ToolExecutor
from backend.memory.session import SessionMemory
from backend.memory.persistent import PersistentMemory
from backend.utils.latency import LatencyTracker
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class VoiceAgent:
    """
    LLM orchestrator using Gemini 2.0/2.5 for voice interactions.
    
    Optimized for:
    1. First-word delivery (aggressive yielding)
    2. Connection pre-warming
    3. Minimal tool overhead
    """

    def __init__(
        self,
        session_id: str,
        memory: SessionMemory,
        persistent: PersistentMemory,
        executor: ToolExecutor,
        patient_id: int,
    ):
        self.session_id = session_id
        self.memory = memory
        self.persistent = persistent
        self.executor = executor
        self.patient_id = patient_id
        
        # Configure Gemini Client
        api_key = getattr(settings, "google_api_key", "")
        if not api_key:
            api_key = os.environ.get("GOOGLE_API_KEY", "")
        
        self.client = genai.Client(api_key=api_key)
        self.model_id = settings.gemini_model or "gemini-1.5-flash" 
        
        self._interrupted = False
        self._turn = 0
        self._history = []
        
        # Map TOOLS to Gemini format
        self.gemini_tools = [
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=t["function"]["name"],
                        description=t["function"]["description"],
                        parameters=t["function"]["parameters"]
                    ) for t in TOOLS
                ]
            )
        ]
        
        # Safety settings (unrestrictive for speed)
        self.safety_settings = [
            types.SafetySetting(category="HATE_SPEECH", threshold="BLOCK_NONE"),
            types.SafetySetting(category="HARASSMENT", threshold="BLOCK_NONE"),
            types.SafetySetting(category="SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
            types.SafetySetting(category="DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
        ]

        # Context pre-fetch
        profile = self.persistent.get_patient_profile(patient_id)
        history = self.persistent.get_appointment_history(patient_id)
        self._cached_context = f"Profile: {profile}, History: {history}"

    def interrupt(self):
        """Signal to stop current response generation."""
        self._interrupted = True

    async def warm_up(self) -> None:
        """Pre-warm Gemini connection to avoid cold-start TTFT."""
        try:
            # Send a tiny prompt to warm up the session
            stream = await self.client.aio.models.generate_content_stream(
                model=self.model_id,
                contents=["hi"],
                config=types.GenerateContentConfig(max_output_tokens=1)
            )
            async for _ in stream:
                break
            logger.info("gemini_warm_up_complete")
        except Exception as e:
            logger.warning("gemini_warm_up_failed", extra={"error": str(e)})

    async def respond(
        self, 
        user_text: str, 
        tracker: LatencyTracker
    ) -> AsyncIterator[str]:
        """
        Processes user input and streams response sentences.
        Yields as soon as 1-2 words are ready for TTS.
        """
        self._interrupted = False
        self._turn += 1
        language = self.memory.get_language()
        
        # Append user turn
        self._history.append(types.Content(role="user", parts=[types.Part(text=user_text)]))
        
        # Optimized config
        config = types.GenerateContentConfig(
            system_instruction=get_system_prompt(language, self._cached_context),
            tools=self.gemini_tools,
            temperature=0.0,
        )

        try:
            response_stream = await self.client.aio.models.generate_content_stream(
                model=self.model_id,
                contents=self._history,
                config=config
            )

            current_text_buffer = ""
            full_response_text = ""
            first_yield_done = False
            first_token_marked = False

            async for chunk in response_stream:
                if self._interrupted:
                    logger.info("gemini_interrupted", extra={"session": self.session_id})
                    break

                # Mark first token latency
                if not first_token_marked:
                    tracker.mark("llm_first_token")
                    first_token_marked = True

                # Check for tool calls first
                tool_calls = chunk.candidates[0].content.parts
                tool_calls = [p.function_call for p in tool_calls if p.function_call]
                
                if tool_calls:
                    # Execute tool call loop
                    tool_response_parts = []
                    for tc in tool_calls:
                        logger.info("tool_call", extra={"tool_name": tc.name, "tool_args": tc.args})
                        result = self.executor.execute(tc.name, tc.args)
                        tool_response_parts.append(types.Part(
                            function_response=types.FunctionResponse(
                                name=tc.name,
                                response={"result": result}
                            )
                        ))
                    
                    # Add call and response to history
                    self._history.append(types.Content(role="model", parts=[types.Part(function_call=tc) for tc in tool_calls]))
                    self._history.append(types.Content(role="user", parts=tool_response_parts))
                    
                    # Recursive call for follow-up (staying in the same respond() turn)
                    async for next_sentence in self.respond("(tool_executed)", tracker):
                        yield next_sentence
                    return

                # Handle text streaming
                for part in chunk.candidates[0].content.parts:
                    if part.text:
                        delta = part.text
                        current_text_buffer += delta
                        full_response_text += delta
                        
                        # Ultra-aggressive yielding: 
                        # 1. First word immediately
                        # 2. Or any punctuation
                        words = current_text_buffer.split()
                        if (not first_yield_done and len(words) >= 1) or any(c in delta for c in ".!?।\n"):
                            text_to_yield = current_text_buffer.strip()
                            if text_to_yield:
                                yield text_to_yield
                                first_yield_done = True
                                current_text_buffer = ""

            # Yield remaining buffer
            if current_text_buffer.strip():
                yield current_text_buffer.strip()

            # Persist assistant response
            if full_response_text:
                self._history.append(types.Content(role="model", parts=[types.Part(text=full_response_text)]))

        except Exception as e:
            logger.error("gemini_error_v2", extra={"error": str(e), "session": self.session_id})
            yield "I'm sorry, I ran into an issue. Please try again."

    async def respond_campaign(
        self,
        user_text: str,
        tracker: LatencyTracker
    ) -> AsyncIterator[str]:
        """Similar to respond but for outbound calls."""
        # For now, reuse same core logic
        async for s in self.respond(user_text, tracker):
            yield s
