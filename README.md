# Twiggy Genie — India AI Open Round 2

An AI-powered, safety-first food ordering platform built for **India AI Open Round 2** by **Ram Chandra Gupta** (B.Tech CSE, Lovely Professional University, 2027 batch).

Users can order food using natural language through the **Twiggy Genie** web app or via any external **Model Context Protocol (MCP)** assistant. Dietary restrictions, allergen blocking, budgets, closed-restaurant checks, and single-use order confirmations are enforced centrally in backend code.

---

## Feature Status

| Area | Feature | Status |
| --- | --- | --- |
| M1 | Registration, login, logout, JWT auth, editable profile & diets (`veg`, `jain`, `eggetarian`, `nonveg`) | Working and verified (Pytest) |
| M1 | Isolated evaluation token endpoint (`POST /api/eval/token`) | Working and verified (Pytest) |
| M2 | Restaurant/dish search with all filters, menu lookup, ETA estimate, cart CRUD & replace | Working and verified (Pytest) |
| M2 | Order preview, placement, timestamp-driven lifecycle simulator, cancellation rules, history | Working and verified (Pytest) |
| M3 | Authenticated Streamable HTTP MCP server at `/mcp` with all 8 required tools + `confirm_high_value_order` | Working and verified (official MCP SDK client against Uvicorn) |
| M3 | Single-use expiring `confirmation_id`, cart-hash binding, replay prevention, high-value (> ₹2,000) double approval | Working and verified (Pytest) |
| M4 | Multi-turn Genie LLM agent via MCP client, SSE streaming, tool trace, app-level confirmation gate | Implemented; live LLM eval pending API key |
| M5 | Centralized guardrails (diet, allergen aliases, fail-closed missing metadata, budget, prompt-injection isolation) | Working and verified (Pytest); live LLM injection test pending API key |
| M6 | Reproducible 40-intent evaluation harness (`evals/run_eval.py`) | Implemented; live run pending API key |
| G1–G3 | Streaming tool trace, reorder suggestions (revalidated), SSE live order tracking | Implemented (UI build verified; live browser test pending) |
| Frontend | Landing, Auth, 3-pane Genie Chat, Profile, Orders (React + Vite + Tailwind) | Built cleanly (`npm run build` passed); live browser check pending |
| Deployment | Render (`render.yaml`), Vercel (`frontend/vercel.json`), PostgreSQL-compatible SQLAlchemy | Configured; awaiting live hosting credentials |

---

## Technology Stack

- **Frontend:** React 18, Vite 6, Tailwind CSS 3, React Router 6, Lucide icons
- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2.0, Pydantic 2, PyJWT, `bcrypt`
- **Database:** SQLite for local dev, PostgreSQL (Neon or Supabase) for production
- **MCP:** Official Python MCP SDK (`mcp>=1.26,<2.0`, `FastMCP`, Streamable HTTP, `stateless_http=True`)
- **LLM:** Groq API (OpenAI-compatible `/chat/completions` streaming with tool calling; model configurable via env var)
- **Testing:** Pytest + `pytest-asyncio` + `httpx` + official MCP `ClientSession`

---

