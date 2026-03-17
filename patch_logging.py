import re

with open("backend/api/websocket.py", "r") as f:
    ws_content = f.read()

ws_content = ws_content.replace(
    """    def on_transcript(text: str, confidence: float) -> None:
        asyncio.get_event_loop().call_soon_threadsafe(
            transcript_queue.put_nowait, text
        )""",
    """    def on_transcript(text: str, confidence: float) -> None:
        print(f"DEBUG: on_transcript called with text: {text}")
        asyncio.get_event_loop().call_soon_threadsafe(
            transcript_queue.put_nowait, text
        )"""
)

ws_content = ws_content.replace(
    """                        text = await transcript_queue.get()""",
    """                        text = await transcript_queue.get()
                        print(f"DEBUG: process_transcripts popped text: {text}")"""
)

with open("backend/api/websocket.py", "w") as f:
    f.write(ws_content)

with open("backend/core/stt.py", "r") as f:
    stt_content = f.read()

stt_content = stt_content.replace(
    """                    if is_final and transcript and len(transcript) > 1:""",
    """                    print(f"DEBUG: Deepgram msg: {msg_type}, final: {is_final}, transcript: '{transcript}'")
                    if is_final and transcript and len(transcript) > 1:
                        print("DEBUG: Condition met, calling callbacks")"""
)

with open("backend/core/stt.py", "w") as f:
    f.write(stt_content)
