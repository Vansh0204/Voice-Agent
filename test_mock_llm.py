import asyncio
import websockets
import json
import time

async def simulate_call():
    uri = 'ws://localhost:8000/ws/call?phone=1234567890'
    async with websockets.connect(uri) as ws:
        msg = await ws.recv()
        print('Server:', msg)
        
        # We need realistic PCM audio to trigger Deepgram VAD
        # Send 1 second of 16kHz 16-bit PCM (silence)
        print("Sending 1 second of silence...")
        await ws.send(b'\x00' * 32000)
        
        # Send 2 seconds of random noise (simulating speech)
        import os
        print("Sending 2.5 seconds of noise (speech)...")
        await ws.send(os.urandom(80000))
        
        # Send another 1.5 seconds of silence
        print("Sending 1.5 seconds of silence...")
        await ws.send(b'\x00' * 48000)
        
        start = time.time()
        # Wait for transcripts & LLM response
        for _ in range(15):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                if isinstance(msg, bytes):
                    print(f'Server: Received {len(msg)} bytes audio chunk')
                else:
                    print('Server:', msg)
            except asyncio.TimeoutError:
                print("Timeout waiting for response...")
                break
        
        elapsed = time.time() - start
        print(f'Test finished in {elapsed:.2f}s.')

asyncio.run(simulate_call())
