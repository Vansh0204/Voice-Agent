"""
Tests for LatencyTracker.
"""

import time
from backend.utils.latency import LatencyTracker


def test_latency_tracker_basic():
    tracker = LatencyTracker("test-session", 1)
    tracker.mark("vad_end")
    time.sleep(0.05)
    tracker.mark("stt_final")
    time.sleep(0.1)
    tracker.mark("llm_first_token")
    time.sleep(0.05)
    tracker.mark("tts_first_chunk")

    report = tracker.report()
    assert report["stt_latency_ms"] is not None
    assert report["stt_latency_ms"] >= 45
    assert report["e2e_latency_ms"] is not None
    assert report["e2e_latency_ms"] >= 190


def test_latency_missing_stage():
    tracker = LatencyTracker("test-session", 2)
    tracker.mark("vad_end")
    result = tracker.elapsed_ms("vad_end", "stt_final")
    assert result is None
