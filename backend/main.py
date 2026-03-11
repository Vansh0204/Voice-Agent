"""
FastAPI application entrypoint for the 2Care Voice Agent.

Startup sequence:
  1. Init DB tables and seed mock data
  2. Register WebSocket and REST API routers
  3. Configure CORS for frontend
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from backend.db.database import init_db, SessionLocal
from backend.db.seed import seed_db
from backend.api.websocket import router as ws_router
from backend.api.rest import router as rest_router
from backend.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("2care_startup_begin")
    init_db()
    db = SessionLocal()
    try:
        seed_db(db)
    finally:
        db.close()
    
    # Start campaign scheduler
    from backend.campaigns.scheduler import campaign_scheduler
    campaign_scheduler.start()
    
    logger.info("2care_startup_complete")
    yield
    logger.info("2care_shutdown")


app = FastAPI(
    title="2Care Voice AI Agent",
    description="Real-time multilingual voice agent for clinical appointment booking",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(ws_router)
app.include_router(rest_router)


@app.get("/")
async def root():
    return {
        "service": "2Care Voice AI Agent",
        "version": "1.0.0",
        "docs": "/docs",
        "websocket": "ws://localhost:8000/ws/call?phone=<patient_phone>",
    }
