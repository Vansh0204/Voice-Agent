"""
TTS pipeline supporting Deepgram Aura and ElevenLabs.

Both providers stream audio chunks, enabling sentence-level pipelining:
  LLM generates text → TTS starts synthesizing → audio streamed instantly.

Latency note:
  Deepgram Aura: ~80–150ms first-chunk latency.
  ElevenLabs multilingual_v2: ~150–250ms (better voice quality for Hindi/Tamil).
"""

import asyncio
import httpx
from typing import AsyncIterator, Optional
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Global client for connection reuse with HTTP/2 enabled for lower latency
_http_client = httpx.AsyncClient(timeout=30, http2=True)


# ── Deepgram TTS ──────────────────────────────────────────────────────────────

DEEPGRAM_TTS_URL = "https://api.deepgram.com/v1/speak"

DEEPGRAM_VOICE_MAP = {
    "en": "aura-asteria-en",
    "hi": "aura-asteria-en",   # Deepgram doesn't have Hindi TTS; fallback to ElevenLabs
    "ta": "aura-asteria-en",
}


async def deepgram_tts_stream(text: str, language: str = "en") -> AsyncIterator[bytes]:
    """Stream MP3 audio from Deepgram Aura TTS."""
    model = DEEPGRAM_VOICE_MAP.get(language, "aura-asteria-en")
    url = f"{DEEPGRAM_TTS_URL}?model={model}&encoding=linear16&sample_rate=16000"
    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type": "application/json",
    }
    async with _http_client.stream(
        "POST", url, headers=headers, json={"text": text}
    ) as resp:
        resp.raise_for_status()
        async for chunk in resp.aiter_bytes(chunk_size=2048):
            if chunk:
                yield chunk


# ── ElevenLabs TTS ────────────────────────────────────────────────────────────

ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"


async def elevenlabs_tts_stream(text: str, language: str = "en") -> AsyncIterator[bytes]:
    """Stream MP3 audio from ElevenLabs multilingual_v2."""
    url = ELEVENLABS_URL.format(voice_id=settings.elevenlabs_voice_id)
    headers = {
        "xi-api-key": settings.elevenlabs_api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "model_id": settings.elevenlabs_model_id,
        "voice_settings": {"stability": 0.4, "similarity_boost": 0.8},
    }
    async with _http_client.stream("POST", url, headers=headers, json=payload) as resp:
        resp.raise_for_status()
        async for chunk in resp.aiter_bytes(chunk_size=2048):
            if chunk:
                yield chunk


# ── Unified TTS interface ─────────────────────────────────────────────────────

async def synthesize(text: str, language: str = "en") -> AsyncIterator[bytes]:
    """
    Route TTS to the best provider for the given language.
    Hindi and Tamil use ElevenLabs multilingual_v2 for better voice quality.
    Falls back to Deepgram if ElevenLabs key not set.
    """
    use_elevenlabs = (
        language in ("hi", "ta") and settings.elevenlabs_api_key
    ) or settings.tts_provider == "elevenlabs"

    if use_elevenlabs:
        logger.info("tts_provider", extra={"provider": "elevenlabs", "language": language})
        async for chunk in elevenlabs_tts_stream(text, language):
            yield chunk
    else:
        logger.info("tts_provider", extra={"provider": "deepgram", "language": language})
        async for chunk in deepgram_tts_stream(text, language):
            yield chunk


async def warm_up() -> None:
    """Pre-warm TTS connection to avoid cold-start latency."""
    try:
        # Send a tiny request to warm up the HTTP/2 connection
        async for _ in deepgram_tts_stream("hi", "en"):
            break
        logger.info("tts_warm_up_complete")
    except Exception as e:
        logger.warning("tts_warm_up_failed", extra={"error": str(e)})
