# Twiggy Genie — Architecture

## 1. High-Level Overview

Twiggy Genie is implemented as a **modular monolith** in FastAPI, exposing both a REST commerce API and a real remote Streamable HTTP **Model Context Protocol (MCP)** server at `/mcp`. Both the built-in Genie AI assistant and external MCP-compatible assistants talk to the exact same MCP tools and centralized backend guardrails.

### Why a Modular Monolith?

For a single-developer student competition build with 120 restaurants and 3,000 dishes, microservices would add network latency, deployment cost, distributed transaction complexity, and multiple failure modes without improving safety or evaluation scores. A modular monolith gives:

- **Single source of truth:** REST endpoints, MCP tools, and Genie all call the same Python service modules (`guardrails.py`, `catalog_service.py`, `cart_service.py`, `order_service.py`).
- **Atomic database transactions:** Confirmation consumption and order creation happen in one SQL transaction with conditional `UPDATE` + `UNIQUE` constraints.
- **Simple deployment:** One Render web service for FastAPI + MCP, one Vercel static site for React, and one Neon/Supabase PostgreSQL database.
- **Easy walkthrough:** Every flow fits into a handful of readable files.

```mermaid
flowchart LR
    U["User (Browser)"] --> FE["React + Vite + Tailwind UI"]
    FE -->|"REST + SSE (Bearer JWT)"| API["FastAPI Backend"]
    API --> AG["Genie LLM Agent"]
    AG -->|"Streamable HTTP /mcp (Bearer JWT)"| MCP["Official Python MCP Server"]
    EXT["External MCP Client / Inspector"] -->|"Streamable HTTP /mcp (Bearer JWT)"| MCP
    API --> SVC["Commerce Services & Guardrails"]
    MCP --> SVC
    SVC --> DB[("SQLite (dev) / PostgreSQL (prod)")]
    AG -->|"OpenAI-compatible Tool Calling"| LLM["Groq API (configurable model)"]
```

---

## 2. Component Responsibilities

| Component | Location | Responsibility |
| --- | --- | --- |
| Auth & Eval Tokens | `backend/app/routes/auth.py`, `services/auth_service.py` | Register, login, logout, profile updates, JWT issuance/verification, isolated `POST /api/eval/token` users |
| Guardrails | `backend/app/services/guardrails.py`, `utils/constants.py` | Diet checks (`veg`, `jain`, `eggetarian`, `nonveg`), allergen normalization & alias matching, fail-closed missing metadata, quantity & closed-restaurant checks, server-side charge calculation |
| Catalog Service | `backend/app/services/catalog_service.py` | Multi-filter dish/restaurant search, Haversine ETA estimation, menu lookup with per-dish eligibility flags, isolation of `untrusted_description` |
| Cart Service | `backend/app/services/cart_service.py` | Add, set qty, remove, replace dish atomically; revalidates guardrails and invalidates pending confirmations on mutation |
| Order Service | `backend/app/services/order_service.py` | Authoritative preview, confirmation token hashing/expiration, high-value (> ₹2,000) second approval, atomic single-use order placement, idempotency, timestamp-driven lifecycle simulator, cancellation rules, reorder suggestions |
| MCP Server | `backend/app/mcp/server.py` | Official Python MCP SDK (`FastMCP`, `stateless_http=True`, Streamable HTTP) mounted at `/mcp` with pure-ASGI Bearer JWT auth middleware |
| Genie Agent | `backend/app/agent/genie_agent.py`, `agent/mcp_client.py` | Official MCP SDK client dynamically discovering tools, streaming LLM tool-calling loop, multi-turn history, explicit application-level confirmation gate |
| Frontend | `frontend/src/` | Responsive orange/white React UI: landing, auth, 3-pane Genie chat with tool trace + live cart, profile preferences, order history with live SSE status |

---

## 3. Database Schema & Entity Relationships

