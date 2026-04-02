import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List

import google.generativeai as genai
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
TAXONOMY_FILE = BASE_DIR / "catalog_taxonomy.json"
GEMINI_MODEL = "gemini-1.5-flash"

catalog_taxonomy: List[Dict[str, object]] = []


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


def load_taxonomy() -> List[Dict[str, object]]:
    if not TAXONOMY_FILE.exists():
        return []

    with TAXONOMY_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    return data if isinstance(data, list) else []


def get_gemini_model():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    genai.configure(api_key=api_key)
    return genai.GenerativeModel(GEMINI_MODEL)


def direct_reply_fallback(user_message: str) -> str:
    return (
        f"I can understand the request '{user_message}', but Gemini is not available right now. "
        "Please add a valid GEMINI_API_KEY in python-backend/.env and restart the Python server."
    )


def build_prompt(user_message: str) -> str:
    return f"""
You are a shopping assistant.

User question:
{user_message}

Supported shopping taxonomy:
{json.dumps(catalog_taxonomy, indent=2)}

Rules:
- First analyze what the user is asking.
- Reply directly to the user's question.
- Do not rely on any local products.json catalog.
- If the user asks for a product category, suggest realistic examples from the supported taxonomy.
- If the user asks for price, give a helpful plain-text answer and be honest when an exact live price cannot be verified.
- If the user asks for product options, give a concise list of relevant products or subcategories.
- Keep the answer short, natural, and plain text.
- Do not use markdown.
""".strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global catalog_taxonomy
    load_env_file()
    catalog_taxonomy = load_taxonomy()
    print(f"Loaded {len(catalog_taxonomy)} taxonomy categories")
    yield
    print("Server shutdown")


app = FastAPI(
    title="AI Shopping Assistant API",
    description="Shopping assistant powered directly by Gemini",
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

    model = get_gemini_model()
    if model is None:
        return {"reply": direct_reply_fallback(user_message)}

    prompt = build_prompt(user_message)

    try:
        response = model.generate_content(prompt)
        reply = (response.text or "").strip()
        return {"reply": reply or direct_reply_fallback(user_message)}
    except Exception:
        return {"reply": direct_reply_fallback(user_message)}


@app.get("/")
async def root():
    return {
        "message": "AI Shopping Assistant API",
        "status": "running",
        "taxonomy_categories": len(catalog_taxonomy),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "mode": "direct-gemini",
        "endpoints": {"chat": "POST /chat"},
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
