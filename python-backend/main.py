import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import google.generativeai as legacy_genai

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None

BASE_DIR = Path(__file__).resolve().parent
PRODUCTS_FILE = BASE_DIR / "products.json"
ENV_FILE = BASE_DIR / ".env"
GEMINI_MODEL = "gemini-1.5-flash"
GEMINI_LIVE_MODEL = "gemini-2.5-flash"

products: List[Dict[str, Any]] = []
MAX_RESULTS = 10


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


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", value.lower())


def canonical_token(token: str) -> str:
    aliases = {
        "tshirt": "tshirt",
        "tee": "tshirt",
        "tees": "tshirt",
        "shirt": "tshirt",
        "shirts": "tshirt",
        "tv": "tv",
        "television": "tv",
        "tvs": "tv",
        "pant": "pants",
        "pants": "pants",
        "trouser": "pants",
        "trousers": "pants",
        "mens": "men",
    }
    return aliases.get(token, token)


def query_tokens(query: str) -> set[str]:
    return {
        canonical_token(token)
        for token in normalize_text(query).split()
        if len(token) > 1 and token not in {"show", "give", "need", "want", "with", "about", "please", "me"}
    }


def numeric_tokens(tokens: set[str]) -> set[str]:
    return {token for token in tokens if any(char.isdigit() for char in token)}


def product_search_blob(product: Dict[str, Any]) -> str:
    parts = [
        product.get("name", ""),
        product.get("brand", ""),
        product.get("category", ""),
        product.get("description", ""),
    ]
    normalized = normalize_text(" ".join(parts))
    return " ".join(canonical_token(token) for token in normalized.split())


def load_products() -> List[Dict[str, Any]]:
    if not PRODUCTS_FILE.exists():
        raise FileNotFoundError(f"{PRODUCTS_FILE} not found")

    with PRODUCTS_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("products.json must contain a list of products")

    return data


def get_gemini_model():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    legacy_genai.configure(api_key=api_key)
    return legacy_genai.GenerativeModel(GEMINI_MODEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global products
    load_env_file()
    products = load_products()
    print(f"Loaded {len(products)} products from products.json")
    yield
    print("Server shutdown")


app = FastAPI(
    title="AI Shopping Assistant API",
    description="Shopping assistant backed by product catalog data and Gemini",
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


def search_products(query: str) -> List[Dict[str, Any]]:
    tokens = query_tokens(query)
    if not tokens:
        return []

    required_numeric_tokens = numeric_tokens(tokens)
    ranked: List[tuple[float, Dict[str, Any]]] = []
    for product in products:
        blob = product_search_blob(product)
        name = normalize_text(product.get("name", ""))
        brand = normalize_text(product.get("brand", ""))
        category = normalize_text(product.get("category", ""))
        product_tokens = set(blob.split())
        score = 0.0
        matched_tokens: set[str] = set()

        if required_numeric_tokens and not required_numeric_tokens.issubset(product_tokens):
            continue

        for token in tokens:
            if token in name:
                score += 4
                matched_tokens.add(token)
            if token in brand:
                score += 3
                matched_tokens.add(token)
            if token in category:
                score += 2
                matched_tokens.add(token)
            if token in blob:
                score += 1
                matched_tokens.add(token)

        minimum_matches = 1 if len(tokens) == 1 else 2
        if len(matched_tokens) < minimum_matches:
            continue

        if score > 0:
            ranked.append((score, product))

    ranked.sort(key=lambda item: (-item[0], item[1]["price"]))
    return [product for _, product in ranked]


def unavailable_product_reply(user_message: str) -> str:
    return f"I could not find an exact catalog match for '{user_message}'."


def product_link(product: Dict[str, Any]) -> str:
    return product.get("buy_link", "").strip()


def format_catalog_reply(user_message: str, matched_products: List[Dict[str, Any]]) -> str:
    if not matched_products:
        return unavailable_product_reply(user_message)

    sorted_products = sorted(matched_products, key=lambda product: product["price"])
    lowered = normalize_text(user_message)
    wants_price = any(word in lowered.split() for word in {"price", "cost", "rate", "cheapest", "lowest"})

    if wants_price:
        lines = ["Here are the matching products and prices:"]
        for product in sorted_products[:MAX_RESULTS]:
            lines.append(f"- {product['name']} ({product['brand']}): Rs. {product['price']:,}")
        cheapest = sorted_products[0]
        cheapest_link = product_link(cheapest)
        if cheapest_link:
            lines.append("")
            lines.append(
                f"Lowest price link: {cheapest['name']} - {cheapest_link}"
            )
        return "\n".join(lines)

    lines = ["Here are the closest matching products:"]
    for product in sorted_products[:MAX_RESULTS]:
        lines.append(
            f"- {product['name']} ({product['brand']}) - Rs. {product['price']:,} | {product['category']}"
        )
    cheapest = sorted_products[0]
    cheapest_link = product_link(cheapest)
    if cheapest_link:
        lines.append("")
        lines.append(
            f"Lowest price link: {cheapest['name']} - {cheapest_link}"
        )
    return "\n".join(lines)


def build_prompt(user_message: str, relevant_products: List[Dict[str, Any]], full_catalog: bool) -> str:
    scope_label = "Available products" if full_catalog else "Relevant matched products"
    return f"""
You are a shopping assistant for this store.

User question:
{user_message}

{scope_label}:
{json.dumps(relevant_products, indent=2)}

Rules:
- First understand the exact user question, then answer only that question.
- Use only the catalog data shown above.
- Never substitute a different model, version, or product just because the brand is similar.
- If the user asks for a product that is not present exactly, clearly say it is not available in the catalog.
- If multiple products truly match, mention only those real matches.
- If a product has a buy_link field, include the lowest-price matching product link in the answer.
- Show up to 10 matching products when available.
- Keep the reply plain text, concise, and natural.
- Do not use markdown.
""".strip()


def ask_gemini(user_message: str, matched_products: List[Dict[str, Any]]) -> str:
    model = get_gemini_model()
    if model is None:
        return format_catalog_reply(user_message, matched_products)

    prompt = build_prompt(user_message, matched_products, full_catalog=False)

    try:
        response = model.generate_content(prompt)
        reply = (response.text or "").strip()
        return reply or format_catalog_reply(user_message, matched_products)
    except Exception:
        return format_catalog_reply(user_message, matched_products)


@app.post("/chat", response_model=Dict[str, str])
async def chat(request: ChatRequest):
    user_message = request.message.strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message is required")

    matched_products = search_products(user_message)
    print(f"Query: {user_message} | matches: {len(matched_products)}")

    if matched_products:
        reply = ask_gemini(user_message, matched_products)
        return {"reply": reply}

    model = get_gemini_model()
    if model is None:
        return {"reply": unavailable_product_reply(user_message)}

    prompt = build_prompt(user_message, products, full_catalog=True)

    try:
        response = model.generate_content(prompt)
        reply = (response.text or "").strip()
        return {"reply": reply or unavailable_product_reply(user_message)}
    except Exception:
        return {"reply": unavailable_product_reply(user_message)}


@app.get("/")
async def root():
    return {
        "message": "AI Shopping Assistant API",
        "status": "running",
        "products_count": len(products),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "endpoints": {"chat": "POST /chat"},
    }


@app.get("/products")
async def get_products():
    return {"products": products, "count": len(products)}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)

