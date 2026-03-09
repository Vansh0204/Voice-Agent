"""
LatencyTracker — measures per-stage timings for every voice turn.

Stages tracked:
  vad_end          → user stopped speaking (Voice Activity Detection)
  stt_final        → final transcript received from Deepgram
  llm_first_token  → first token streamed from the LLM
  tts_first_chunk  → first audio chunk returned from TTS

End-to-end latency = tts_first_chunk - vad_end  (target: <450ms)
"""

import time
from typing import Optional
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class LatencyTracker:
    """Thread-safe per-turn latency tracker."""

    STAGES = ["vad_end", "stt_final", "llm_first_token", "tts_first_chunk"]

    def __init__(self, session_id: str, turn: int):
        self.session_id = session_id
        self.turn = turn
        self._marks: dict[str, float] = {}

    def mark(self, stage: str, timestamp: Optional[float] = None) -> None:
        """Record the wall-clock time for a pipeline stage."""
        t = timestamp or time.perf_counter()
        self._marks[stage] = t
        print(f"DEBUG: LatencyTracker({self.session_id}, turn {self.turn}) marked {stage} at {t}")

    def elapsed_ms(self, start_stage: str, end_stage: str) -> Optional[float]:
        """Return elapsed milliseconds between two stages, or None if missing."""
        t0 = self._marks.get(start_stage)
        t1 = self._marks.get(end_stage)
        if t0 is None or t1 is None:
            return None
        return round((t1 - t0) * 1000, 2)

    def report(self) -> dict:
        """Build and log the full latency report for this turn."""
        report = {
            "session_id": self.session_id,
            "turn": self.turn,
            "stt_latency_ms": self.elapsed_ms("vad_end", "stt_final"),
            "llm_latency_ms": self.elapsed_ms("stt_final", "llm_first_token"),
            "tts_latency_ms": self.elapsed_ms("llm_first_token", "tts_first_chunk"),
            "e2e_latency_ms": self.elapsed_ms("vad_end", "tts_first_chunk"),
        }
        over_target = (
            report["e2e_latency_ms"] is not None
            and report["e2e_latency_ms"] > 450
        )
        logger.info(
            "latency_report",
            extra={**report, "over_target": over_target}
        )
        return report
