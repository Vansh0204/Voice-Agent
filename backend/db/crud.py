"""
CRUD operations for the appointment system.
All conflict-prevention logic lives here.
"""

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import select, and_

from backend.db.models import Patient, Doctor, TimeSlot, Appointment


# ── Patient ─────────────────────────────────────────────────────────────────

def get_patient_by_phone(db: Session, phone: str) -> Optional[Patient]:
    return db.execute(select(Patient).where(Patient.phone == phone)).scalar_one_or_none()


def get_patient(db: Session, patient_id: int) -> Optional[Patient]:
    return db.get(Patient, patient_id)


def create_patient(db: Session, name: str, phone: str, language: str = "en") -> Patient:
    patient = Patient(name=name, phone=phone, language=language)
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


def update_patient_language(db: Session, patient_id: int, language: str) -> None:
    patient = db.get(Patient, patient_id)
    if patient:
        patient.language = language
        db.commit()


# ── Doctor ───────────────────────────────────────────────────────────────────

def get_doctors(db: Session, specialty: Optional[str] = None) -> list[Doctor]:
    stmt = select(Doctor).where(Doctor.available == True)
    if specialty:
        stmt = stmt.where(Doctor.specialty.ilike(f"%{specialty}%"))
    return list(db.execute(stmt).scalars())


def get_doctor(db: Session, doctor_id: int) -> Optional[Doctor]:
    return db.get(Doctor, doctor_id)


# ── Slots ─────────────────────────────────────────────────────────────────────

def get_available_slots(
    db: Session, doctor_id: int, date: Optional[datetime] = None
) -> list[TimeSlot]:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    stmt = (
        select(TimeSlot)
        .where(
            and_(
                TimeSlot.doctor_id == doctor_id,
                TimeSlot.is_booked == False,
                TimeSlot.slot_datetime > now,
            )
        )
        .order_by(TimeSlot.slot_datetime)
    )
    if date:
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = date.replace(hour=23, minute=59, second=59, microsecond=0)
        stmt = stmt.where(TimeSlot.slot_datetime.between(start, end))
    return list(db.execute(stmt).scalars())[:10]  # cap at 10 slots


def get_slot(db: Session, slot_id: int) -> Optional[TimeSlot]:
    return db.get(TimeSlot, slot_id)


# ── Appointments ─────────────────────────────────────────────────────────────

def book_appointment(
    db: Session, patient_id: int, doctor_id: int, slot_id: int, notes: str = ""
) -> tuple[Optional[Appointment], str]:
    """
    Atomically book a slot. Returns (appointment, error_msg).
    error_msg is empty string on success.
    """
    # Re-fetch slot inside same transaction for row-level safety
    slot = db.get(TimeSlot, slot_id)
    if not slot:
        return None, "Slot not found."
    if slot.is_booked:
        return None, "Slot already booked."
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if slot.slot_datetime < now:
        return None, "Cannot book a slot in the past."

    # Check patient doesn't already have another appointment at same time
    existing = db.execute(
        select(Appointment)
        .join(TimeSlot)
        .where(
            and_(
                Appointment.patient_id == patient_id,
                Appointment.status == "confirmed",
                TimeSlot.slot_datetime == slot.slot_datetime,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return None, "You already have an appointment at this time."

    slot.is_booked = True
    appt = Appointment(
        patient_id=patient_id,
        doctor_id=doctor_id,
        slot_id=slot_id,
        notes=notes,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt, ""


def cancel_appointment(db: Session, appointment_id: int) -> tuple[bool, str]:
    appt = db.get(Appointment, appointment_id)
    if not appt:
        return False, "Appointment not found."
    if appt.status == "cancelled":
        return False, "Appointment already cancelled."
    appt.status = "cancelled"
    slot = db.get(TimeSlot, appt.slot_id)
    if slot:
        slot.is_booked = False
    db.commit()
    return True, ""


def reschedule_appointment(
    db: Session, appointment_id: int, new_slot_id: int
) -> tuple[Optional[Appointment], str]:
    appt = db.get(Appointment, appointment_id)
    if not appt:
        return None, "Appointment not found."
    if appt.status == "cancelled":
        return None, "Cannot reschedule a cancelled appointment."

    new_slot = db.get(TimeSlot, new_slot_id)
    if not new_slot:
        return None, "New slot not found."
    if new_slot.is_booked:
        return None, "New slot is already taken."
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if new_slot.slot_datetime < now:
        return None, "Cannot reschedule to a past slot."

    # Free the old slot
    old_slot = db.get(TimeSlot, appt.slot_id)
    if old_slot:
        old_slot.is_booked = False

    # Book the new slot
    new_slot.is_booked = True
    appt.slot_id = new_slot_id
    appt.doctor_id = new_slot.doctor_id
    appt.status = "rescheduled"
    db.commit()
    db.refresh(appt)
    return appt, ""


def get_patient_appointments(db: Session, patient_id: int) -> list[Appointment]:
    return list(
        db.execute(
            select(Appointment)
            .where(
                and_(
                    Appointment.patient_id == patient_id,
                    Appointment.status != "cancelled",
                )
            )
            .order_by(Appointment.booked_at.desc())
        ).scalars()
    )[:5]
