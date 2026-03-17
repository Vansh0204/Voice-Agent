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
    audio1 = await generate_speech_audio("I want to book an appointment.")
    audio2 = await generate_speech_audio("Tomorrow at 10 AM please.")
    
    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        await ws.recv() # session info
        
        # Turn 1
        print("\n--- TURN 1 ---")
        await ws.send(audio1)
        await ws.send(b'\x00' * 3200) # silence
        
        while True:
            msg = await ws.recv()
            if isinstance(msg, bytes): continue
            data = json.loads(msg)
            if data['type'] == 'latency':
                print(f"Turn 1 Latency: {data}")
            if data['type'] == 'audio_end':
                break
                
        # Turn 2
        print("\n--- TURN 2 ---")
        await asyncio.sleep(1) # Gap
        await ws.send(audio2)
        await ws.send(b'\x00' * 3200) # silence
        
        while True:
            msg = await ws.recv()
            if isinstance(msg, bytes): continue
            data = json.loads(msg)
            if data['type'] == 'latency':
                print(f"Turn 2 Latency: {data}")
            if data['type'] == 'audio_end':
                break

asyncio.run(simulate_call())
