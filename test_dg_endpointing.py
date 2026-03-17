import asyncio
import websockets
import json
import os
import math
import struct
from dotenv import load_dotenv

load_dotenv()
url = "wss://api.deepgram.com/v1/listen?model=nova-2&language=en&encoding=linear16&sample_rate=16000&endpointing=500&interim_results=true"
headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}

def create_sine_wave(freq, sample_rate, duration):
    num_samples = int(sample_rate * duration)
    data = b""
    for i in range(num_samples):
        value = int(10000.0 * math.sin(2.0 * math.pi * freq * i / sample_rate))
        data += struct.pack("<h", value)
    return data

async def ws_test():
    try:
        async with websockets.connect(url, additional_headers=headers) as ws:
            print("Connected to Deepgram WebSocket")
            
            # Send 2 seconds of a sine wave (pretend speech)
            audio_data = create_sine_wave(440.0, 16000, 2.0)
            chunk_size = 3200
            for i in range(0, len(audio_data), chunk_size):
                await ws.send(audio_data[i:i+chunk_size])
                await asyncio.sleep(0.1)
                
            print("Finished sending fake speech. Sending silence...")
            for i in range(20):
                await ws.send(b'\x00' * 3200)
                await asyncio.sleep(0.1)
                
                # Check for msgs
                try:
                    resp = await asyncio.wait_for(ws.recv(), timeout=0.1)
                    print(f"Message at {i*0.1}s silence:", resp)
                except asyncio.TimeoutError:
                    pass
            print("Done")

    except Exception as e:
        print("Error:", e)
        if hasattr(e, 'response'):
             print(e.response.status_code, e.response.body)

asyncio.run(ws_test())
