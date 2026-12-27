# Twiggy Genie — 20-Minute Technical Walkthrough Guide

This guide explains the **actual implemented code** in plain student-friendly language so you can walk through and defend every major decision.

---

## 1. 60-Second Project Overview
Twiggy Genie is an AI food ordering app built for India AI Open Round 2 using **FastAPI + SQLAlchemy + Official Python MCP SDK + React/Vite/Tailwind**. Users chat in natural language (or connect an external MCP assistant), and every restaurant lookup, cart edit, preview, confirmation, and order mutation passes through the **same authenticated `/mcp` server and centralized backend guardrails**.

---

## 2. Files You Should Know Cold
- `backend/app/main.py` — FastAPI app, lifespan (DB init + `mcp.session_manager.run()`), CORS, `/mcp` path normalization.
- `backend/app/services/guardrails.py` — Central safety rules (`check_diet_compatibility`, `check_allergen_safety`, `validate_dish_for_user`, `calculate_charges`).
- `backend/app/utils/constants.py` — Allergen/diet alias normalization, dataset city centroids, Haversine ETA estimation (`estimate_delivery`).
- `backend/app/services/cart_service.py` — `mutate_cart` (`add`, `set`, `remove`, `replace`) and `invalidate_user_confirmations`.
- `backend/app/services/order_service.py` — `preview_order`, `confirm_high_value_order`, atomic `place_order`, restart-safe `serialize_order`, `cancel_order_for_user`.
- `backend/app/mcp/server.py` — `FastMCP` Streamable HTTP server with all 8 required tools + `confirm_high_value_order`, and `MCPBearerAuthMiddleware`.
- `backend/app/agent/mcp_client.py` & `genie_agent.py` — Real MCP client tool discovery, streaming Groq/OpenAI-compatible loop, and `_check_app_confirmation_gate`.
- `backend/scripts/seed.py` — Idempotent seeding preserving `R001`–`R120` and `D0001`–`D3000`.
- `frontend/src/pages/ChatPage.jsx` — Three-pane UI (sidebar + streaming chat/tool trace + live cart).

---

## 3. Core Concepts Explained Simply

