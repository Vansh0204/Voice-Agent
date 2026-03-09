"""
Client for ElevenLabs Conversational AI (Managed Agent).
Handles WebSocket connection, audio streaming, and event processing.
"""

import asyncio
import json
import websockets
import base64
from typing import AsyncIterator, Callable, Optional
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)

class ElevenLabsManagedAgent:
    """
    Wrapper for ElevenLabs Conversational AI WebSocket.
    """

    def __init__(
        self,
        agent_id: str,
        on_transcript: Optional[Callable[[str, bool], None]] = None,
        on_agent_response: Optional[Callable[[str], None]] = None,
    ):
        self.agent_id = agent_id
        self.api_key = settings.elevenlabs_api_key
        self.on_transcript = on_transcript
        self.on_agent_response = on_agent_response
        self._ws = None
        self._url = f"wss://api.elevenlabs.io/v1/convai/conversation?agent_id={agent_id}"

    async def __aenter__(self):
        headers = {}
        if self.api_key:
            headers["xi-api-key"] = self.api_key
        
        self._ws = await websockets.connect(self._url, additional_headers=headers)
        logger.info("elevenlabs_agent_connected", extra={"agent_id": self.agent_id})
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._ws:
            await self._ws.close()
            logger.info("elevenlabs_agent_disconnected")

    async def send_audio(self, audio_chunk: bytes):
        """Send raw audio bytes to ElevenLabs."""
        if not self._ws:
            return
        
        # Audio must be base64 encoded for the JSON protocol if not using binary
        # Actually, ElevenLabs Agents support a binary protocol or JSON.
        # For simplicity and robustness with their current API, we'll follow their JSON event structure.
        
        payload = {
            "user_audio_chunk": base64.b64encode(audio_chunk).decode("utf-8")
        }
        await self._ws.send(json.dumps(payload))

    async def listen(self) -> AsyncIterator[bytes]:
        """
        Listen for events from ElevenLabs and yield audio chunks.
        Also triggers callbacks for transcripts and text responses.
        """
        async for message in self._ws:
            data = json.loads(message)
            msg_type = data.get("type")

            if msg_type == "audio":
                # ElevenLabs sends audio as base64 in the "audio" event under "audio_base_64"
                chunk_b64 = data.get("audio_event", {}).get("audio_base_64")
                if chunk_b64:
                    yield base64.b64decode(chunk_b64)

            elif msg_type == "user_transcript":
                transcript = data.get("user_transcription_event", {}).get("user_transcript")
                if self.on_transcript:
                    self.on_transcript(transcript, True)

            elif msg_type == "agent_response":
                text = data.get("agent_response_event", {}).get("agent_response")
                if self.on_agent_response:
                    self.on_agent_response(text)
            
            elif msg_type == "interruption":
                logger.info("agent_interrupted_by_user")
                # Handle interruption if needed (e.g., clear local audio buffers)

            elif msg_type == "error":
                logger.error("elevenlabs_agent_error", extra={"error": data})
