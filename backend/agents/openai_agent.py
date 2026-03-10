"""
OpenAI-based voice agent orchestrator.
Uses GPT-4o-mini for ultra-low latency tool execution and response generation.
"""

import asyncio
from typing import AsyncIterator, List, Dict, Any, Optional
import json
import time

from openai import AsyncOpenAI
from backend.config import settings
from backend.agents.prompts import get_system_prompt
from backend.agents.tools.definitions import TOOLS
from backend.agents.tools.executor import ToolExecutor
from backend.memory.session import SessionMemory
from backend.memory.persistent import PersistentMemory
from backend.utils.latency import LatencyTracker
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class OpenAIVoiceAgent:
    """
    LLM orchestrator using OpenAI GPT-4o models.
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
        
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model_id = settings.llm_model or "gpt-4o-mini"
        
        self._interrupted = False
        self._turn = 0
        self._history = []
        
        # Tools in OpenAI format
        self.tools = []
        for t in TOOLS:
            self.tools.append({
                "type": "function",
                "function": {
                    "name": t["function"]["name"],
                    "description": t["function"]["description"],
                    "parameters": t["function"]["parameters"]
                }
            })

        # Context pre-fetch
        profile = self.persistent.get_patient_profile(patient_id)
        history = self.persistent.get_appointment_history(patient_id)
        self._cached_context = f"Profile: {profile}, History: {history}"

    def interrupt(self):
        self._interrupted = True

    async def warm_up(self) -> None:
        """OpenAI connections are generally fast, but we can do a dummy call."""
        try:
            await self.client.chat.completions.create(
                model=self.model_id,
                messages=[{"role": "user", "content": "hi"}],
                max_tokens=1
            )
            logger.info("openai_warm_up_complete")
        except Exception as e:
            logger.warning("openai_warm_up_failed", extra={"error": str(e)})

    async def respond(
        self, 
        user_text: str, 
        tracker: LatencyTracker
    ) -> AsyncIterator[str]:
        self._interrupted = False
        self._turn += 1
        language = self.memory.get_language()
        
        if user_text != "(tool_executed)":
            self._history.append({"role": "user", "content": user_text})
        
        system_prompt = get_system_prompt(language, self._cached_context)
        messages = [{"role": "system", "content": system_prompt}] + self._history

        try:
            response = await self.client.chat.completions.create(
                model=self.model_id,
                messages=messages,
                tools=self.tools,
                tool_choice="auto",
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                stream=True
            )

            current_text_buffer = ""
            full_response_text = ""
            first_yield_done = False
            first_token_marked = False
            
            tool_calls_dict = {}

            async for chunk in response:
                if self._interrupted:
                    break
                
                if not first_token_marked:
                    tracker.mark("llm_first_token")
                    first_token_marked = True

                deltas = chunk.choices[0].delta
                
                # Handle Tool Calls
                if deltas.tool_calls:
                    for tc in deltas.tool_calls:
                        if tc.index not in tool_calls_dict:
                            tool_calls_dict[tc.index] = {"id": tc.id, "name": "", "arguments": ""}
                        if tc.function.name:
                            tool_calls_dict[tc.index]["name"] += tc.function.name
                        if tc.function.arguments:
                            tool_calls_dict[tc.index]["arguments"] += tc.function.arguments

                # Handle Text
                if deltas.content:
                    delta = deltas.content
                    current_text_buffer += delta
                    full_response_text += delta
                    
                    if not first_yield_done and len(current_text_buffer.split()) >= 1:
                        yield current_text_buffer.strip()
                        first_yield_done = True
                        current_text_buffer = ""
                    elif any(c in delta for c in ".!?।\n"):
                        yield current_text_buffer.strip()
                        current_text_buffer = ""

            if current_text_buffer.strip():
                yield current_text_buffer.strip()

            if full_response_text:
                self._history.append({"role": "assistant", "content": full_response_text})

            # Execute tool calls if any
            if tool_calls_dict:
                tool_output_messages = []
                self._history.append({
                    "role": "assistant", 
                    "tool_calls": [
                        {
                            "id": v["id"],
                            "type": "function",
                            "function": {"name": v["name"], "arguments": v["arguments"]}
                        } for v in tool_calls_dict.values()
                    ]
                })

                for v in tool_calls_dict.values():
                    try:
                        args = json.loads(v["arguments"])
                        result = self.executor.execute(v["name"], args)
                        tool_output_messages.append({
                            "role": "tool",
                            "tool_call_id": v["id"],
                            "name": v["name"],
                            "content": result
                        })
                    except Exception as e:
                        logger.error("openai_tool_parse_error", extra={"error": str(e)})

                self._history.extend(tool_output_messages)
                
                # Recursive call for follow-up
                async for next_sentence in self.respond("(tool_executed)", tracker):
                    yield next_sentence

        except Exception as e:
            logger.error("openai_error", extra={"error": str(e)})
            yield "I'm sorry, I'm having trouble connecting to my brain."

    async def respond_campaign(self, user_text: str, tracker: LatencyTracker) -> AsyncIterator[str]:
        async for s in self.respond(user_text, tracker):
            yield s
