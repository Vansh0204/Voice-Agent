import asyncio
import os
import sys
from dotenv import load_dotenv

# Add current dir to path
sys.path.append(os.getcwd())

from backend.config import settings
from backend.core.stt import DeepgramSTT

async def test_stt():
    print(f"Testing DeepgramSTT class...")
    print(f"Using key: {settings.deepgram_api_key[:10]}...")
    
    def on_transcript(text, confidence):
        print(f"Transcript: {text} ({confidence})")

    try:
        async with DeepgramSTT(on_transcript=on_transcript) as stt:
            print("SUCCESS: Connection established via DeepgramSTT class!")
            # Send a tiny bit of silence
            await stt.send(b'\x00' * 3200) 
            await asyncio.sleep(1)
    except Exception as e:
        print(f"FAILED to connect via DeepgramSTT class: {e}")
        import websockets
        if isinstance(e, websockets.exceptions.InvalidStatus):
            print(f"Status code: {e.response.status_code}")
            # Try to see if we can get the body or headers
            print(f"Response headers: {e.response.headers}")

if __name__ == "__main__":
    load_dotenv()
    asyncio.run(test_stt())
