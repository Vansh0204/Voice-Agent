"""
Agent factory: decides which LLM provider to use based on settings.
"""

import os
from backend.config import settings
from backend.agents.orchestrator import VoiceAgent as GeminiAgent
from backend.agents.openai_agent import OpenAIVoiceAgent as OpenAIAgent
from backend.memory.session import SessionMemory
from backend.memory.persistent import PersistentMemory
from backend.agents.tools.executor import ToolExecutor

def get_voice_agent(
    session_id: str,
    memory: SessionMemory,
    persistent: PersistentMemory,
    executor: ToolExecutor,
    patient_id: int,
):
    provider = settings.llm_provider.lower()
    
    if provider == "openai":
        return OpenAIAgent(session_id, memory, persistent, executor, patient_id)
    else:
        return GeminiAgent(session_id, memory, persistent, executor, patient_id)
