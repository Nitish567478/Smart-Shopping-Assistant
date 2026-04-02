import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from google import genai
from google.genai import types

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
GEMINI_MODEL = "gemini-2.5-flash"


def load_env_file() -> None:
    if not ENV_FILE.exists():
        return

    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def build_prompt(user_message: str) -> str:
    return f"""
You are a shopping assistant.

User question:
{user_message}

Rules:
- Use live Google Search grounding to answer.
- Search the web for relevant current shopping results.
- If the user asks for price, list item names and their prices clearly.
- If multiple good options exist, show them as a short list.
- Mention source website names when useful.
- Add 1 to 3 relevant emojis in the reply to make it feel friendly.
- Keep the tone lively and helpful, but do not add meaningless spammy text.
- Keep the reply plain text, concise, and practical.
- Do not use markdown.
""".strip()


def offline_reply(user_message: str) -> str:
    return (
        f"Sorry 🙏 I understood '{user_message}', but I could not fetch live web data right now. "
        "Please check the Gemini API key and the internet connection, then restart the Python server."
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_env_file()
    yield


app = FastAPI(
    title="AI Shopping Assistant API",
    description="Shopping assistant powered by Gemini with live Google Search grounding",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str


@app.post("/chat", response_model=Dict[str, str])
async def chat(request: ChatRequest):
    user_message = request.message.strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message is required")

    client = get_gemini_client()
    if client is None:
        return {"reply": offline_reply(user_message)}

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=build_prompt(user_message),
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            ),
        )
        reply = (response.text or "").strip()
        return {"reply": reply or offline_reply(user_message)}
    except Exception:
        return {"reply": offline_reply(user_message)}


@app.get("/")
async def root():
    return {
        "message": "AI Shopping Assistant API",
        "status": "running",
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "mode": "live-google-search-grounded",
        "endpoints": {"chat": "POST /chat"},
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)

