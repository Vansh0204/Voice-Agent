import asyncio
import websockets
import json
import time

async def simulate_call():
    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        msg = await ws.recv()
        print('Server:', msg)
        
        # Audio simulating 'Book an appointment'
        # We'll just generate noise that looks like speech to Deepgram
        import os
        import struct
        import math
        
        def create_sine_wave(freq, sample_rate, duration):
            num_samples = int(sample_rate * duration)
            data = b""
            for i in range(num_samples):
                value = int(16000.0 * math.sin(2.0 * math.pi * freq * i / sample_rate))
                data += struct.pack("<h", value)
            return data

        print("Sending simulated speech (sine wave)...")
        # 2 seconds of audio
        audio = create_sine_wave(440.0, 16000, 2.0)
        
        chunk_size = 3200
        for i in range(0, len(audio), chunk_size):
            await ws.send(audio[i:i+chunk_size])
            await asyncio.sleep(0.05) # Send slightly faster than real-time

        # Then send silence
        print("Sending silence...")
        silence = b'\x00' * 32000 # 1 second
        for i in range(0, len(silence), chunk_size):
            await ws.send(silence[i:i+chunk_size])
            await asyncio.sleep(0.05)
            
        print("Waiting for response...")
        for _ in range(10):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
                if isinstance(msg, bytes):
                    print(f'Server: Audio chunk ({len(msg)} bytes)')
                else:
                    print('Server:', msg)
            except asyncio.TimeoutError:
                break
        
        print('Test finished.')

asyncio.run(simulate_call())
