import asyncio
import httpx
import os
import time
from dotenv import load_dotenv

load_dotenv()

async def test():
    client = httpx.AsyncClient(http2=True)
    url = "https://api.deepgram.com/v1/speak?model=aura-asteria-en&encoding=linear16&sample_rate=16000"
    headers = {"Authorization": f"Token {os.environ.get('DEEPGRAM_API_KEY')}"}
    
    for i in range(5):
        start = time.perf_counter()
        async with client.stream("POST", url, headers=headers, json={"text": "Hello world"}) as resp:
            resp.raise_for_status()
            first = True
            async for chunk in resp.aiter_bytes():
                if first:
                    print(f"Call {i} - First chunk: {(time.perf_counter() - start)*1000:.2f} ms")
                    first = False
                    break
    await client.aclose()

asyncio.run(test())
