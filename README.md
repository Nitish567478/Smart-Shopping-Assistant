# AI Shopping Assistant

This project is a shopping chatbot with three parts:

- A static frontend in `frontend/index.html`
- A Node.js proxy API in `node-backend/server.js`
- A FastAPI service in `python-backend/main.py`

The current app no longer uses a local product catalog. Instead, the Python backend sends the user query to Gemini and uses Google Search grounding to return current shopping-style answers.

## What It Does

- Accepts shopping questions from the browser UI
- Sends requests through the Node backend on port `3000`
- Forwards chat messages to the Python backend on port `8000`
- Uses Gemini `gemini-2.5-flash` with Google Search grounding for live results
- Returns concise plain-text answers that the frontend formats into a chat interface

## Project Structure

```text
project/
|-- frontend/
|   |-- index.html
|   |-- index_new.html
|   `-- index_rework.html
|-- node-backend/
|   |-- package.json
|   |-- package-lock.json
|   |-- server.js
|   `-- server_new.js
|-- python-backend/
|   |-- .env
|   |-- main.py
|   |-- main_direct.py
|   |-- main_live.py
|   `-- main_new.py
`-- README.md
```

## Requirements

- Node.js 18+
- Python 3.10+
- A Gemini API key

## Setup

### 1. Install Node backend dependencies

```bash
cd project/node-backend
npm install
```

### 2. Install Python backend dependencies

```bash
cd project/python-backend
pip install fastapi uvicorn google-genai
```

### 3. Configure environment variables

Create or update `project/python-backend/.env`:

```env
GEMINI_API_KEY=your_api_key_here
```

## Running the App

Start the Python backend first:

```bash
cd project/python-backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Start the Node backend in another terminal:

```bash
cd project/node-backend
npm start
```

Then open `project/frontend/index.html` in your browser.

## Endpoints

### Node backend

- `GET /` returns service status and the Python target URL
- `POST /chat` forwards the message to the Python backend

Example request:

```json
{
  "message": "Find a good smart TV under 30000"
}
```

### Python backend

- `GET /` returns API status, Gemini configuration state, and mode information
- `POST /chat` accepts a JSON body with a `message` string and returns a `reply`

## How the Current Backend Works

`python-backend/main.py`:

- Loads `GEMINI_API_KEY` from `.env`
- Builds a shopping-assistant prompt
- Calls Gemini through the `google-genai` SDK
- Enables Google Search grounding
- Returns a fallback message if the API key is missing or the request fails

`node-backend/server.js`:

- Accepts browser requests
- Adds CORS support
- Proxies `POST /chat` to `http://localhost:8000/chat`
- Returns friendly error messages if the Python backend is down

## Notes

- `index.html` is the active frontend file.
- Files such as `index_new.html`, `index_rework.html`, `main_direct.py`, `main_live.py`, `main_new.py`, and `server_new.js` look like alternate or experimental versions and are not the default app entry points.
- The root `package.json` outside `project/` is not required to run the app inside `project/`.

## Quick Start

```bash
cd project/python-backend
pip install fastapi uvicorn google-genai
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

In a second terminal:

```bash
cd project/node-backend
npm install
npm start
```

Open `project/frontend/index.html` and ask something like:

- `best laptop under 50000`
- `compare samsung and lg smart tv`
- `lowest price for women saree`