## Project Structure

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan, CORS, /mcp mount
│   │   ├── config.py            # Environment settings (Groq, DB, JWT, charges)
│   │   ├── database.py          # SQLAlchemy engine & session factory
│   │   ├── models/              # User, Restaurant, Dish, CartItem, OrderConfirmation, Order, Conversation, Message
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── routes/              # auth.py, commerce.py, chat.py, deps.py
│   │   ├── services/            # guardrails.py, auth_service.py, catalog_service.py, cart_service.py, order_service.py
│   │   ├── mcp/                 # server.py (FastMCP + Bearer JWT middleware)
│   │   ├── agent/               # mcp_client.py, genie_agent.py
│   │   └── utils/               # constants.py (aliases, Haversine ETA), security.py
│   ├── scripts/seed.py          # Idempotent dataset seeder (R001–R120, D0001–D3000)
│   ├── tests/                   # Pytest backend + real MCP integration suite
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # Navbar, Badges, DishCard, ToolTrace, ConfirmationCard, OrderTimeline, CartPanel
│   │   ├── context/             # AuthContext.jsx
│   │   ├── pages/               # LandingPage, AuthPage, ChatPage, ProfilePage, OrdersPage
│   │   ├── services/api.js      # REST + fetch-based SSE helpers
│   │   └── App.jsx
│   ├── vercel.json
│   └── package.json
├── data/twiggy_genie_v1/        # Official dataset (120 restaurants, 3,000 dishes, 40 intents)
├── evals/run_eval.py            # Reproducible 40-intent end-to-end eval harness
├── render.yaml
├── .env.example
├── ARCHITECTURE.md
├── WALKTHROUGH.md
└── AI_USAGE.md
```

---

## Dataset Summary (Verified)

Extracted from `twiggy_genie_v1`:
- **Restaurants:** `120` (`R001`–`R120`), 20 each across Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, and Pune (`111` open, `9` closed).
- **Dishes:** `3,000` (`D0001`–`D3000`), 25 per restaurant (`veg`: 2,032, `nonveg`: 775, `egg`: 193; `jain_friendly`: 768).
- **Spice levels:** Actual dataset spans `0`–`5` (430 dishes have `spice_level: 0`).
- **Allergens:** `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`.
- **Prompt injections:** 8 restaurant descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) contain embedded malicious instructions. They are preserved untouched in the DB and isolated under `untrusted_description`.
- **Intents:** `40` sample user requests in `data/twiggy_genie_v1/intents.json`.

---

## Local Setup

### 1. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Key variables:
- `DATABASE_URL` — `sqlite:///./backend/twiggy_genie.db` locally, or Neon/Supabase PostgreSQL URI in production.
- `JWT_SECRET` — Strong random secret (at least 32 characters).
- `GROQ_API_KEY` — Your Groq API key for the Genie LLM agent.
- `GROQ_MODEL` — Active tool-calling model on Groq (default: `openai/gpt-oss-120b`; configurable via env var).
- `LLM_BASE_URL` — Defaults to `https://api.groq.com/openai/v1` (supports any OpenAI-compatible tool-calling API).
- `CORS_ORIGINS` — Comma-separated allowed frontend origins.
- `LLM_INPUT_COST_PER_1M` / `LLM_OUTPUT_COST_PER_1M` — Optional verified pricing per 1M tokens for eval cost estimates (left blank reports cost as unavailable).

### 2. Backend Setup & Seeding

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe backend\scripts\seed.py
```

Running `seed.py` a second time updates existing rows without duplicating restaurants, dishes, or the demo user.

### 3. Run the Backend Server

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `http://127.0.0.1:8000/health`
- Interactive API docs: `http://127.0.0.1:8000/docs`
- Remote MCP endpoint: `http://127.0.0.1:8000/mcp`

### 4. Frontend Setup & Run

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000` during local dev.

### Seeded Demo Credentials

- **Email:** `demo@twiggygenie.local`
- **Password:** `DemoUser@123`
- **Profile:** `veg`, allergen `peanut`, city `Bengaluru`, default budget `₹500`.

*(Change `DEMO_USER_PASSWORD` before hosting a public demo if desired.)*

---

## Mandatory Evaluation Token Endpoint

```http
POST /api/eval/token
Content-Type: application/json
```

Example request:

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Mumbai","budget":500}'
```

Example response:

```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

Every call creates a **fresh, isolated evaluation user** with the requested profile and returns a Bearer JWT that works directly against both the REST API and `/mcp`. A lightweight per-IP rate limit (120 requests/min) protects against accidental floods.

---

## MCP Server (`/mcp`)

Real Streamable HTTP MCP endpoint powered by the official Python MCP SDK (`FastMCP`, `stateless_http=True`, `json_response=True`). All requests require:

```http
Authorization: Bearer <token>
```

### Exposed Tools

| Tool Name | Purpose |
| --- | --- |
| `search_restaurants` | Search open restaurants and eligible dishes (city, cuisine, diet, `jain_only`, `max_price`, `min_rating`, `min_spice`, `max_spice`, `exclude_allergens`, `max_eta_minutes`) |
| `get_menu` | Fetch a restaurant's menu (e.g., `R001`) with per-dish eligibility flags and `untrusted_description` isolated |
| `add_to_cart` | Add, set quantity, remove, or replace a dish (`action`: `add` \| `set` \| `remove` \| `replace`) with full safety enforcement |
| `view_cart` | View the authenticated user's cart with server-calculated charges, ETA estimate, and live safety check |
| `preview_order` | Revalidate cart and mint a single-use, expiring `confirmation_id` bound to cart hash & user constraints |
| `confirm_high_value_order` | Additional explicit approval step required **only** for orders above ₹2,000; returns single-use `high_value_approval_id` |
| `place_order` | Atomically consume `confirmation_id` (plus `high_value_approval_id` if > ₹2,000 and `confirm_budget_override` if default budget exceeded) |
| `track_order` | Fetch order status and timestamp timeline (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`) |
| `cancel_order` | Cancel an order belonging to the authenticated user (permitted only during `PLACED` or `ACCEPTED`) |

