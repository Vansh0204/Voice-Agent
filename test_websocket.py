import asyncio
import websockets
import json
import base64
import os
from dotenv import load_dotenv

load_dotenv()
url = "wss://api.deepgram.com/v1/listen?model=nova-2&language=en&encoding=linear16&sample_rate=16000"
headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}

async def ws_test():
    try:
        async with websockets.connect(url, additional_headers=headers) as ws:
            print("Connected to Deepgram WebSocket")
            
            # Send small blocks of mock audio interleaved with time blocks to prevent 1011 time out
            import math
            for _ in range(30): # simulate 3 seconds of sound
                chunk = os.urandom(3200) # 100ms
                await ws.send(chunk)
                await asyncio.sleep(0.1)
                
            print("Finished sending audio. Waiting for transcript...")
            
            for _ in range(5):
                 # wait for some potential text
                 try:
                     resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                     print("Deepgram:", resp)
                 except asyncio.TimeoutError:
                     print("Timeout waiting for transcript message")
                     break

    except Exception as e:
        print("Error:", e)

asyncio.run(ws_test())
