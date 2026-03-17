import asyncio
import websockets
import json
import os
import io
import wave
from dotenv import load_dotenv

load_dotenv()
url = "wss://api.deepgram.com/v1/listen?model=nova-2&language=en&encoding=linear16&sample_rate=16000"
headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}

# Create a small valid 16kHz sine wave to send
def create_sine_wave(freq, sample_rate, duration):
    import math
    import struct
    num_samples = int(sample_rate * duration)
    data = b""
    for i in range(num_samples):
        value = int(32767.0 * math.sin(2.0 * math.pi * freq * i / sample_rate))
        data += struct.pack("<h", value)
    return data

async def ws_test():
    try:
        async with websockets.connect(url, additional_headers=headers) as ws:
            print("Connected to Deepgram WebSocket")
            
            # Send 2 seconds of a 440Hz tone (A4)
            audio_data = create_sine_wave(440.0, 16000, 2.0)
            
            chunk_size = 3200
            for i in range(0, len(audio_data), chunk_size):
                await ws.send(audio_data[i:i+chunk_size])
                await asyncio.sleep(0.1) # Simulate real-time streaming
                
            print("Finished sending sine wave tone. Sending empty bytes for silence...")
            for i in range(10):
                await ws.send(b'\x00' * 3200)
                await asyncio.sleep(0.1)

            print("Closing stream with final message...")
            await ws.send(json.dumps({"type": "CloseStream"}).encode("utf-8"))
            
            print("Waiting for final transcripts...")
            while True:
                 try:
                     resp = await asyncio.wait_for(ws.recv(), timeout=3.0)
                     print("Deepgram Results:", resp)
                     if '"is_final":true' in str(resp):
                         print("FINALLY GOT FINAL")
                 except websockets.exceptions.ConnectionClosed:
                     print("Deepgram closed connection normally.")
                     break
                 except asyncio.TimeoutError:
                     print("Timeout waiting for transcript message")
                     break

    except Exception as e:
        print("Error:", e)

asyncio.run(ws_test())
