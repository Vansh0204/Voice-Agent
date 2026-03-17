import asyncio
import os
import time
from google import genai
from google.genai import types
from dotenv import load_dotenv
from backend.agents.tools.definitions import TOOLS

load_dotenv()

async def test():
    client = genai.Client(api_key=os.environ.get('GOOGLE_API_KEY'))
    model_id = "gemini-2.5-flash"
    
    gemini_tools = [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name=t["function"]["name"],
                    description=t["function"]["description"],
                    parameters=t["function"]["parameters"]
                ) for t in TOOLS
            ]
        )
    ]

    print("--- WITHOUT TOOLS ---")
    start = time.perf_counter()
    resp = await client.aio.models.generate_content(
        model=model_id,
        contents=["I want to book an appointment."]
    )
    print(f"Latency without tools: {(time.perf_counter() - start)*1000:.2f} ms")

    print("\n--- WITH TOOLS ---")
    start = time.perf_counter()
    resp = await client.aio.models.generate_content(
        model=model_id,
        contents=["I want to book an appointment."],
        config=types.GenerateContentConfig(tools=gemini_tools)
    )
    print(f"Latency with tools: {(time.perf_counter() - start)*1000:.2f} ms")

asyncio.run(test())