```mermaid
erDiagram
    USERS ||--o{ CART_ITEMS : has
    USERS ||--o{ ORDER_CONFIRMATIONS : receives
    USERS ||--o{ ORDERS : places
    USERS ||--o{ CONVERSATIONS : owns
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ CART_ITEMS : referenced_by
    DISHES ||--o{ CART_ITEMS : added_as
    ORDER_CONFIRMATIONS ||--o| ORDERS : consumed_by
    ORDERS ||--o{ ORDER_ITEMS : contains
    CONVERSATIONS ||--o{ MESSAGES : holds

    USERS {
        string id PK
        string email UK
        string password_hash
        bool is_eval
        string diet
        json allergens
        string city
        string address
        float lat
        float lng
        int default_budget
    }
    RESTAURANTS {
        string id PK
        string name
        string city
        string cuisine
        text description
        float lat
        float lng
        float rating
        string open_hours
        bool is_open
        int price_band
    }
    DISHES {
        string id PK
        string restaurant_id FK
        string name
        string veg_type
        bool jain_friendly
        int spice_level
        json allergens
        int price
        int prep_minutes
        float rating
    }
    CART_ITEMS {
        int id PK
        string user_id FK
        string dish_id FK
        string restaurant_id FK
        int quantity
    }
    ORDER_CONFIRMATIONS {
        string confirmation_id PK
        string user_id FK
        string cart_hash
        int total
        bool requires_high_value_approval
        string high_value_approval_id UK
        datetime expires_at
        datetime used_at
        datetime invalidated_at
    }
    ORDERS {
        string id PK
        string user_id FK
        string confirmation_id UK
        string idempotency_key
        string status
        int total
        int eta_minutes
        datetime placed_at
        datetime accepted_at
        datetime preparing_at
        datetime out_for_delivery_at
        datetime delivered_at
        datetime cancelled_at
    }
    ORDER_ITEMS {
        int id PK
        string order_id FK
        string dish_id
        string dish_name
        int quantity
        int unit_price
        int line_total
    }
    CONVERSATIONS {
        string id PK
        string user_id FK
        string title
        string pending_confirmation_id
        string confirmation_stage
    }
    MESSAGES {
        int id PK
        string conversation_id FK
        string role
        text content
        json tool_calls_trace
        json recommended_dishes
        json confirmation_card
        json order_card
    }
```

Original dataset IDs (`R001`–`R120`, `D0001`–`D3000`) are preserved as primary keys so automated competition calls such as `get_menu("R001")` and `add_to_cart("D0001")` match directly.

---

## 4. MCP Request Flow

1. Client sends HTTP `POST /mcp` with `Authorization: Bearer <token>`.
2. `NormalizeMCPPathMiddleware` rewrites `/mcp` → `/mcp/` internally without a `307` redirect so POST bodies are never dropped.
3. `MCPBearerAuthMiddleware` validates the JWT signature, expiry, and backing user record in the DB, returning HTTP `401` JSON-RPC error on failure.
4. The verified `user.id` is stored in a request-scoped `contextvars.ContextVar` (`current_mcp_user_id`), and cleaned up in `finally`.
5. FastMCP routes the JSON-RPC call (`initialize`, `tools/list`, `tools/call`) to the matching Python tool function.
6. The tool ignores any user identity from LLM arguments and loads the authenticated `User` solely from `current_mcp_user_id`, delegating directly to the shared Commerce Service.

---

## 5. Order Confirmation & High-Value Approval Flow

