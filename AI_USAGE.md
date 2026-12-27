# AI Assistance & Transparency Log

This document transparently records how AI assistance was used while building **Twiggy Genie** for **India AI Open Round 2**.

## Developer & Ownership
- **Student Developer:** Ram Chandra Gupta
- **Program:** B.Tech Computer Science & Engineering, Lovely Professional University (2027 batch)

## AI Tools Used
- **Antigravity (AI Coding Assistant):** Used to inspect the supplied dataset, design the modular monolith layout, scaffold backend/frontend code, write automated Pytest suites, draft the reproducible evaluation harness, and draft documentation.

## Assisted / Generated Components
- Backend scaffolding (`backend/app/config.py`, `database.py`, `models/`, `schemas/`, `routes/`).
- Centralized guardrails & commerce services (`backend/app/services/guardrails.py`, `auth_service.py`, `catalog_service.py`, `cart_service.py`, `order_service.py`).
- Idempotent dataset seeder (`backend/scripts/seed.py`).
- Authenticated Streamable HTTP MCP server (`backend/app/mcp/server.py`) and MCP client (`backend/app/agent/mcp_client.py`).
- Genie multi-turn LLM agent (`backend/app/agent/genie_agent.py`).
- React + Vite + Tailwind frontend (`frontend/src/`).
- Pytest test suite (`backend/tests/test_twiggy_genie.py`) and evaluation script (`evals/run_eval.py`).
- Documentation drafts (`README.md`, `ARCHITECTURE.md`, `WALKTHROUGH.md`, `AI_USAGE.md`).

## Automated Checks Run in Workspace
- Dataset schema, anomaly, closed-restaurant, and prompt-injection inspection against `data/twiggy_genie_v1/`.
- Double-run idempotent seeding of SQLite (`120` restaurants, `3,000` dishes, `demo_user_created`).
- Frontend production build (`npm run build` via Vite).
- Automated Pytest suite covering auth, eval tokens, search, guardrails, confirmation security, high-value approvals, order lifecycle, cancellation, and live Streamable HTTP MCP client interoperability (`12 passed, 0 failed` in 13.03s).
- Live 30-intent evaluation run against Groq `openai/gpt-oss-20b` + real `/mcp` server (`28/30` raw pass, `0/30` constraint violations, saved in `evals/results.json` and `evals/results.csv`).

## Pending / Manual Verification Required by Student
- Review every backend service, MCP handler, and confirmation rule thoroughly before the 20-minute walkthrough.
- Optionally re-run all 40 intents on a higher-rate-limit tier (or after Groq daily quota resets) and inspect the frontend visually in your browser (`http://127.0.0.1:5173`; automated Chrome connection was unavailable due to remote debugging being disabled).
- Deploy PostgreSQL (Neon/Supabase), backend (Render), and frontend (Vercel) with student-owned credentials, and verify the live public deployment in an incognito browser window.
- Verify external MCP interoperability manually using MCP Inspector against the deployed `/mcp` URL.
- Inspect Git history before submission to confirm no `.env`, API keys, JWT secrets, or personal credentials were committed.
