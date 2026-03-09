"""
Language detection module.

Two-stage detection:
  1. Fast: langdetect (local, <5ms) — used immediately on first utterance
  2. Confirm: mapped from Deepgram's detected_language metadata

Supported output codes: "en", "hi", "ta"
"""

from typing import Optional
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Deepgram returns BCP-47 codes; map to our 3 codes
DEEPGRAM_LANG_MAP = {
    "en": "en", "en-US": "en", "en-IN": "en",
    "hi": "hi",
    "ta": "ta",
}

# langdetect codes → our codes
LANGDETECT_MAP = {
    "en": "en",
    "hi": "hi",
    "ta": "ta",
}


def detect_language_fast(text: str) -> str:
    """
    Local language detection using langdetect.
    Returns "en" | "hi" | "ta"; defaults to "en" on failure.
    """
    try:
        from langdetect import detect, DetectorFactory
        DetectorFactory.seed = 42  # deterministic
        code = detect(text)
        mapped = LANGDETECT_MAP.get(code, "en")
        logger.info("lang_detect_fast", extra={"raw": code, "mapped": mapped})
        return mapped
    except Exception as e:
        logger.warning("lang_detect_failed", extra={"error": str(e)})
        return "en"


def map_deepgram_language(deepgram_code: str) -> str:
    """Map Deepgram BCP-47 language code to internal code."""
    return DEEPGRAM_LANG_MAP.get(deepgram_code, "en")


def resolve_language(
    text: str,
    deepgram_code: Optional[str] = None,
    patient_preference: Optional[str] = None,
) -> str:
    """
    Best-effort language resolution for a turn.

    Priority:
      1. Deepgram metadata (most reliable)
      2. langdetect on transcript
      3. Stored patient preference
      4. Default to "en"
    """
    if deepgram_code:
        lang = map_deepgram_language(deepgram_code)
        if lang != "en" or not patient_preference:
            return lang

    detected = detect_language_fast(text)
    if detected != "en":
        return detected

    return patient_preference or "en"