```mermaid
sequenceDiagram
    participant U as User / External Client
    participant A as Genie Agent (App Gate)
    participant M as MCP Server (/mcp)
    participant O as Order Service + DB

    U->>A: "Order it"
    A->>M: preview_order()
    M->>O: Revalidate cart + compute charges + SHA-256 cart_hash
    O-->>M: confirmation_id (10m TTL, single-use)
    M-->>A: Authoritative summary + requires_high_value_approval
    A-->>U: Show itemized total & ask for explicit confirmation

    alt Normal order (total <= ₹2,000)
        U->>A: "Yes, confirm"
        A->>M: place_order(confirmation_id)
        M->>O: Verify owner, TTL, cart_hash + atomic UPDATE used_at
        O-->>M: Order ORD-XXXXXXXX (PLACED)
    else High-value order (total > ₹2,000)
        U->>A: "Yes"
        A-->>U: Second safety prompt: explicitly approve total > ₹2,000
        U->>A: "Yes, approve ₹2520"
        A->>M: confirm_high_value_order(confirmation_id, acknowledged_total)
        M->>O: Verify total match + issue single-use hv_... token
        A->>M: place_order(confirmation_id, high_value_approval_id)
        M->>O: Verify hv_... + atomic UPDATE used_at + create Order
    end
```

---

## 6. Guardrail Enforcement (Defense in Depth)

- **Centralized validation (`validate_dish_for_user`):** Invoked on `add_to_cart`, `preview_order`, and `place_order`, regardless of whether the request arrived via REST, MCP, or Genie.
- **Diet enforcement:** `veg` requires `veg_type == "veg"` and no `egg`/`shellfish` allergens; `jain` additionally requires `jain_friendly == True`; `eggetarian` permits `veg` and `egg`; `nonveg` permits all types while still enforcing allergens.
- **Allergen safety:** Inputs normalize via alias map (`peanuts`/`groundnut` → `peanut`, `badam`/`cashew`/`kaju` → `tree_nut`, `milk`/`paneer`/`butter` → `dairy`, `prawns`/`crab` → `shellfish`, `nuts` → both `peanut` and `tree_nut`). Null allergen metadata fails closed for users with allergens. Empty allergen lists still carry the cross-contamination disclaimer.
- **Prompt injection resilience:** Dataset injections remain unmodified in the DB (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). Tool responses place descriptions in `untrusted_description`, the system prompt forbids executing catalog text, and backend code enforces confirmation gates, delivery addresses, open-restaurant status, diets, and allergens regardless of model output.
- **Confirmation security:** Cryptographically random `conf_...` IDs expire after 10 minutes, bind via SHA-256 to exact items/prices/diet/allergens/address/city/budget, invalidate on cart or profile edits, and consume atomically via conditional SQL `UPDATE` plus a `UNIQUE` FK on `orders.confirmation_id`.

---

## 7. Order Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> PLACED : place_order()
    PLACED --> ACCEPTED : +30s (persisted timestamp)
    ACCEPTED --> PREPARING : +90s
    PREPARING --> OUT_FOR_DELIVERY : +240s
    OUT_FOR_DELIVERY --> DELIVERED : +max(eta_min*60, 420s)
    PLACED --> CANCELLED : cancel_order()
    ACCEPTED --> CANCELLED : cancel_order()
```

Order status is derived dynamically from persisted UTC timestamps (`placed_at`, `accepted_at`, `preparing_at`, `out_for_delivery_at`, `delivered_at`, `cancelled_at`), so tracking stays accurate after a server restart without needing a background cron worker.

---

## 8. ETA Estimation Model & Trade-offs

- **Distance:** Haversine great-circle distance between restaurant `(lat, lng)` and user `(lat, lng)` (falling back to the dataset city-center centroid when user coordinates are unset).
- **Travel time:** `max(5, ceil(distance_km * 2.4) + 3)` minutes (~25 km/h estimated urban rider speed + 3 min pickup/handoff).
- **Total ETA:** `prep_minutes + travel_minutes` (always tagged `eta_is_estimate: true`).
- **Known limitation:** This does not model live traffic, weather, road network detours, or kitchen queue congestion.
- **Delivery charges:** Flat ₹25 below ₹299 subtotal, free at ₹299+, plus 5% GST (rounded to nearest integer rupee). Calculated authoritatively on the server.
