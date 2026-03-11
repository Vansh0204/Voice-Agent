"""
REST API endpoints for administration and campaigns.
"""

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.db import crud
from backend.campaigns.scheduler import campaign_scheduler
from backend.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api")


# ── Health ─────────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "ok", "service": "2care-voice-agent"}


# ── Patients ───────────────────────────────────────────────────────────────────

class PatientCreate(BaseModel):
    name: str
    phone: str
    language: str = "en"


@router.post("/patients")
async def create_patient(payload: PatientCreate, db: Session = Depends(get_db)):
    existing = crud.get_patient_by_phone(db, payload.phone)
    if existing:
        raise HTTPException(400, "Patient with this phone already exists.")
    patient = crud.create_patient(db, payload.name, payload.phone, payload.language)
    return {"id": patient.id, "name": patient.name, "phone": patient.phone}


@router.get("/patients/{patient_id}")
async def get_patient(patient_id: int, db: Session = Depends(get_db)):
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found.")
    return {
        "id": patient.id,
        "name": patient.name,
        "phone": patient.phone,
        "language": patient.language,
    }


# ── Doctors ────────────────────────────────────────────────────────────────────

@router.get("/doctors")
async def list_doctors(specialty: Optional[str] = None, db: Session = Depends(get_db)):
    doctors = crud.get_doctors(db, specialty)
    return {
        "doctors": [
            {"id": d.id, "name": d.name, "specialty": d.specialty}
            for d in doctors
        ]
    }


@router.get("/doctors/{doctor_id}/slots")
async def get_slots(doctor_id: int, date: Optional[str] = None, db: Session = Depends(get_db)):
    from datetime import datetime
    date_obj = datetime.strptime(date, "%Y-%m-%d") if date else None
    slots = crud.get_available_slots(db, doctor_id, date_obj)
    return {
        "slots": [
            {
                "slot_id": s.id,
                "datetime": s.slot_datetime.isoformat(),
                "duration_min": s.duration_minutes,
            }
            for s in slots
        ]
    }


# ── Appointments ───────────────────────────────────────────────────────────────

@router.get("/appointments/{patient_id}")
async def get_appointments(patient_id: int, db: Session = Depends(get_db)):
    appts = crud.get_patient_appointments(db, patient_id)
    result = []
    for a in appts:
        doctor = crud.get_doctor(db, a.doctor_id)
        slot = crud.get_slot(db, a.slot_id)
        result.append({
            "id": a.id,
            "doctor": doctor.name if doctor else "?",
            "datetime": slot.slot_datetime.isoformat() if slot else "?",
            "status": a.status,
        })
    return {"appointments": result}


# ── Campaigns ──────────────────────────────────────────────────────────────────

class CampaignCreate(BaseModel):
    type: str          # "reminder" | "followup" | "custom"
    message: str       # e.g. "You have an appointment tomorrow at 10am"
    patient_ids: list[int]
    scheduled_at: Optional[str] = None   # ISO datetime; None = run now


@router.post("/campaigns")
async def create_campaign(payload: CampaignCreate, db: Session = Depends(get_db)):
    campaign_id = str(uuid.uuid4())
    # Validate patients exist
    valid_ids = []
    for pid in payload.patient_ids:
        if crud.get_patient(db, pid):
            valid_ids.append(pid)
    if not valid_ids:
        raise HTTPException(400, "No valid patient IDs provided.")

    job = campaign_scheduler.schedule(
        campaign_id=campaign_id,
        campaign_type=payload.type,
        message=payload.message,
        patient_ids=valid_ids,
        run_at=payload.scheduled_at,
    )
    logger.info("campaign_created", extra={"campaign_id": campaign_id, "patients": valid_ids})
    return {"campaign_id": campaign_id, "status": "scheduled", "patient_count": len(valid_ids)}


@router.get("/campaigns/{campaign_id}")
async def get_campaign_status(campaign_id: str):
    status = campaign_scheduler.get_status(campaign_id)
    if not status:
        raise HTTPException(404, "Campaign not found.")
    return status
