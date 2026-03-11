"""
FastAPI WebSocket endpoint for real-time voice calls.

Protocol (client → server):  binary PCM audio frames
Protocol (server → client):  JSON control messages + binary MP3 audio chunks

Message types (server → client JSON):
  {"type": "transcript", "text": "...", "is_final": bool}
  {"type": "agent_text", "text": "..."}
  {"type": "latency", ...report dict...}
  {"type": "error", "message": "..."}
  {"type": "audio_start"}
  {"type": "audio_end"}
  {"type": "session_info", "session_id": "...", "patient_id": ...}

Audio frames from server: raw binary (MP3 chunks)
"""

import asyncio
import json
import uuid
from typing import Optional

import redis as redis_lib
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.database import get_db
from backend.db import crud
from backend.memory.session import SessionMemory
from backend.memory.persistent import PersistentMemory
from backend.agents.orchestrator import VoiceAgent
from backend.agents.tools.executor import ToolExecutor
from backend.core.stt import DeepgramSTT
from backend.core.tts import synthesize
from backend.core.language import resolve_language
from backend.core.elevenlabs_agent import ElevenLabsManagedAgent
from backend.utils.latency import LatencyTracker
from backend.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()

# ── Redis connection (shared) ─────────────────────────────────────────────────
_redis_client = None
if settings.enable_redis:
    try:
        _redis_client = redis_lib.StrictRedis.from_url(settings.redis_url, decode_responses=False)
        _redis_client.ping()
        logger.info("redis_connected", extra={"url": settings.redis_url})
    except Exception as e:
        logger.warning("redis_unavailable", extra={"error": str(e)})
        _redis_client = None

_persistent_memory = PersistentMemory(_redis_client)


