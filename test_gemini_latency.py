import asyncio
import google.generativeai as genai
import os
import time
from dotenv import load_dotenv
load_dotenv()
genai.configure(api_key=os.environ.get('GOOGLE_API_KEY'))

async def main():
    model = genai.GenerativeModel('models/gemini-2.5-flash')
    start = time.time()
    resp = await model.generate_content_async("Respond with 'Hello' as fast as possible.", stream=True)
    first = True
    async for chunk in resp:
        if first:
             print(f"First chunk in {(time.time() - start)*1000:.2f} ms")
             first = False
    print(f"Total time {(time.time() - start)*1000:.2f} ms")

asyncio.run(main())
