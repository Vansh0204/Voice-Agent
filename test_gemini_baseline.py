import asyncio
import os
import time
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

async def test():
    client = genai.Client(api_key=os.environ.get('GOOGLE_API_KEY'))
    model_id = "gemini-1.5-flash-8b"
    
    start = time.perf_counter()
    response_stream = await client.aio.models.generate_content_stream(
        model=model_id,
        contents=["Hello! How can I help you? Just say hi back."],
        config=types.GenerateContentConfig(
            system_instruction="You are a helpful assistant. Be extremely fast.",
        )
    )
    
    first = None
    async for chunk in response_stream:
        if first is None:
            first = time.perf_counter()
            print(f"First chunk latency: {(first - start)*1000:.2f} ms")
        for part in chunk.candidates[0].content.parts:
            if part.text:
                print(part.text, end="", flush=True)
    print(f"\nTotal time: {(time.perf_counter() - start)*1000:.2f} ms")

asyncio.run(test())
