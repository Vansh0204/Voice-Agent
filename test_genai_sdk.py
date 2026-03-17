import asyncio, os, time
from dotenv import load_dotenv
load_dotenv()
from google import genai
from google.genai import types

async def test_genai():
    client = genai.Client() # Picks up GEMINI_API_KEY from env, wait, I need to assure it works.
    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
    start = time.time()
    response = await client.aio.models.generate_content_stream(model="gemini-2.5-flash", contents="Say hello as fast as you can to test latency.")
    first = True
    async for chunk in response:
        if first:
            print(f"First chunk latency: {(time.time() - start)*1000:.2f} ms")
            first = False
    print(f"Total: {(time.time() - start)*1000:.2f} ms")
asyncio.run(test_genai())
