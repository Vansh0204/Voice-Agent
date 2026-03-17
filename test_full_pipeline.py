import asyncio
import websockets
import json
import httpx
import os
import io
from dotenv import load_dotenv

load_dotenv()

async def generate_speech_audio(text):
    # Use deepgram TTS via REST to get MP3 or raw audio
    url = "https://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=linear16&sample_rate=16000"
    headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=headers, json={"text": text})
        resp.raise_for_status()
        return resp.content

async def simulate_call():
    print("Generating speech audio for testing...")
    audio_bytes = await generate_speech_audio("I want to book an appointment with Doctor Sharma for tomorrow.")
    print(f"Got {len(audio_bytes)} bytes of linear16 audio.")

    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        msg = await ws.recv()
        print('Server (Initial):', msg)
        
        # Send audio in chunks to simulate streaming
        chunk_size = 3200 # 100ms
        print("Sending audio to WebSocket...")
        for i in range(0, len(audio_bytes), chunk_size):
            await ws.send(audio_bytes[i:i+chunk_size])
            await asyncio.sleep(0.05)
            
        # Send silence to trigger endpointing
        print("Sending silence...")
        for _ in range(15):
             await ws.send(b'\x00' * 3200)
             await asyncio.sleep(0.1)

        print("Waiting for response...")
        final_latencies = []
        for _ in range(20):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                if isinstance(msg, bytes):
                    pass # print(f"Server: Audio chunk ({len(msg)} bytes)")
                else:
                    data = json.loads(msg)
                    print('Server JSON:', data["type"])
                    if data["type"] == "agent_text":
                         print("  TEXT:", data["text"])
                    elif data["type"] == "latency":
                         print("  LATENCY:", data)
                         final_latencies.append(data)
                    elif data["type"] == "transcript":
                         print("  TRANSCRIPT:", data["text"])
            except asyncio.TimeoutError:
                print("Timeout")
                break
        
        print('Test finished.')
        if final_latencies:
            print("Final reported LLM latency:", final_latencies[-1].get("llm_latency_ms"))

asyncio.run(simulate_call())