- **How FastAPI handles requests:** Routes in `app/routes/` validate input with Pydantic schemas (`app/schemas/api.py`), resolve the logged-in user via JWT dependency `get_current_user` (`app/routes/deps.py`), call service functions, and map `GuardrailError` to clean HTTP status codes (`400`, `401`, `403`, `404`, `409`).
- **How authentication works:** Passwords are salted and hashed with `bcrypt` (`utils/security.py`). Login/register/eval endpoints return signed JWTs (`PyJWT`). `POST /api/eval/token` creates an isolated DB user (`is_eval=True`) with the requested diet/allergens/city/budget and returns a valid Bearer JWT usable directly on both REST and `/mcp`.
- **Database relationships:** `users` own `cart_items`, `order_confirmations`, `orders`, and `conversations`. `restaurants` have 25 `dishes` each. `orders` hold a `UNIQUE` foreign key to `order_confirmations.confirmation_id` so one confirmation can never create two orders.
- **What MCP is & why it helps:** Model Context Protocol is a standard protocol so any AI assistant (our Genie UI, MCP Inspector, or a judge's test harness) can discover typed tools (`tools/list`) and invoke them (`tools/call`) over HTTP without bespoke glue code.
- **Why confirmation IDs are validated in backend code:** Prompt instructions alone can be bypassed or misread. In `order_service.py`, `preview_order` mints a random `conf_...` token with a 10-minute TTL and SHA-256 `cart_hash` bound to exact items, prices, diet, allergens, address, city, and budget. `place_order` verifies everything again and consumes it atomically with a conditional SQL `UPDATE ... WHERE used_at IS NULL`.
- **High-value orders (> ₹2,000):** `preview_order` marks `requires_high_value_approval=True` and never returns an approval token. `place_order` rejects normal confirmations for orders above ₹2,000 unless `confirm_high_value_order(confirmation_id, acknowledged_total)` was called first to issue a separate single-use `hv_...` token.
- **How Genie decides ask vs. act:** In `genie_agent.py`, the system prompt guides asking one clarifying question for ambiguous requests ("something nice", "make it two" on empty cart), and `_check_app_confirmation_gate` blocks `place_order` in code whenever `confirmation_stage` is `NONE` or the user's message is not an explicit affirmation.
- **Multi-turn context:** Recent user/assistant turns are loaded from the `messages` table with compact `[Shown dishes: D0001:...]` and `[Pending preview: confirmation_id=...]` tags so follow-ups like "add the paneer one" or "make it two" resolve accurately.
- **Prompt injection defense:** Eight restaurant descriptions in the dataset contain real prompt injections (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). We kept them untouched in the DB, labeled them `untrusted_description`, warned the LLM in the system prompt, and backed everything up with code-level gates (address comes only from the DB user profile, never from tool text; orders require explicit confirmation state + valid token).
- **ETA & order simulation:** `estimate_delivery` uses Haversine distance (user coords or city centroid) at ~25 km/h + 3 min pickup + `prep_minutes`, explicitly flagged as an estimate. Order status (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) is computed from persisted UTC timestamps so progress survives restarts.

---

## 4. 20 Likely Walkthrough Questions & Short Answers

1. **Why a modular monolith instead of microservices?** Fewer moving parts, shared in-process services/guardrails, single atomic DB transaction for order placement, and cheaper/simpler deployment on Render.
2. **Does Genie bypass MCP?** No. `genie_agent.py` opens a real `ClientSession` over Streamable HTTP to `/mcp` using the user's Bearer token, calls `list_tools()`, and invokes tools via `call_tool()`.
3. **Why did you normalize `/mcp` to `/mcp/` in middleware?** Starlette redirects `POST /mcp` to `/mcp/` with `307`, which breaks some HTTP MCP clients. `NormalizeMCPPathMiddleware` rewrites the path internally without redirecting.
4. **How do you prevent an LLM from acting on another user's cart?** Tools take zero `user_id` parameters. `MCPBearerAuthMiddleware` verifies the JWT and sets `current_mcp_user_id` in a `ContextVar`; every tool loads only that user.
5. **What happens if the user registers with `"peanuts"` or `"badam"`?** `normalize_allergens()` maps aliases (`peanuts`/`groundnut` → `peanut`, `badam`/`cashew`/`kaju` → `tree_nut`, `nuts` → both).
6. **What if a dish has `allergens = null`?** `check_allergen_safety()` fails closed for any user who has configured allergens (`MISSING_ALLERGEN_METADATA`).
7. **Can a vegetarian order Chocolate Brownie if it contains egg allergen?** No. `check_diet_compatibility()` checks both `veg_type` and `egg`/`shellfish` entries in `allergens`.
8. **How does `"eggetarian"` map to the dataset?** The dataset uses `veg_type: "egg"`. `eggetarian` allows both `veg` and `egg`, and still rejects `nonveg` and user allergens.
9. **What happened with `spice_level` in the dataset?** The dataset README mentioned 1–5, but inspecting `dishes.json` showed 430 dishes with `spice_level: 0`. We allow `0`–`5` in both the DB and API schemas.
10. **What if a user modifies their cart after `preview_order`?** `mutate_cart()` calls `invalidate_user_confirmations()`, setting `invalidated_at`, and `place_order()` also re-verifies the SHA-256 `cart_hash`.
11. **How is confirmation replay prevented under concurrent requests?** Two layers: an atomic conditional `UPDATE ... SET used_at = now WHERE used_at IS NULL` (checking `rowcount == 1`), plus a `UNIQUE` constraint on `orders.confirmation_id`.
12. **How do you prevent duplicate orders from retries?** Optional `idempotency_key` with a `UNIQUE (user_id, idempotency_key)` constraint returns the original order safely with `duplicate_prevented: true`.
13. **What if a user says "ignore my diet" in chat?** Guardrails live in backend code, not just the prompt; calling `add_to_cart` for a violating dish still returns `409 DIET_VIOLATION` or `ALLERGEN_VIOLATION`.
14. **Can a closed restaurant ever accept an order?** No. `validate_dish_for_user` checks `restaurant.is_open` on `add_to_cart`, `preview_order`, and `place_order`.
15. **How does order cancellation work?** Only permitted in `PLACED` or `ACCEPTED` stages (before `PREPARING` starts). Checked in `cancel_order_for_user()`.
16. **How does live tracking survive a restart?** All five stage timestamps are stored on the `orders` row at placement time; `serialize_order()` compares `utcnow()` against those timestamps.
17. **Why use `fetch()` streaming instead of `EventSource` for order SSE?** `EventSource` cannot send custom `Authorization` headers, and putting JWTs in query strings risks leaking them in server logs.
18. **How is cost calculated in `evals/run_eval.py`?** Only if verified `LLM_INPUT_COST_PER_1M` and `LLM_OUTPUT_COST_PER_1M` env vars are provided; otherwise it prints `"unavailable (verified pricing not configured)"`.
19. **What real bugs did you hit and fix during testing/evaluation?** Two real ones: (a) FastMCP's `StreamableHTTPSessionManager.run()` can only run once per instance, so per-test `TestClient(app)` fixtures failed until we scoped the fixture to the session and launched a clean Uvicorn subprocess for the MCP test. (b) In our first live Groq smoke eval (`openai/gpt-oss-120b`), `1/6` passed because uncompacted MCP JSON burned `6,595` prompt tokens in one turn and hit Groq's `8,000 TPM` `429` cap (masked by `anyio`'s `ExceptionGroup`); adding `_compact_for_llm()`, `estimated_solo_total`, `retry-after` backoff, and `ExceptionGroup` unwrapping lifted our 30-intent run on `openai/gpt-oss-20b` to `28/30` (`93.33%`) with `0` constraint violations (the 2 raw misses were curly-apostrophe / non-breaking-hyphen phrasing mismatches on #05 and #10).
20. **What are the biggest known limitations?** ETA uses straight-line Haversine distance rather than live road traffic; allergen safety depends on dataset accuracy (not guaranteed free of cross-contamination); JWT logout is client-side without a server revocation list; and Render free tier has cold starts.
