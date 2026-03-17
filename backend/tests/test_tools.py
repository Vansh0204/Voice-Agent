"""
Tests for the ToolExecutor: validates that tool calls hit real DB operations.
"""

import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, Doctor, TimeSlot, Patient
from backend.agents.tools.executor import ToolExecutor
import json


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return Session()


@pytest.fixture
def populated_db(db):
    doctor = Doctor(name="Dr. Tool Test", specialty="Cardiology", language_support="en")
    db.add(doctor)
    db.flush()

    patient = Patient(name="Tool Patient", phone="+919999999999", language="en")
    db.add(patient)
    db.flush()

    slot = TimeSlot(
        doctor_id=doctor.id,
        slot_datetime=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
        is_booked=False,
    )
    db.add(slot)
    db.commit()
    return {"db": db, "doctor": doctor, "patient": patient, "slot": slot}


def test_get_doctors(populated_db):
    executor = ToolExecutor(populated_db["db"], populated_db["patient"].id)
    result = json.loads(executor.execute("get_doctors", {}))
    assert len(result["doctors"]) >= 1
    assert result["doctors"][0]["name"] == "Dr. Tool Test"


def test_check_availability(populated_db):
    executor = ToolExecutor(populated_db["db"], populated_db["patient"].id)
    result = json.loads(
        executor.execute("check_availability", {"doctor_id": populated_db["doctor"].id})
    )
    assert len(result["slots"]) >= 1


def test_book_and_cancel(populated_db):
    executor = ToolExecutor(populated_db["db"], populated_db["patient"].id)

    # Book
    result = json.loads(executor.execute("book_appointment", {
        "doctor_id": populated_db["doctor"].id,
        "slot_id": populated_db["slot"].id,
    }))
    assert result["success"] is True
    appt_id = result["appointment"]["appointment_id"]

    # Cancel
    result2 = json.loads(executor.execute("cancel_appointment", {"appointment_id": appt_id}))
    assert result2["success"] is True


def test_book_conflict_provides_alternatives(populated_db):
    """Booking an already-taken slot should return alternatives."""
    db = populated_db["db"]
    doctor = populated_db["doctor"]
    patient = populated_db["patient"]
    slot = populated_db["slot"]

    # Add alternative slots
    for d in range(2, 5):
        alt = TimeSlot(
            doctor_id=doctor.id,
            slot_datetime=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=d),
            is_booked=False,
        )
        db.add(alt)
    db.commit()

    executor = ToolExecutor(db, patient.id)

    # Book first time → success
    executor.execute("book_appointment", {"doctor_id": doctor.id, "slot_id": slot.id})

    # Book same slot again with another patient
    patient2 = Patient(name="P2", phone="+910000000001")
    db.add(patient2)
    db.commit()
    executor2 = ToolExecutor(db, patient2.id)
    result = json.loads(executor2.execute("book_appointment", {"doctor_id": doctor.id, "slot_id": slot.id}))
    assert result["success"] is False
    assert len(result.get("alternatives", [])) > 0
