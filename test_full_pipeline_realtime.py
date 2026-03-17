import asyncio
import websockets
import json
import httpx
import os
import time
from dotenv import load_dotenv

load_dotenv()

async def generate_speech_audio(text):
    url = "https://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=linear16&sample_rate=16000"
    headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=headers, json={"text": text})
        resp.raise_for_status()
        return resp.content

async def simulate_call():
    print("Generating speech audio...")
    audio_bytes = await generate_speech_audio("Book an appointment with Doctor Sharma.")
    
    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        await ws.recv() # session info
        
        chunk_size = 3200 # 100ms
        print("Streaming audio in real-time...")
        for i in range(0, len(audio_bytes), chunk_size):
            await ws.send(audio_bytes[i:i+chunk_size])
            await asyncio.sleep(0.1) # Exactly 100ms wait
            
        print("Audio finished. Waiting for results...")
        
        results = []
        while True:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=10.0)
                if isinstance(msg, bytes): continue
                data = json.loads(msg)
                if data['type'] == 'latency':
                    results.append(data)
                elif data['type'] == 'audio_end':
                    break
            except asyncio.TimeoutError: break
        
        if results:
            last = results[-1]
            print("\n--- REAL-TIME PERFORMANCE ---")
            print(f"STT: {last.get('stt_latency_ms')} ms")
            print(f"LLM: {last.get('llm_latency_ms')} ms")
            print(f"TTS: {last.get('tts_latency_ms')} ms")
            print(f"E2E: {last.get('e2e_latency_ms')} ms")

asyncio.run(simulate_call())
