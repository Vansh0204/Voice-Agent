"""
Tool executor: maps LLM tool-call names to real DB operations.

Each function receives the JSON arguments from GPT-4o and returns
a human-readable string that is fed back to the LLM as a tool result.
"""

import json
from datetime import datetime
from typing import Any
from sqlalchemy.orm import Session

from backend.db import crud
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def _fmt_slot(slot) -> dict:
    return {
        "slot_id": slot.id,
        "doctor_id": slot.doctor_id,
        "datetime": slot.slot_datetime.strftime("%A %d %B %Y at %I:%M %p"),
        "duration_min": slot.duration_minutes,
    }


def _fmt_appt(appt, db: Session) -> dict:
    doctor = crud.get_doctor(db, appt.doctor_id)
    slot = crud.get_slot(db, appt.slot_id)
    return {
        "appointment_id": appt.id,
        "doctor": doctor.name if doctor else "Unknown",
        "datetime": slot.slot_datetime.strftime("%A %d %B %Y at %I:%M %p") if slot else "Unknown",
        "status": appt.status,
    }


class ToolExecutor:
    def __init__(self, db: Session, patient_id: int):
        self.db = db
        self.patient_id = patient_id

    def execute(self, tool_name: str, arguments: dict) -> str:
        logger.info("tool_call", extra={"tool": tool_name, "tool_args": arguments})
        try:
            handler = getattr(self, f"_tool_{tool_name}", None)
            if handler is None:
                return json.dumps({"error": f"Unknown tool: {tool_name}"})
            result = handler(**arguments)
            logger.info("tool_result", extra={"tool": tool_name, "result_type": type(result).__name__})
            return json.dumps(result, default=str)
        except Exception as e:
            logger.error("tool_error", extra={"tool": tool_name, "error": str(e)})
            return json.dumps({"error": str(e)})

    # ── Tool implementations ───────────────────────────────────────────────────

    def _tool_get_doctors(self, specialty: str = "") -> Any:
        doctors = crud.get_doctors(self.db, specialty or None)
        if not doctors:
            return {"message": "No doctors found.", "doctors": []}
        return {
            "doctors": [
                {"id": d.id, "name": d.name, "specialty": d.specialty}
                for d in doctors
            ]
        }

    def _tool_check_availability(self, doctor_id: int, date: str = "") -> Any:
        date_obj = None
        if date:
            try:
                date_obj = datetime.strptime(date, "%Y-%m-%d")
            except ValueError:
                return {"error": "Invalid date format. Use YYYY-MM-DD."}

        slots = crud.get_available_slots(self.db, doctor_id, date_obj)
        if not slots:
            return {"message": "No available slots found.", "slots": []}
        return {"slots": [_fmt_slot(s) for s in slots]}

    def _tool_book_appointment(
        self, doctor_id: int, slot_id: int, notes: str = ""
    ) -> Any:
        appt, error = crud.book_appointment(
            self.db, self.patient_id, doctor_id, slot_id, notes
        )
        if error:
            # Fetch alternatives
            alts = crud.get_available_slots(self.db, doctor_id)
            return {
                "success": False,
                "error": error,
                "alternatives": [_fmt_slot(s) for s in alts[:3]],
            }
        return {
            "success": True,
            "appointment": _fmt_appt(appt, self.db),
        }

    def _tool_cancel_appointment(self, appointment_id: int) -> Any:
        success, error = crud.cancel_appointment(self.db, appointment_id)
        return {"success": success, "error": error}

    def _tool_reschedule_appointment(self, appointment_id: int, new_slot_id: int) -> Any:
        appt, error = crud.reschedule_appointment(self.db, appointment_id, new_slot_id)
        if error:
            return {"success": False, "error": error}
        return {"success": True, "appointment": _fmt_appt(appt, self.db)}

    def _tool_get_patient_appointments(self) -> Any:
        appts = crud.get_patient_appointments(self.db, self.patient_id)
        if not appts:
            return {"message": "No upcoming appointments found.", "appointments": []}
        return {"appointments": [_fmt_appt(a, self.db) for a in appts]}
