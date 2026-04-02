import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List

import google.generativeai as genai
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
PRODUCTS_FILE = BASE_DIR / "products.json"
GEMINI_MODEL = "gemini-1.5-flash"

products: List[Dict[str, Any]] = []


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", value.lower())


def query_tokens(query: str) -> set[str]:
    return {
        token
        for token in normalize_text(query).split()
        if len(token) > 1 and token not in {"show", "give", "need", "want", "with", "about", "please"}
    }


def product_search_blob(product: Dict[str, Any]) -> str:
    parts = [
        product.get("name", ""),
        product.get("brand", ""),
        product.get("category", ""),
        product.get("description", ""),
    ]
    return normalize_text(" ".join(parts))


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

    genai.configure(api_key=api_key)
    return genai.GenerativeModel(GEMINI_MODEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global products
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

    ranked: List[tuple[float, Dict[str, Any]]] = []
    for product in products:
        blob = product_search_blob(product)
        name = normalize_text(product.get("name", ""))
        brand = normalize_text(product.get("brand", ""))
        category = normalize_text(product.get("category", ""))
        score = 0.0

        for token in tokens:
            if token in name:
                score += 4
            if token in brand:
                score += 3
            if token in category:
                score += 2
            if token in blob:
                score += 1

        if score > 0:
            ranked.append((score, product))

    ranked.sort(key=lambda item: (-item[0], item[1]["price"]))
    return [product for _, product in ranked]


def recommendations(found_products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not found_products:
        return []

    matched_names = {product["name"] for product in found_products}
    preferred_category = found_products[0].get("category")
    recs = [
        product
        for product in products
        if product.get("category") == preferred_category and product["name"] not in matched_names
    ]
    recs.sort(key=lambda product: product["price"])
    return recs[:3]


def format_catalog_reply(found_products: List[Dict[str, Any]], user_message: str) -> str:
    sorted_results = sorted(found_products, key=lambda product: product["price"])
    first = sorted_results[0]
    question = user_message.lower()

    if any(word in question for word in ["cheapest", "lowest", "low price", "best price", "minimum"]):
        return (
            f"The cheapest matching product is {first['name']} by {first['brand']} for "
            f"Rs. {first['price']:,}. Category: {first['category']}."
        )

    if any(word in question for word in ["price", "cost", "kitne", "rate"]):
        lines = ["Here are the matching product prices:"]
        for product in sorted_results[:5]:
            lines.append(
                f"- {product['name']} ({product['brand']}): Rs. {product['price']:,}"
            )
        return "\n".join(lines)

    lines = ["Matching products sorted by price:"]
    for product in sorted_results[:5]:
        lines.append(
            f"- {product['name']} | {product['brand']} | Rs. {product['price']:,} | {product['category']}"
        )

    extra = recommendations(sorted_results)
    if extra:
        lines.append("")
        lines.append("You might also like:")
        for product in extra:
            lines.append(f"- {product['name']} ({product['brand']}) - Rs. {product['price']:,}")

    return "\n".join(lines)


def ask_gemini(user_message: str, matched_products: List[Dict[str, Any]]) -> str:
    model = get_gemini_model()
    if model is None:
        return format_catalog_reply(matched_products, user_message)

    catalog_for_prompt = matched_products if matched_products else products
    prompt = f"""
You are a shopping assistant for this store.

User question:
{user_message}

Relevant products:
{json.dumps(catalog_for_prompt, indent=2)}

Rules:
- Answer the exact question the user asked first.
- Use only the products and prices provided above.
- If the user asks for price, mention the exact matching prices clearly.
- If there are multiple matches, present them in ascending price order.
- If nothing matches, say that clearly and suggest a nearby category or brand from the catalog.
- Keep the reply plain text, easy to read, and under 140 words.
- Do not use markdown like **bold**.
""".strip()

    response = model.generate_content(prompt)
    return (response.text or "").strip()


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
        return {
            "reply": (
                "I could not find a matching product in products.json. "
                "Try asking by brand, category, or product name like Nike shoes, iPhone, or laptops."
            )
        }

    prompt = f"""
You are a shopping assistant for this store.

Available products:
{json.dumps(products, indent=2)}

User question:
{user_message}

Rules:
- Answer based only on the catalog above.
- If the product is not available, say it is not in the catalog.
- Keep the reply plain text and concise.
- Do not use markdown.
""".strip()

    response = model.generate_content(prompt)
    return {"reply": (response.text or "").strip()}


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
