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
    audio_bytes = await generate_speech_audio("I'd like to book an appointment with a cardiologist for tomorrow.")
    
    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        await ws.recv() # session info
        
        chunk_size = 1600 # 50ms
        print(f"Streaming {len(audio_bytes)} bytes of audio...")
        for i in range(0, len(audio_bytes), chunk_size):
            await ws.send(audio_bytes[i:i+chunk_size])
            await asyncio.sleep(0.045)
            
        # Send 1 second of silence to trigger endpointing
        print("Sending silence...")
        for _ in range(10):
            await ws.send(b'\x00' * 3200) # 100ms silence
            await asyncio.sleep(0.1)
            
        print("Audio stream finished. Waiting for turn to complete...")
        
        while True:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=15.0)
                if isinstance(msg, bytes): 
                    continue
                data = json.loads(msg)
                if data['type'] == 'transcript':
                    print(f"Transcript Received: '{data['text']}'")
                elif data['type'] == 'latency':
                    print("\n--- LATENCY REPORT ---")
                    for k, v in data.items():
                        if 'ms' in k: print(f"{k}: {v} ms")
                elif data['type'] == 'audio_end':
                    print("Agent finished speaking.")
                    break
            except asyncio.TimeoutError:
                print("Timed out waiting for response.")
                break

if __name__ == "__main__":
    asyncio.run(simulate_call())