@router.websocket("/ws/call")
async def voice_call(
    ws: WebSocket,
    phone: Optional[str] = Query(None),
    patient_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Main real-time voice WebSocket endpoint.

    Query params:
      phone       — patient phone number (used to look up patient; creates new if missing)
      patient_id  — alternative direct patient ID lookup
    """
    await ws.accept()
    session_id = str(uuid.uuid4())
    logger.info("ws_call_started", extra={"session_id": session_id, "phone": phone})

    # ── Resolve patient ───────────────────────────────────────────────────────
    patient = None
    if patient_id:
        patient = crud.get_patient(db, patient_id)
    elif phone:
        patient = crud.get_patient_by_phone(db, phone)
        if not patient:
            patient = crud.create_patient(db, name="New Patient", phone=phone)

    pid = patient.id if patient else 1  # fallback to demo patient

    # ── Session init ──────────────────────────────────────────────────────────
    session_mem = SessionMemory(session_id, _redis_client)
    lang_pref = _persistent_memory.get_language_preference(pid) or "en"
    session_mem.set_language(lang_pref)
    session_mem.set_patient_id(pid)

    tool_exec = ToolExecutor(db, pid)
    from backend.agents.factory import get_voice_agent
    agent = get_voice_agent(session_id, session_mem, _persistent_memory, tool_exec, pid)

    # Pre-warm Brain & TTS in background
    from backend.core import tts
    try:
        asyncio.create_task(agent.warm_up())
        asyncio.create_task(tts.warm_up())
    except Exception as e:
        logger.warning("warm_up_task_failed", extra={"error": str(e)})

    await ws.send_json({
        "type": "session_info",
        "session_id": session_id,
        "patient_id": pid,
        "language": lang_pref,
    })

    # ── VAD / barge-in state ──────────────────────────────────────────────────
    import time
    state = {"turn": 0, "vad_end_time": 0.0, "speech_active": False}
    current_tracker: Optional[LatencyTracker] = None

    # Queue to receive transcripts from Deepgram callback (thread-safe)
    transcript_queue: asyncio.Queue[str] = asyncio.Queue()

    def on_transcript(text: str, confidence: float) -> None:
        asyncio.get_event_loop().call_soon_threadsafe(
            transcript_queue.put_nowait, text
        )

    def on_vad_event(event_type: str, timestamp: float) -> None:
        if event_type == "start":
            state["speech_active"] = True
            agent.interrupt()
        else:
            state["speech_active"] = False
            state["vad_end_time"] = time.perf_counter() # Use perf_counter for consistency

    def on_language_detected(deepgram_code: str) -> None:
        last_text = ""  # will be refined per-turn
        resolved = resolve_language(
            last_text, deepgram_code, _persistent_memory.get_language_preference(pid)
        )
        if resolved != session_mem.get_language():
            session_mem.set_language(resolved)
            _persistent_memory.set_language_preference(pid, resolved)
            logger.info("language_updated", extra={"language": resolved, "session": session_id})

    # ── Audio processing loop ─────────────────────────────────────────────────
    if settings.elevenlabs_agent_id:
        # ── Managed ElevenLabs Agent ──────────────────────────────────────────
        logger.info("using_managed_agent", extra={"agent_id": settings.elevenlabs_agent_id})
        
        async def on_transcript_managed(text: str, is_final: bool):
            await ws.send_json({
                "type": "transcript",
                "text": text,
                "is_final": is_final,
                "language": session_mem.get_language()  # Simple fallback
            })

        async def on_agent_text_managed(text: str):
            await ws.send_json({"type": "agent_text", "text": text})

        async with ElevenLabsManagedAgent(
            settings.elevenlabs_agent_id,
            on_transcript=lambda t, f: asyncio.create_task(on_transcript_managed(t, f)),
            on_agent_response=lambda t: asyncio.create_task(on_agent_text_managed(t))
        ) as agent_managed:
            
            async def stream_audio_out():
                async for chunk in agent_managed.listen():
                    await ws.send_bytes(chunk)
            
            audio_out_task = asyncio.create_task(stream_audio_out())

            try:
                async for message in ws.iter_bytes():
                    await agent_managed.send_audio(message)
            except WebSocketDisconnect:
                logger.info("ws_call_disconnected", extra={"session_id": session_id})
            finally:
                audio_out_task.cancel()
                session_mem.clear()
    
    else:
        # ── Custom Pipeline (STT -> LLM -> TTS) ───────────────────────────────
        # Queue is already initialized above

        async with DeepgramSTT(
            on_transcript, 
            on_language_detected=on_language_detected,
            on_vad_event=on_vad_event
        ) as stt:
            async def process_transcripts():
                """Consume transcript queue and run agent."""
                nonlocal current_tracker
                try:
                    while True:
                        text = await transcript_queue.get()
                        if text == "__END__":
                            break
                        
                        state["turn"] += 1
                        current_tracker = LatencyTracker(session_id, state["turn"])
                        if state["vad_end_time"]:
                            current_tracker.mark("vad_end", timestamp=state["vad_end_time"])
                        else:
                            current_tracker.mark("vad_end") # Fallback
                        current_tracker.mark("stt_final")

                        # Tell the client we received the transcript
                        detected_lang = resolve_language(
                            text, None, _persistent_memory.get_language_preference(pid)
                        )
                        session_mem.set_language(detected_lang)

                        await ws.send_json({
                            "type": "transcript",
                            "text": text,
                            "is_final": True,
                            "language": detected_lang,
                        })

                        # Stream agent response via parallel pipeline
                        await ws.send_json({"type": "audio_start"})
                        
                        sentence_queue: asyncio.Queue[Optional[str]] = asyncio.Queue()
                        
                        async def tts_worker():
                            """Consumes sentences and yields audio chunks."""
                            nonlocal first_chunk
                            try:
                                while True:
                                    sentence = await sentence_queue.get()
                                    if sentence is None: # End of response
                                        break
                                    
                                    tts_first = True
                                    async for audio_chunk in synthesize(sentence, detected_lang):
                                        if tts_first:
                                            if first_chunk:
                                                current_tracker.mark("tts_first_chunk")
                                                report = current_tracker.report()
                                                await ws.send_json({"type": "latency", **report})
                                                first_chunk = False
                                            tts_first = False
                                        await ws.send_bytes(audio_chunk)
                            except Exception as e:
                                logger.error("tts_worker_error", extra={"error": str(e)})

                        # Start TTS worker in background
                        first_chunk = True
                        tts_task = asyncio.create_task(tts_worker())

                        async for sentence in agent.respond(text, current_tracker):
                            if sentence.strip():
                                await ws.send_json({"type": "agent_text", "text": sentence})
                                await sentence_queue.put(sentence)
                        
                        # Signal worker to finish
                        await sentence_queue.put(None)
                        await tts_task

                        await ws.send_json({"type": "audio_end"})
                except Exception as e:
                    logger.error("process_transcripts_error", extra={"error": str(e), "session": session_id})
                    try:
                        await ws.send_json({"type": "error", "message": "Brain process failed"})
                    except:
                        pass

            # Start transcript processor
            proc_task = asyncio.create_task(process_transcripts())

            try:
                async for message in ws.iter_bytes():
                    await stt.send(message)

            except WebSocketDisconnect:
                logger.info("ws_call_disconnected", extra={"session_id": session_id})
            except Exception as e:
                logger.error("ws_call_error", extra={"session_id": session_id, "error": str(e)})
                try:
                    await ws.send_json({"type": "error", "message": str(e)})
                except Exception:
                    pass
            finally:
                transcript_queue.put_nowait("__END__")
                proc_task.cancel()
                session_mem.clear()
                logger.info("ws_call_ended", extra={"session_id": session_id})
