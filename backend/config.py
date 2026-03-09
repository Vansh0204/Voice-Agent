"""
Central configuration for the 2Care AI Voice Agent.
All secrets are sourced from environment variables (.env file).
"""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # ── API Keys ────────────────────────────────────────────────────────────
    openai_api_key: str = ""
    deepgram_api_key: str = ""
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""

    # ── Redis ────────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379"
    session_ttl_seconds: int = 1800       # 30 min in-session TTL
    patient_profile_ttl_seconds: int = 0  # 0 = no TTL (permanent)

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = "sqlite:///./2care.db"

    # ── LLM ──────────────────────────────────────────────────────────────────
    llm_provider: str = "gemini"
    llm_model: str = "gpt-4o"
    google_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    llm_temperature: float = 0.2
    llm_max_tokens: int = 512

    # ── STT ──────────────────────────────────────────────────────────────────
    deepgram_model: str = "nova-2"
    deepgram_language: str = "multi"       # multi-language detection
    deepgram_sample_rate: int = 16000
    deepgram_encoding: str = "linear16"

    # ── TTS ──────────────────────────────────────────────────────────────────
    tts_provider: str = "deepgram"         # "deepgram" or "elevenlabs"
    deepgram_tts_model: str = "aura-asteria-en"
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"  # Rachel (multilingual)
    elevenlabs_model_id: str = "eleven_multilingual_v2"

    # ── Server ───────────────────────────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"

    # ── Audio ─────────────────────────────────────────────────────────────────
    audio_chunk_size: int = 8192
    silence_threshold_ms: int = 700       # ms of silence before VAD end

    # ── Feature flags ────────────────────────────────────────────────────────
    enable_redis: bool = True
    enable_latency_logging: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
