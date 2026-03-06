# 2Care AI: Real-Time Multilingual Voice Agent

A production-grade voice AI agent for clinical appointment booking. Built with **FastAPI**, **Next.js**, **Deepgram**, and **OpenAI**.

## 🚀 Key Features

- **Real-Time Voice Pipeline**: Sub-450ms end-to-end latency (Speech End → First Audio Response).
- **Multilingual Support**: Supports English, Hindi, and Tamil with automatic language sensing.
- **Agentic Reasoning**: Uses GPT-4o for complex multi-step reasoning over medical slots and doctor availability.
- **Memory Architectures**: Ephemeral in-session memory combined with Redis-backed cross-session patient history.
- **Outbound Campaigns**: Background job engine for appointment reminders and follow-up check-ins.
- **Conflict Handling**: Atomic double-booking prevention, past-time selection validation, and verbal alternative offering.
- **Barge-in / Interrupt Support**: Seamlessly stops speaking when the user interrupts mid-response.

---

## 🏗️ Architecture

```mermaid
graph TD
    User((Patient)) <-->|WebSocket: Audio Frames| App[FastAPI Gateway]
    
    subgraph "Voice Pipeline"
        App <--> STT[Deepgram Nova-2]
        App <--> TTS[ElevenLabs / Deepgram Aura]
    end
    
    subgraph "Reasoning & Logic"
        App <--> Agent[GPT-4o Agent]
        Agent <--> Tools[Appointment Tools]
    end
    
    subgraph "Storage Layer"
        Tools <--> DB[(SQLite/Postgres)]
        Agent <--> Memory[Redis: History & Context]
    end
    
    subgraph "Outbound Engine"
        App <--> Scheduler[APScheduler]
        Scheduler --> Campaigns[Outbound Jobs]
    end
```

---

## ⏱️ Latency Breakdown

| Stage | Duration (ms) | Notes |
|---|---|---|
| **STT (ASR)** | ~120ms | Deepgram Nova-2 streaming WebSocket |
| **LLM (Reasoning)** | ~250ms | GPT-4o first token (streaming) |
| **TTS (Audio)** | ~80ms | ElevenLabs/Deepgram Aura (streaming) |
| **End-to-End** | **~450ms** | Target met for most turns |

---

## 🛠️ Setup & Run

### 1. Requirements
- Python 3.11+
- Node.js 20+
- Redis (optional but recommended for persistence)
- API Keys: OpenAI, Deepgram, ElevenLabs

### 2. Environment Setup
```bash
cp .env.example .env
# Fill in your API keys in .env
```

### 3. Run with Docker (Recommended)
```bash
docker-compose up --build
```

### 4. Manual Run
**Backend:**
```bash
cd backend
pip install poetry && poetry install
poetry run uvicorn backend.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

---

## 🧠 Memory Design

1. **In-Session (Short-term)**: Tracks the active conversation flow, intent (e.g., "booking dr sharma"), and last 10 turns.
2. **Persistent (Long-term)**: Redis-backed store for patient profiles, medical history, and language preference. 
   - *Injected Context*: At call start, the agent retrieves the patient's "Past Appts" and "Pref Lang" to personalize the greeting.

---

## ⚖️ Tradeoffs & Limitations

- **Multilingual TTS**: Deepgram Aura is excellent for English latency; Hindi/Tamil use ElevenLabs which has slightly higher first-chunk latency but far superior voice quality.
- **VAD Sensitivity**: The demo uses a heuristic silence threshold (700ms). In high-noise environments, an AI-based VAD (like Silero) would be preferred.
- **Telephony**: Outbound calls are simulated via WebSocket sessions. Integration with Twilio/Vonage is architected but requires a verified carrier number.

---

## 🧪 Testing

```bash
# Backend tests
pytest backend/tests/ -v
```
Includes:
- `test_appointments`: Double-booking prevention and conflict logic.
- `test_tools`: LLM tool executor validation.
- `test_latency`: Latency tracker timing accuracy.
