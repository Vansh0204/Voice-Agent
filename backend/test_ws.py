import asyncio
import websockets
import json
import base64
import os
from dotenv import load_dotenv

load_dotenv()
agent_id = os.environ.get("ELEVENLABS_AGENT_ID")
api_key = os.environ.get("ELEVENLABS_API_KEY")

async def test():
    url = f"wss://api.elevenlabs.io/v1/convai/conversation?agent_id={agent_id}"
    headers = {"xi-api-key": api_key}
    async with websockets.connect(url, additional_headers=headers) as ws:
        print("Connected!")
        # Send a tiny bit of audio (pcm 16khz)
        empty_audio = b"\x00" * 4000
        await ws.send(json.dumps({
            "user_audio_chunk": base64.b64encode(empty_audio).decode("utf-8")
        }))
        
        for _ in range(5):
            msg = await ws.recv()
            data = json.loads(msg)
            print("Received event type:", data.get("type"))
            if data.get("type") == "audio":
                print(data.keys())
                print(data["audio_event"].keys())

asyncio.run(test())
