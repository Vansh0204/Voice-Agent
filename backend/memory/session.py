"""
In-session memory: tracks conversation state for one active call.
Stored in Redis with TTL; falls back to in-process dict if Redis unavailable.
"""

import json
from typing import Any, Optional
from backend.config import settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class SessionMemory:
    """
    Manages live conversation state for a single voice session.

    Keys stored (all under namespace  session:{session_id}):
      turns          — list of {"role": "user"|"assistant", "content": str}
      intent         — current booking intent dict (doctor_id, slot_id, etc.)
      patient_id     — resolved patient ID
      language       — detected language code ("en"|"hi"|"ta")
      pending_confirm — awaiting confirmation? bool
    """

    NS = "session"
    MAX_TURNS = 20  # keep last 20 turns in context

    def __init__(self, session_id: str, redis_client=None):
        self.session_id = session_id
        self._redis = redis_client
        self._local: dict[str, Any] = {
            "turns": [],
            "intent": {},
            "patient_id": None,
            "language": "en",
            "pending_confirm": False,
        }

    def _key(self, field: str) -> str:
        return f"{self.NS}:{self.session_id}:{field}"

    def _save(self, field: str, value: Any) -> None:
        if self._redis:
            try:
                self._redis.setex(
                    self._key(field),
                    settings.session_ttl_seconds,
                    json.dumps(value),
                )
                return
            except Exception as e:
                logger.warning("redis_write_failed", extra={"error": str(e)})
        self._local[field] = value

    def _load(self, field: str) -> Any:
        if self._redis:
            try:
                raw = self._redis.get(self._key(field))
                if raw is not None:
                    return json.loads(raw)
            except Exception as e:
                logger.warning("redis_read_failed", extra={"error": str(e)})
        return self._local.get(field)

    # ── Public API ────────────────────────────────────────────────────────────

    def add_turn(self, role: str, content: str) -> None:
        turns = self._load("turns") or []
        turns.append({"role": role, "content": content})
        if len(turns) > self.MAX_TURNS:
            turns = turns[-self.MAX_TURNS:]
        self._save("turns", turns)

    def get_turns(self) -> list[dict]:
        return self._load("turns") or []

    def set_intent(self, intent: dict) -> None:
        self._save("intent", intent)

    def get_intent(self) -> dict:
        return self._load("intent") or {}

    def update_intent(self, **kwargs) -> None:
        intent = self.get_intent()
        intent.update(kwargs)
        self.set_intent(intent)

    def set_language(self, lang: str) -> None:
        self._save("language", lang)
        self._local["language"] = lang

    def get_language(self) -> str:
        return self._load("language") or "en"

    def set_patient_id(self, patient_id: int) -> None:
        self._save("patient_id", patient_id)

    def get_patient_id(self) -> Optional[int]:
        return self._load("patient_id")

    def set_pending_confirm(self, value: bool) -> None:
        self._save("pending_confirm", value)

    def is_pending_confirm(self) -> bool:
        return bool(self._load("pending_confirm"))

    def clear(self) -> None:
        """End of session cleanup."""
        for field in ("turns", "intent", "patient_id", "language", "pending_confirm"):
            if self._redis:
                try:
                    self._redis.delete(self._key(field))
                except Exception:
                    pass
            self._local[field] = None
