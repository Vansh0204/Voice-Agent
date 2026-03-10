"""
Cross-session (persistent) memory for patient profiles and appointment history.
Backed by Redis Hashes with optional TTL.
"""

import json
from typing import Any, Optional
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class PersistentMemory:
    """
    Stores and retrieves patient-level data that survives across sessions.

    Redis key layout:
      patient:{patient_id}:profile   — Hash: language, name, phone, notes
      patient:{patient_id}:history   — JSON list of last 5 appointment summaries
      campaign:{campaign_id}         — JSON campaign metadata
    """

    def __init__(self, redis_client=None):
        self._redis = redis_client

    # ── Patient profile ───────────────────────────────────────────────────────

    def save_patient_profile(self, patient_id: int, data: dict) -> None:
        if not self._redis:
            return
        key = f"patient:{patient_id}:profile"
        try:
            self._redis.hset(key, mapping={k: json.dumps(v) for k, v in data.items()})
        except Exception as e:
            logger.warning("redis_profile_write_failed", extra={"error": str(e)})

    def get_patient_profile(self, patient_id: int) -> dict:
        if not self._redis:
            return {}
        key = f"patient:{patient_id}:profile"
        try:
            raw = self._redis.hgetall(key)
            return {k.decode(): json.loads(v) for k, v in raw.items()}
        except Exception as e:
            logger.warning("redis_profile_read_failed", extra={"error": str(e)})
            return {}

    def set_language_preference(self, patient_id: int, language: str) -> None:
        if not self._redis:
            return
        try:
            self._redis.hset(f"patient:{patient_id}:profile", "language", json.dumps(language))
        except Exception as e:
            logger.warning("redis_lang_pref_failed", extra={"error": str(e)})

    def get_language_preference(self, patient_id: int) -> str:
        profile = self.get_patient_profile(patient_id)
        return profile.get("language", "en")

    # ── Appointment history ───────────────────────────────────────────────────

    def append_appointment_summary(self, patient_id: int, summary: dict) -> None:
        """Prepend new appointment summary; keep last 5."""
        if not self._redis:
            return
        key = f"patient:{patient_id}:history"
        try:
            raw = self._redis.get(key)
            history: list = json.loads(raw) if raw else []
            history.insert(0, summary)
            history = history[:5]
            self._redis.set(key, json.dumps(history))
        except Exception as e:
            logger.warning("redis_history_write_failed", extra={"error": str(e)})

    def get_appointment_history(self, patient_id: int) -> list[dict]:
        if not self._redis:
            return []
        key = f"patient:{patient_id}:history"
        try:
            raw = self._redis.get(key)
            return json.loads(raw) if raw else []
        except Exception as e:
            logger.warning("redis_history_read_failed", extra={"error": str(e)})
            return []

    # ── Campaign tracking ─────────────────────────────────────────────────────

    def save_campaign(self, campaign_id: str, data: dict) -> None:
        if not self._redis:
            return
        try:
            self._redis.set(f"campaign:{campaign_id}", json.dumps(data))
        except Exception as e:
            logger.warning("redis_campaign_write_failed", extra={"error": str(e)})

    def get_campaign(self, campaign_id: str) -> Optional[dict]:
        if not self._redis:
            return None
        try:
            raw = self._redis.get(f"campaign:{campaign_id}")
            return json.loads(raw) if raw else None
        except Exception as e:
            logger.warning("redis_campaign_read_failed", extra={"error": str(e)})
            return None