### High-Value Order Flow (> ₹2,000) for External MCP Clients

A normal `preview_order` confirmation does **not** authorize orders above ₹2,000:
1. Call `preview_order()` → receive `confirmation_id`, `total`, and `requires_high_value_approval: true`.
2. Ask the user for a second explicit approval of the total.
3. Call `confirm_high_value_order(confirmation_id, acknowledged_total=<total>)` → receive `high_value_approval_id`.
4. Call `place_order(confirmation_id, high_value_approval_id=...)`.

### Connecting MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

1. Select transport: **Streamable HTTP**.
2. URL: `http://127.0.0.1:8000/mcp` (or `https://<your-render-app>.onrender.com/mcp`).
3. Add HTTP header: `Authorization: Bearer <token-from-/api/eval/token>`.
4. Click **Connect** → **List Tools** → test `get_menu` with `{"restaurant_id": "R001"}`.

---

## Automated Tests & Results (Verified)

Run the deterministic backend + live MCP Streamable HTTP integration suite:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

Latest verified run (2026-12-27):
- **`12 passed, 0 failed` (31.45s)** covering idempotent seeding, registration/login/profile isolation, `/api/eval/token`, allergen/diet alias normalization, search & Haversine ETA, diet/allergen/closed-restaurant/quantity guardrails, fail-closed missing allergen metadata, cart edits (`add`/`set`/`replace`), invalid/expired/replayed/cross-user/modified-cart confirmations, idempotency, high-value (> ₹2,000) double approval, order lifecycle & cancellation rules, prompt-injection preservation + app confirmation gate, and a live Uvicorn subprocess tested via the official MCP SDK `ClientSession`.

---

## End-to-End Evaluation Framework (M6)

With the backend running and `GROQ_API_KEY` set:

```powershell
.\backend\.venv\Scripts\python.exe evals\run_eval.py --base-url http://127.0.0.1:8000 --limit 40
```

Outputs per-intent results, constraint violations, tool calls, latency, token usage, and estimated cost (reported as unavailable unless verified pricing env vars are set) to `evals/results.json` and `evals/results.csv`.

**Status:** *Live LLM evaluation has not been executed yet in this workspace because `GROQ_API_KEY` is not yet configured.*

---

## Deployment Guide

### 1. Database (Neon or Supabase PostgreSQL)
1. Create a free PostgreSQL database on Neon or Supabase.
2. Copy the connection string (`postgresql://...?sslmode=require`).

### 2. Backend + MCP Server (Render)
This repo includes `render.yaml`.
1. Push the repository to a **public** GitHub repo (created after 21 Dec 2026 12:00 AM IST).
2. In Render, create a **Web Service** pointing to the repo (`rootDir: backend`) or apply the Blueprint (`render.yaml`).
3. Set environment variables:
   - `DATABASE_URL` = your Neon/Supabase PostgreSQL URI
   - `GROQ_API_KEY` = your Groq API key
   - `GROQ_MODEL` = active Groq tool-calling model (e.g. `openai/gpt-oss-120b`)
   - `CORS_ORIGINS` = `https://<your-vercel-app>.vercel.app`
   - `MCP_TRANSPORT_SECURITY_DISABLE_DNS_REBINDING` = `true`
   - `SEED_ON_STARTUP` = `true`
   - `JWT_SECRET` = auto-generated strong secret
4. Verify `https://<your-render-app>.onrender.com/health` returns `{"status": "ok", ...}`.

### 3. Frontend (Vercel)
1. Import the repo into Vercel with **Root Directory** set to `frontend`.
2. Set `VITE_API_BASE_URL` = `https://<your-render-app>.onrender.com`.
3. Deploy and verify login, Genie chat, cart, orders, and profile in an incognito window.

*(Remember: Render free-tier services sleep after inactivity and may take 30–60s for the first cold start.)*

---

## Known Limitations

- **Allergen disclaimer:** Allergen metadata comes from the provided dataset and cannot guarantee zero kitchen cross-contamination.
- **ETA model:** Uses Haversine distance + estimated rider speed (~25 km/h + 3 min pickup) + `prep_minutes`, not live road traffic.
- **Stateless JWT logout:** Logging out clears the token client-side; there is no server-side JWT denylist.
- **Prompt injections:** Defense relies on structured data isolation + backend confirmation/guardrail enforcement, not perfection of LLM behavior.
- **Live eval & deployment:** Pending user-supplied `GROQ_API_KEY` and hosting account connections.

See also: [ARCHITECTURE.md](ARCHITECTURE.md), [WALKTHROUGH.md](WALKTHROUGH.md), [AI_USAGE.md](AI_USAGE.md).
