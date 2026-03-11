"""
Seed the database with mock doctors and time slots.
Run once on startup (idempotent via check on doctor table).
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from backend.db.models import Doctor, TimeSlot, Patient


DOCTORS = [
    {"name": "Dr. Priya Sharma", "specialty": "General Physician", "language_support": "en,hi"},
    {"name": "Dr. Ramesh Iyer", "specialty": "Cardiologist", "language_support": "en,ta"},
    {"name": "Dr. Anjali Mehta", "specialty": "Dermatologist", "language_support": "en,hi,ta"},
    {"name": "Dr. Suresh Kumar", "specialty": "Orthopaedist", "language_support": "en,hi"},
    {"name": "Dr. Kavitha Nair", "specialty": "Gynaecologist", "language_support": "en,ta"},
]

DEMO_PATIENTS = [
    {"name": "Arjun Patel", "phone": "+919876543210", "language": "en"},
    {"name": "Meera Reddy", "phone": "+919876543211", "language": "hi"},
    {"name": "Karthik Murugan", "phone": "+919876543212", "language": "ta"},
]


def seed_db(db: Session) -> None:
    """Seed doctors/slots if the table is empty."""
    if db.query(Doctor).first():
        return  # Already seeded

    # ── Patients ──────────────────────────────────────────────────────────────
    for p in DEMO_PATIENTS:
        db.add(Patient(**p))
    db.flush()

    # ── Doctors ───────────────────────────────────────────────────────────────
    doctors = []
    for d in DOCTORS:
        doc = Doctor(**d)
        db.add(doc)
        doctors.append(doc)
    db.flush()

    # ── Time slots — next 7 days, 9am-6pm, every 30 min ─────────────────────
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    base_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    for doctor in doctors:
        for day_offset in range(1, 8):  # tomorrow → next 7 days
            day = base_day + timedelta(days=day_offset)
            for hour in range(9, 18):  # 9 AM → 5:30 PM
                for minute in (0, 30):
                    slot_dt = day.replace(hour=hour, minute=minute)
                    db.add(TimeSlot(doctor_id=doctor.id, slot_datetime=slot_dt))

    db.commit()
    print("[seed] Database seeded with mock doctors and slots.")
