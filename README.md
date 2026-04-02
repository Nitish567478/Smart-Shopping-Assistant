# 🛒 Amazon-like AI Chatbot (Node.js + Python + Gemini API)

This project is an **AI-powered e-commerce chatbot** that works like a mini Amazon assistant.

Users can:

* Search products
* Get prices sorted from **lowest to highest**
* Receive smart recommendations
* Ask natural language queries

---

# 🚀 Features

* 🔍 Product search (like Amazon)
* 💰 Automatic price sorting (low → high)
* 🧠 AI-powered recommendations (Gemini)
* ⚡ Fast backend (Node.js + FastAPI)
* 📦 Scalable (ready for database upgrade)

---

# 🏗️ Project Structure

```
project/
│
├── frontend/
│   └── index.html
│
├── node-backend/
│   └── server.js
│
├── python-backend/
│   ├── main.py
│   └── products.json
│
└── README.md
```

---

# ⚙️ Setup Instructions

## 1. Clone Project

```
git clone <your-repo-url>
cd project
```

---

## 2. Node.js Backend

```
cd node-backend
npm install express axios cors
node server.js
```

Runs on: http://localhost:3000

---

## 3. Python Backend

```
pip install fastapi uvicorn google-generativeai
uvicorn main:app --reload
```

Runs on: http://localhost:8000

---

## 4. Add Gemini API Key

Get API key: https://aistudio.google.com/

In `python-backend/main.py`:

```python
import google.generativeai as genai
genai.configure(api_key="YOUR_GEMINI_API_KEY")
```

---

# 📦 Product Database (python-backend/products.json)

```json
[
  {"name": "Nike Air Max", "brand": "Nike", "price": 3500, "category": "shoes"},
  {"name": "Nike Revolution", "brand": "Nike", "price": 2500, "category": "shoes"},
  {"name": "Adidas Run Pro", "brand": "Adidas", "price": 2800, "category": "shoes"},
  {"name": "Puma Sport X", "brand": "Puma", "price": 2200, "category": "shoes"}
]
```

---

# 🧠 Core Logic (Python Backend)

## ✅ Key Features:

* Detect product intent
* Filter products
* Sort by price (LOW → HIGH)
* Generate recommendations

---

# 🌐 Node.js Backend Code (node-backend/server.js)

```js
const express = require("express");
const axios = require("axios");
const cors = require("cors");

const app = express();
app.use(express.json());
app.use(cors());

app.post("/chat", async (req, res) => {
  try {
    const response = await axios.post("http://localhost:8000/chat", {
      message: req.body.message
    });
    res.json({ reply: response.data.reply });
  } catch (error) {
    res.status(500).json({ reply: "Service temporarily unavailable. Please start Python backend." });
  }
});

app.listen(3000, () => console.log("Node server running on port 3000"));
```

---

# 💻 Frontend (frontend/index.html)

```html
<!DOCTYPE html>
<html>
<head>
  <title>AI Shopping Assistant</title>
  <style>
    body { font-family: Arial; max-width: 800px; margin: 50px auto; }
    #chat { border: 1px solid #ddd; height: 400px; overflow-y: scroll; padding: 20px; margin: 20px 0; }
    input { width: 70%; padding: 10px; }
    button { padding: 10px 20px; background: #ff9900; color: white; border: none; }
  </style>
</head>
<body>
  <h1>🛒 AI Shopping Assistant</h1>
  <p>Try: "nike shoes" or "adidas"</p>
  
  <input id="input" placeholder="Ask about products..." />
  <button onclick="sendMessage()">Send</button>
  <div id="chat"></div>

  <script>
  async function sendMessage() {
    const input = document.getElementById("input");
    const msg = input.value.trim();
    if (!msg) return;

    const chat = document.getElementById("chat");
    chat.innerHTML += `<p><b>You:</b> ${msg}</p>`;
    input.value = "";

    try {
      const res = await fetch("http://localhost:3000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg })
      });
      const data = await res.json();
      chat.innerHTML += `<p><b>Bot:</b><br>${data.reply.replace(/\\n/g, "<br>")}</p>`;
    } catch (e) {
      chat.innerHTML += `<p><b>Bot:</b> Backend not running. Start Node.js and Python servers.</p>`;
    }
    chat.scrollTop = chat.scrollHeight;
  }

  document.getElementById("input").addEventListener("keypress", (e) => {
    if (e.key === "Enter") sendMessage();
  });
  </script>
</body>
</html>
```

---

# 🧠 Python Backend (python-backend/main.py)

```python
import json
import google.generativeai as genai
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict

# Configure Gemini (replace with your API key)
genai.configure(api_key="YOUR_GEMINI_API_KEY")
model = genai.GenerativeModel("gemini-pro")

app = FastAPI()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str

# Load products
with open("products.json") as f:
    products: List[Dict] = json.load(f)

def search_products(query: str) -> List[Dict]:
    query = query.lower()
    results = []
    for p in products:
        if any(word in query for word in [p["category"].lower(), p["brand"].lower(), p["name"].lower()]):
            results.append(p)
    return results

def sort_by_price(products: List[Dict]) -> List[Dict]:
    return sorted(products, key=lambda x: x["price"])

def recommend_products(found_products: List[Dict]) -> List[Dict]:
    if not found_products:
        return []
    category = found_products[0]["category"]
    recs = [p for p in products if p["category"] == category and p not in found_products]
    return recs[:3]

@app.post("/chat")
def chat(req: ChatRequest):
    msg = req.message.lower()

    # PRODUCT SEARCH FLOW (keyword-based)
    if any(word in msg for word in ["shoe", "nike", "adidas", "puma"]):
        results = search_products(msg)
        if not results:
            return {"reply": "Sorry, no products found matching your query. Try 'nike shoes' or 'adidas'."}

        sorted_products = sort_by_price(results)
        reply = "🛒 Products found (sorted Low → High):\n\n"
        for p in sorted_products:
            reply += f"- {p['name']} ({p['brand']}) - ₹{p['price']:,}""\n"

        recs = recommend_products(results)
        if recs:
            reply += "\n🔥 You might also like:\n"
            for r in recs:
                reply += f"- {r['name']} ({r['brand']}) - ₹{r['price']:,}""\n"

        return {"reply": reply}

    # FALLBACK to Gemini AI
    try:
        response = model.generate_content(f"You are a helpful shopping assistant. Answer concisely about products, prices, or recommendations. Available products: {json.dumps(products, indent=2)} Query: {req.message}")
        return {"reply": response.text}
    except Exception as e:
        return {"reply": "AI service unavailable. Try product search like 'nike shoes'."}
```

---

# 🔐 Best Practices Implemented

* `.env` ready (add your API key)
* CORS enabled
* Error handling
* Type hints
* Clean separation of concerns

---

# 🚀 Quick Start (Windows)

1. `cd project/python-backend`
2. `pip install fastapi uvicorn google-generativeai`
3. Edit `main.py` with API key
4. `uvicorn main:app --reload`
5. New terminal: `cd project/node-backend`
6. `npm init -y &amp;&amp; npm i express axios cors`
7. `node server.js`
8. Open `project/frontend/index.html`

---

# 🙌 Done!

Your Amazon-like AI chatbot is ready 🚀

