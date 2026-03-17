import asyncio
from google import genai
import os
import time
from dotenv import load_dotenv

load_dotenv()

async def test_genai():
    client = genai.Client()
    start = time.time()
    response = await client.aio.models.generate_content_stream(
        model="gemini-2.5-flash", 
        contents="Write a 300 word essay about the history of medicine."
    )
    first = True
    async for chunk in response:
        if first:
            print(f"First chunk: {(time.time() - start)*1000:.2f} ms")
            first = False
        print(f"[{time.time()-start:.2f}s] Chunk length: {len(chunk.text)}")
    print(f"Total: {(time.time() - start)*1000:.2f} ms")

asyncio.run(test_genai())
