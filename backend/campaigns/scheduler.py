"""
Outbound campaign scheduler using APScheduler.

Campaigns are queued as background jobs; each job simulates an outbound call
by instantiating the VoiceAgent with a campaign system prompt and running
through a brief script (deliver message → handle response → log outcome).

In production, the `trigger_outbound_call` function would integrate with
Twilio / Vonage to place real phone calls; here it runs the AI script
and logs the virtual interaction.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger

from backend.utils.logger import get_logger

logger = get_logger(__name__)


class CampaignScheduler:
    def __init__(self):
        self._scheduler = AsyncIOScheduler()
        self._status: dict[str, dict] = {}
        # Moved start() to separate method to avoid Loop error during singleton init
        # logger.info("campaign_scheduler_started")

    def start(self):
        """Start the scheduler (must be called within a running event loop)."""
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("campaign_scheduler_started")

    def schedule(
        self,
        campaign_id: str,
        campaign_type: str,
        message: str,
        patient_ids: list[int],
        run_at: Optional[str] = None,
    ) -> dict:
        run_time = None
        if run_at:
            try:
                run_time = datetime.fromisoformat(run_at)
            except ValueError:
                pass

        trigger = DateTrigger(run_date=run_time) if run_time else None

        self._status[campaign_id] = {
            "campaign_id": campaign_id,
            "type": campaign_type,
            "message": message,
            "patient_ids": patient_ids,
            "status": "scheduled",
            "results": [],
        }

        if trigger:
            self._scheduler.add_job(
                self._run_campaign,
                trigger,
                args=[campaign_id, campaign_type, message, patient_ids],
                id=campaign_id,
            )
        else:
            # Run immediately (async)
            asyncio.create_task(
                self._run_campaign(campaign_id, campaign_type, message, patient_ids)
            )

        return self._status[campaign_id]

    def get_status(self, campaign_id: str) -> Optional[dict]:
        return self._status.get(campaign_id)

    async def _run_campaign(
        self,
        campaign_id: str,
        campaign_type: str,
        message: str,
        patient_ids: list[int],
    ) -> None:
        logger.info("campaign_running", extra={"campaign_id": campaign_id, "patients": patient_ids})
        self._status[campaign_id]["status"] = "running"
        results = []

        for pid in patient_ids:
            result = await self._simulate_outbound_call(pid, campaign_type, message)
            results.append(result)

        self._status[campaign_id]["status"] = "completed"
        self._status[campaign_id]["results"] = results
        logger.info("campaign_completed", extra={"campaign_id": campaign_id, "results": results})

    async def _simulate_outbound_call(
        self, patient_id: int, campaign_type: str, message: str
    ) -> dict:
        """
        Simulates an outbound AI call.
        In production: integrate Twilio to dial patient's phone and stream the call.
        Here: instantiate VoiceAgent with campaign prompt, run a scripted exchange.
        """
        from backend.db.database import SessionLocal
        from backend.db import crud
        from backend.memory.session import SessionMemory
        from backend.memory.persistent import PersistentMemory
        from backend.agents.orchestrator import VoiceAgent
        from backend.agents.tools.executor import ToolExecutor

        session_id = f"campaign_{uuid.uuid4()}"
        db = SessionLocal()
        try:
            patient = crud.get_patient(db, patient_id)
            if not patient:
                return {"patient_id": patient_id, "outcome": "patient_not_found"}

            session_mem = SessionMemory(session_id)
            session_mem.set_language(patient.language or "en")
            session_mem.set_patient_id(patient_id)
            persistent = PersistentMemory()
            executor = ToolExecutor(db, patient_id)
            agent = VoiceAgent(session_id, session_mem, persistent, executor, patient_id)

            # Opening greeting from agent
            opening_text = f"Hello {patient.name}, this is Aasha from 2Care Health. {message}"
            session_mem.add_turn("assistant", opening_text)

            # Simulate patient response (in a real call, this would be STT from the phone call)
            patient_response = "Yes, that's fine, thank you."

            full_response = ""
            async for chunk in agent.respond(patient_response):
                full_response += chunk + " "

            outcome = "delivered"
            if "reschedule" in full_response.lower() or "cancel" in full_response.lower():
                outcome = "action_taken"
            elif "no" in patient_response.lower() or "busy" in patient_response.lower():
                outcome = "declined"

            logger.info(
                "outbound_call_completed",
                extra={
                    "patient_id": patient_id,
                    "outcome": outcome,
                    "agent_response": full_response[:100],
                },
            )
            return {
                "patient_id": patient_id,
                "patient_name": patient.name,
                "outcome": outcome,
                "agent_response_preview": full_response[:150],
            }
        except Exception as e:
            logger.error("outbound_call_failed", extra={"patient_id": patient_id, "error": str(e)})
            return {"patient_id": patient_id, "outcome": "error", "error": str(e)}
        finally:
            db.close()


# Singleton
campaign_scheduler = CampaignScheduler()
