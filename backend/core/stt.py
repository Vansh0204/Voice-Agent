"""
Deepgram streaming STT integration.

Opens a persistent WebSocket to Deepgram; forwards raw PCM audio chunks
and yields final transcripts as they arrive.

Latency note:
  Deepgram Nova-2 typically returns the final transcript within 100–200ms
  of speech offset. We mark `stt_final` in LatencyTracker on every final.
"""

import asyncio
import json
from typing import AsyncIterator, Callable, Optional
import websockets
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)

DEEPGRAM_URL = (
    "wss://api.deepgram.com/v1/listen"
    "?model=nova-2"
    "&language=en"
    "&encoding=linear16"
    "&sample_rate=16000"
    "&endpointing=150"
    "&interim_results=true"
)


class DeepgramSTT:
    """
    Streaming STT via Deepgram WebSocket.

    Usage:
        async with DeepgramSTT(on_transcript=callback) as stt:
            await stt.send(audio_bytes)
    """

    def __init__(
        self,
        on_transcript: Callable[[str, float], None],
        language: str = "multi",
        on_language_detected: Optional[Callable[[str], None]] = None,
        on_vad_event: Optional[Callable[[str, float], None]] = None,
    ):
        self.on_transcript = on_transcript
        self.language = language
        self.on_language_detected = on_language_detected
        self.on_vad_event = on_vad_event
        self._ws = None
        self._recv_task: Optional[asyncio.Task] = None
        self._last_send_time = 0

    async def _connect(self):
        url = DEEPGRAM_URL
        headers = {"Authorization": f"Token {settings.deepgram_api_key}"}
        try:
            self._ws = await websockets.connect(url, additional_headers=headers)
        except websockets.exceptions.InvalidStatus as e:
            raise e
        except Exception as e:
            raise e
        
        if self._recv_task:
            self._recv_task.cancel()
        self._recv_task = asyncio.create_task(self._receive_loop())
        logger.info("deepgram_stt_connected")

    async def __aenter__(self):
        await self._connect()
        return self

    async def __aexit__(self, *_):
        if self._ws:
            try:
                await self._ws.send(json.dumps({"type": "CloseStream"}))
                await self._ws.close()
            except Exception:
                pass
        if self._recv_task:
            self._recv_task.cancel()

    async def send(self, audio_chunk: bytes) -> None:
        """Forward a raw PCM chunk to Deepgram."""
        try:
            if self._ws is None:
                await self._connect()
            await self._ws.send(audio_chunk)
            self._last_send_time = asyncio.get_event_loop().time()
        except (websockets.exceptions.ConnectionClosed, AttributeError):
            try:
                await self._connect()
                await self._ws.send(audio_chunk)
            except Exception as e:
                logger.error("deepgram_send_error", extra={"error": str(e)})

    async def _receive_loop(self) -> None:
        """Parse Deepgram messages and fire the transcript callback."""
        try:
            async for raw_msg in self._ws:
                try:
                    msg = json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue

                msg_type = msg.get("type", "")
                if msg_type == "Results":
                    channel = msg.get("channel", {})
                    alternatives = channel.get("alternatives", [])
                    if not alternatives:
                        continue
                    transcript = alternatives[0].get("transcript", "").strip()
                    confidence = alternatives[0].get("confidence", 0.0)
                    is_final = msg.get("is_final", False)

                    # Only fire if we have a confident transcript
                    if is_final and transcript and len(transcript) > 1:
                        if self.on_language_detected:
                            detected_lang = msg.get("metadata", {}).get("language", "")
                            if detected_lang:
                                self.on_language_detected(detected_lang)
                        self.on_transcript(transcript, confidence)

                elif msg_type == "SpeechStarted":
                    if self.on_vad_event:
                        self.on_vad_event("start", asyncio.get_event_loop().time())
                elif msg_type == "SpeechFinished":
                    if self.on_vad_event:
                        self.on_vad_event("end", asyncio.get_event_loop().time())
                elif msg_type == "Metadata":
                    logger.info("deepgram_metadata", extra={"metadata": msg})

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("deepgram_recv_error", extra={"error": str(e)})
