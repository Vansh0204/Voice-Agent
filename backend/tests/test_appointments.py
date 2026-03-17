"""
Tests for appointment booking, conflict detection, and cancellation logic.
"""

import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, Doctor, TimeSlot, Patient
from backend.db import crud


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def setup_data(db):
    """Create a doctor, patient, and future slot."""
    doctor = Doctor(name="Dr. Test", specialty="General", language_support="en")
    db.add(doctor)
    db.flush()

    patient = Patient(name="Test Patient", phone="+911234567890", language="en")
    db.add(patient)
    db.flush()

    future_slot = TimeSlot(
        doctor_id=doctor.id,
        slot_datetime=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
        duration_minutes=30,
        is_booked=False,
    )
    db.add(future_slot)
    db.commit()

    return {"doctor": doctor, "patient": patient, "slot": future_slot}


class TestBookAppointment:
    def test_successful_booking(self, db, setup_data):
        appt, err = crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, setup_data["slot"].id
        )
        assert err == ""
        assert appt is not None
        assert appt.status == "confirmed"

    def test_double_booking_prevented(self, db, setup_data):
        # Book once
        crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, setup_data["slot"].id
        )
        # Try to book same slot again with another patient
        patient2 = Patient(name="Another Patient", phone="+911111111111")
        db.add(patient2)
        db.commit()

        appt, err = crud.book_appointment(
            db, patient2.id, setup_data["doctor"].id, setup_data["slot"].id
        )
        assert appt is None
        assert "already booked" in err.lower()

    def test_past_slot_rejected(self, db, setup_data):
        past_slot = TimeSlot(
            doctor_id=setup_data["doctor"].id,
            slot_datetime=datetime(2020, 1, 1, 9, 0),
            is_booked=False,
        )
        db.add(past_slot)
        db.commit()

        appt, err = crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, past_slot.id
        )
        assert appt is None
        assert "past" in err.lower()

    def test_same_patient_double_time_rejected(self, db, setup_data):
        # Book first appointment
        crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, setup_data["slot"].id
        )
        # Create a second slot at the exact same time
        slot2 = TimeSlot(
            doctor_id=setup_data["doctor"].id,
            slot_datetime=setup_data["slot"].slot_datetime,
            is_booked=False,
        )
        db.add(slot2)
        db.commit()

        appt, err = crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, slot2.id
        )
        assert appt is None
        assert "already have an appointment" in err.lower()


class TestCancelAppointment:
    def test_successful_cancel(self, db, setup_data):
        appt, _ = crud.book_appointment(
            db, setup_data["patient"].id, setup_data["doctor"].id, setup_data["slot"].id
        )
        success, err = crud.cancel_appointment(db, appt.id)
        assert success
        assert err == ""

        # Slot should be freed
        slot = crud.get_slot(db, setup_data["slot"].id)
        assert slot.is_booked is False

    def test_cancel_nonexistent(self, db, setup_data):
        success, err = crud.cancel_appointment(db, 99999)
        assert not success
        assert "not found" in err.lower()


class TestReschedule:
    def test_successful_reschedule(self, db, setup_data):
        doctor = setup_data["doctor"]
        patient = setup_data["patient"]

        appt, _ = crud.book_appointment(db, patient.id, doctor.id, setup_data["slot"].id)

        new_slot = TimeSlot(
            doctor_id=doctor.id,
            slot_datetime=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2),
            is_booked=False,
        )
        db.add(new_slot)
        db.commit()

        rescheduled, err = crud.reschedule_appointment(db, appt.id, new_slot.id)
        assert err == ""
        assert rescheduled.slot_id == new_slot.id
        # Old slot freed
        old = crud.get_slot(db, setup_data["slot"].id)
        assert old.is_booked is False
