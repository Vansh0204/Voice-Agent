import asyncio
import httpx
import os
import time
from dotenv import load_dotenv

load_dotenv()

async def test_deepgram_tts():
    url = "https://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=mp3"
    headers = {
        "Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}",
        "Content-Type": "application/json",
    }
    
    start = time.time()
    async with httpx.AsyncClient() as client:
        async with client.stream("POST", url, headers=headers, json={"text": "Hello, how are you today?"}) as resp:
            resp.raise_for_status()
            
            first = "Waiting"
            async for chunk in resp.aiter_bytes(chunk_size=2048):
                if chunk and first == "Waiting":
                    first = f"{(time.time() - start)*1000:.2f} ms"
                    print(f"First chunk: {first}")
                    break
    print(f"Total TTS setup+first chunk time: {first}")

asyncio.run(test_deepgram_tts())
