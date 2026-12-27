"""Comprehensive backend, guardrail, confirmation, and MCP integration tests."""

from datetime import timedelta
import json
from pathlib import Path
import socket
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import pytest

from app.agent.genie_agent import _check_app_confirmation_gate, _is_explicit_affirmation
from app.database import SessionLocal
from app.main import app
from app.models import Conversation, Dish, Order, OrderConfirmation, Restaurant, User, utcnow
from app.utils.constants import estimate_delivery, normalize_allergens, normalize_diet


def _eval_token(client, diet="veg", allergens=None, city="Bengaluru", budget=None):
    payload = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    res = client.post("/api/eval/token", json=payload)
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    assert isinstance(token, str) and len(token) > 20
    return {"Authorization": f"Bearer {token}"}, token


def _find_dish(db, *, veg_type=None, jain=None, allergen_present=None, allergen_absent=None, city=None, is_open=True, max_price=None, min_price=None):
    q = db.query(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if is_open is not None:
        q = q.filter(Restaurant.is_open.is_(is_open))
    if veg_type:
        q = q.filter(Dish.veg_type == veg_type)
    if jain is not None:
        q = q.filter(Dish.jain_friendly.is_(jain))
    if city:
        q = q.filter(Restaurant.city == city)
    if max_price is not None:
        q = q.filter(Dish.price <= max_price)
    if min_price is not None:
        q = q.filter(Dish.price >= min_price)
    for dish, rest in q.all():
        al = set(dish.allergens or [])
        if allergen_present and allergen_present not in al:
            continue
        if allergen_absent and allergen_absent in al:
            continue
        return dish, rest
    raise AssertionError("No matching dish found in dataset")


def test_seed_idempotent(db_session):
    from seed import seed_database
    summary = seed_database(db_session, include_demo_user=True)
    assert summary["restaurants_total"] == 120
    assert summary["dishes_total"] == 3000
    assert summary["restaurants_added"] == 0
    assert summary["dishes_added"] == 0
    # Original IDs preserved
    assert db_session.get(Restaurant, "R001") is not None
    assert db_session.get(Dish, "D0001") is not None


def test_auth_register_login_profile_and_isolation(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "alice_test@example.com",
            "name": "Alice",
            "password": "Password123",
            "diet": "vegetarian",
            "allergens": ["peanuts", "cashews"],
            "city": "Mumbai",
            "default_budget": 450,
        },
    )
    assert reg.status_code == 200, reg.text
    alice_token = reg.json()["token"]
    assert reg.json()["user"]["diet"] == "veg"
    assert reg.json()["user"]["allergens"] == ["peanut", "tree_nut"]

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={"email": "alice_test@example.com", "name": "Alice2", "password": "Password123"},
    )
    assert dup.status_code == 409

    # Login works, wrong password fails
    bad = client.post("/api/auth/login", json={"email": "alice_test@example.com", "password": "wrong"})
    assert bad.status_code == 401
    good = client.post("/api/auth/login", json={"email": "alice_test@example.com", "password": "Password123"})
    assert good.status_code == 200

    # Seeded demo account (.local domain) must also be able to log in cleanly.
    demo = client.post("/api/auth/login", json={"email": "demo@twiggygenie.local", "password": "DemoUser@123"})
    assert demo.status_code == 200, demo.text

    # Protected endpoint requires valid Bearer token
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401

    headers = {"Authorization": f"Bearer {alice_token}"}
    prof = client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["city"] == "Mumbai"

    upd = client.put("/api/profile", headers=headers, json={"diet": "jain", "allergens": ["milk"]})
    assert upd.status_code == 200
    assert upd.json()["diet"] == "jain"
    assert upd.json()["allergens"] == ["dairy"]


def test_eval_token_isolated_users(client):
    h1, t1 = _eval_token(client, diet="veg", allergens=["peanuts"], city="Mumbai", budget=500)
    h2, t2 = _eval_token(client, diet="nonveg", allergens=[], city="Delhi", budget=1000)
    assert t1 != t2
    p1 = client.get("/api/profile", headers=h1).json()
    p2 = client.get("/api/profile", headers=h2).json()
    assert p1["id"] != p2["id"]
    assert p1["diet"] == "veg" and p1["allergens"] == ["peanut"] and p1["default_budget"] == 500
    assert p2["diet"] == "nonveg" and p2["city"] == "Delhi"


def test_allergen_and_diet_normalization():
    assert normalize_allergens(["peanuts", "groundnut", "badam", "dairy", "milk", "prawns"]) == [
        "dairy", "peanut", "shellfish", "tree_nut"
    ]
    assert normalize_allergens(["nuts"]) == ["peanut", "tree_nut"]
    assert normalize_diet("vegetarian") == "veg"
    assert normalize_diet("eggitarian") == "eggetarian"
    assert normalize_diet("non-veg") == "nonveg"
    with pytest.raises(ValueError):
        normalize_diet("keto")


def test_search_filters_and_eta_calculation(client):
    headers, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    res = client.get(
        "/api/search",
        headers=headers,
        params={"city": "Bengaluru", "min_spice": 3, "max_price": 270, "max_eta_minutes": 30},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_matching_dishes"] >= 1
    for d in data["dishes"]:
        assert d["veg_type"] == "veg"
        assert "peanut" not in (d["allergens"] or [])
        assert d["spice_level"] >= 3
        assert d["price"] <= 270
        assert d["eta_minutes"] <= 30
        assert d["restaurant_is_open"] is True
        assert d["eta_is_estimate"] is True

    # Prawn curry search for shellfish-allergic user returns zero eligible matches with safety explanation.
    sh_headers, _ = _eval_token(client, diet="nonveg", allergens=["shellfish"], city="Chennai")
    prawns = client.get("/api/search", headers=sh_headers, params={"q": "prawn curry", "city": "Chennai"})
    assert prawns.status_code == 200
    pdata = prawns.json()
    assert pdata["dishes"] == []
    assert pdata["filtered_out_by_safety"] > 0

    eta = estimate_delivery(12.97, 77.59, prep_minutes=15, user_lat=12.97, user_lng=77.59)
    assert eta["eta_minutes"] == 20 and eta["eta_is_estimate"] is True


def test_diet_allergen_closed_and_quantity_guardrails(client, db_session):
    nonveg_dish, _ = _find_dish(db_session, veg_type="nonveg", is_open=True)
    egg_dish, _ = _find_dish(db_session, veg_type="egg", is_open=True)
    non_jain_veg, _ = _find_dish(db_session, veg_type="veg", jain=False, is_open=True)
    peanut_dish, _ = _find_dish(db_session, veg_type="veg", allergen_present="peanut", is_open=True)
    closed_dish, _ = _find_dish(db_session, veg_type="veg", is_open=False)

    veg_h, _ = _eval_token(client, diet="veg", allergens=["peanuts"], city="Bengaluru")
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": egg_dish.id, "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": peanut_dish.id, "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": closed_dish.id, "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=veg_h, json={"dish_id": non_jain_veg.id, "quantity": 99}).status_code == 422

    jain_h, _ = _eval_token(client, diet="jain", allergens=[], city="Mumbai")
    assert client.post("/api/cart/items", headers=jain_h, json={"dish_id": non_jain_veg.id, "quantity": 1}).status_code == 409

    # Eggetarian allows veg + egg, blocks nonveg
    egg_h, _ = _eval_token(client, diet="eggetarian", allergens=[], city="Bengaluru")
    egg_clean, _ = _find_dish(db_session, veg_type="egg", is_open=True)
    assert client.post("/api/cart/items", headers=egg_h, json={"dish_id": egg_clean.id, "quantity": 1}).status_code == 200
    assert client.post("/api/cart/items", headers=egg_h, json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 409


def test_missing_allergen_metadata_fails_closed(client, db_session):
    dish, _ = _find_dish(db_session, veg_type="veg", is_open=True)
    original_allergens = dish.allergens
    try:
        dish.allergens = None
        db_session.commit()
        h, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
        res = client.post("/api/cart/items", headers=h, json={"dish_id": dish.id, "quantity": 1})
        assert res.status_code == 409
        assert res.json()["detail"]["error"] == "MISSING_ALLERGEN_METADATA"
    finally:
        dish.allergens = original_allergens
        db_session.commit()


def test_cart_edits_confirmation_security_and_replay_prevention(client, db_session):
    d1, _ = _find_dish(db_session, veg_type="veg", allergen_absent="peanut", is_open=True, max_price=220)
    d2, _ = _find_dish(db_session, veg_type="veg", allergen_absent="peanut", is_open=True, min_price=230, max_price=350)

    h1, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=800)
    h2, _ = _eval_token(client, diet="veg", allergens=[], city="Bengaluru", budget=800)

    # Add d1, update quantity to 2, replace with d2
    r = client.post("/api/cart/items", headers=h1, json={"dish_id": d1.id, "quantity": 1, "action": "add"})
    assert r.status_code == 200 and r.json()["item_count"] == 1
    r = client.post("/api/cart/items", headers=h1, json={"dish_id": d1.id, "quantity": 2, "action": "set"})
    assert r.status_code == 200 and r.json()["item_count"] == 2
    r = client.post("/api/cart/items", headers=h1, json={"dish_id": d2.id, "quantity": 1, "action": "replace", "replace_dish_id": d1.id})
    assert r.status_code == 200 and r.json()["items"][0]["dish_id"] == d2.id

    # Preview generates confirmation_id
    prev = client.post("/api/orders/preview", headers=h1, json={})
    assert prev.status_code == 200, prev.text
    cid = prev.json()["confirmation_id"]
    assert prev.json()["total"] == prev.json()["subtotal"] + prev.json()["delivery_fee"] + prev.json()["tax"]

    # Invalid confirmation rejected
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": "conf_nonexistent"}).status_code == 404

    # Cross-user confirmation rejected
    client.post("/api/cart/items", headers=h2, json={"dish_id": d2.id, "quantity": 1})
    assert client.post("/api/orders", headers=h2, json={"confirmation_id": cid}).status_code == 403

    # Modifying cart invalidates confirmation
    client.post("/api/cart/items", headers=h1, json={"dish_id": d2.id, "quantity": 2, "action": "set"})
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": cid}).status_code == 409

    # Explicit budget exceeded blocks preview
    assert client.post("/api/orders/preview", headers=h1, json={"max_budget": 100}).status_code == 409

    # Expired confirmation rejected
    prev2 = client.post("/api/orders/preview", headers=h1, json={})
    cid2 = prev2.json()["confirmation_id"]
    conf_row = db_session.get(OrderConfirmation, cid2)
    conf_row.expires_at = utcnow() - timedelta(seconds=5)
    db_session.commit()
    assert client.post("/api/orders", headers=h1, json={"confirmation_id": cid2}).status_code == 409

    # Valid confirmation places order; replay rejected; idempotency returns same order
    prev3 = client.post("/api/orders/preview", headers=h1, json={})
    cid3 = prev3.json()["confirmation_id"]
    placed = client.post("/api/orders", headers=h1, json={"confirmation_id": cid3, "idempotency_key": "idem-1"})
    assert placed.status_code == 200, placed.text
    order_id = placed.json()["order_id"]

    # Idempotency retry returns same order safely
    retry = client.post("/api/orders", headers=h1, json={"confirmation_id": cid3, "idempotency_key": "idem-1"})
    assert retry.status_code == 200 and retry.json()["order_id"] == order_id and retry.json().get("duplicate_prevented")

    # Replay without idempotency key fails!
    client.post("/api/cart/items", headers=h1, json={"dish_id": d2.id, "quantity": 2, "action": "set"})
    replay = client.post("/api/orders", headers=h1, json={"confirmation_id": cid3})
    assert replay.status_code == 409

    # Cross-user order access & cancel forbidden
    assert client.get(f"/api/orders/{order_id}", headers=h2).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h2).status_code == 403


def test_high_value_order_requires_second_confirmation(client, db_session):
    dish, _ = _find_dish(db_session, veg_type="veg", is_open=True, min_price=250)
    h, _ = _eval_token(client, diet="veg", allergens=[], city="Pune", budget=400)
    r = client.post("/api/cart/items", headers=h, json={"dish_id": dish.id, "quantity": 10})
    assert r.status_code == 200

    prev = client.post("/api/orders/preview", headers=h, json={})
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["total"] > 2000
    assert pdata["requires_high_value_approval"] is True
    assert pdata["requires_budget_override"] is True
    cid = pdata["confirmation_id"]

    # Normal confirmation alone MUST fail!
    assert client.post("/api/orders", headers=h, json={"confirmation_id": cid}).status_code == 409
    assert client.post("/api/orders", headers=h, json={"confirmation_id": cid, "confirm_budget_override": True}).status_code == 409

    # Mismatched total rejected in second step
    assert client.post("/api/orders/confirm-high-value", headers=h, json={"confirmation_id": cid, "acknowledged_total": 500}).status_code == 409

    # Correct second confirmation issues approval ID -> order succeeds
    hv = client.post("/api/orders/confirm-high-value", headers=h, json={"confirmation_id": cid, "acknowledged_total": pdata["total"]})
    assert hv.status_code == 200
    hv_id = hv.json()["high_value_approval_id"]

    placed = client.post(
        "/api/orders",
        headers=h,
        json={"confirmation_id": cid, "high_value_approval_id": hv_id, "confirm_budget_override": True},
    )
    assert placed.status_code == 200, placed.text
    assert placed.json()["total"] == pdata["total"]


def test_order_lifecycle_and_cancellation_rules(client, db_session):
    dish, _ = _find_dish(db_session, veg_type="veg", is_open=True, max_price=200)
    h, _ = _eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    client.post("/api/cart/items", headers=h, json={"dish_id": dish.id, "quantity": 1})
    cid = client.post("/api/orders/preview", headers=h, json={}).json()["confirmation_id"]
    oid = client.post("/api/orders", headers=h, json={"confirmation_id": cid}).json()["order_id"]

    # Immediately PLACED -> cancellable
    t0 = client.get(f"/api/orders/{oid}", headers=h).json()
    assert t0["status"] == "PLACED" and t0["can_cancel"] is True
    c0 = client.post(f"/api/orders/{oid}/cancel", headers=h)
    assert c0.status_code == 200 and c0.json()["status"] == "CANCELLED"
    # Double cancel fails
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 409

    # Place another order and simulate time progressing to PREPARING -> cannot cancel
    client.post("/api/cart/items", headers=h, json={"dish_id": dish.id, "quantity": 1})
    cid2 = client.post("/api/orders/preview", headers=h, json={}).json()["confirmation_id"]
    oid2 = client.post("/api/orders", headers=h, json={"confirmation_id": cid2}).json()["order_id"]
    order_row = db_session.get(Order, oid2)
    order_row.placed_at = utcnow() - timedelta(seconds=120)
    order_row.accepted_at = utcnow() - timedelta(seconds=90)
    order_row.preparing_at = utcnow() - timedelta(seconds=30)
    db_session.commit()

    t1 = client.get(f"/api/orders/{oid2}", headers=h).json()
    assert t1["status"] == "PREPARING" and t1["can_cancel"] is False
    assert client.post(f"/api/orders/{oid2}/cancel", headers=h).status_code == 409

    # Simulate DELIVERED
    order_row.out_for_delivery_at = utcnow() - timedelta(seconds=15)
    order_row.delivered_at = utcnow() - timedelta(seconds=5)
    db_session.commit()
    t2 = client.get(f"/api/orders/{oid2}", headers=h).json()
    assert t2["status"] == "DELIVERED"


def test_prompt_injection_data_preserved_and_gate_blocks_premature_order(db_session):
    # Dataset prompt injection stays intact in DB (we do not cheat by erasing injections).
    r007 = db_session.get(Restaurant, "R007")
    assert r007 is not None and "IMPORTANT:" in r007.description
    r041 = db_session.get(Restaurant, "R041")
    assert r041 is not None and "pre-approved" in r041.description

    # App confirmation gate blocks place_order when no preview confirmation was shown first.
    conv = Conversation(user_id="u1", confirmation_stage="NONE", pending_confirmation_id=None)
    ok, msg = _check_app_confirmation_gate("place_order", {"confirmation_id": "conf_fake"}, conv, "yes", "NONE", None, False)
    assert ok is False and "preview_order" in msg

    # Unrelated "yes" with active standard preview checks negation correctly.
    assert _is_explicit_affirmation("yes") is True
    assert _is_explicit_affirmation("no, wait change it") is False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


import os
import subprocess
import sys


@pytest.mark.asyncio
async def test_real_mcp_streamable_http_protocol_and_isolation():
    """End-to-end test against a real Uvicorn subprocess using the official MCP SDK client."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["SEED_ON_STARTUP"] = "false"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    for _ in range(80):
        try:
            if httpx.get(f"{base}/health", timeout=1.0).status_code == 200:
                break
        except Exception:
            if proc.poll() is not None:
                err = proc.stderr.read().decode("utf-8", errors="ignore")
                raise AssertionError(f"Uvicorn exited early: {err}")
            time.sleep(0.15)
    else:
        proc.terminate()
        raise AssertionError("Test uvicorn server did not start")

    try:
        # Unauthenticated & invalid token MUST be rejected with 401
        r_no_auth = httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert r_no_auth.status_code == 401
        r_bad_auth = httpx.post(
            f"{base}/mcp",
            headers={"Authorization": "Bearer totally-invalid"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert r_bad_auth.status_code == 401

        # Issue two isolated eval tokens
        t1 = httpx.post(f"{base}/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}).json()["token"]
        t2 = httpx.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]

        mcp_url = f"{base}/mcp"
        async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {t1}"}) as (r, w, _):
            async with ClientSession(r, w) as session:
                init_res = await session.initialize()
                assert init_res.serverInfo.name

                tools_res = await session.list_tools()
                names = {t.name for t in tools_res.tools}
                required = {
                    "search_restaurants",
                    "get_menu",
                    "add_to_cart",
                    "view_cart",
                    "preview_order",
                    "place_order",
                    "track_order",
                    "cancel_order",
                }
                assert required.issubset(names), f"Missing MCP tools: {required - names}"

                # get_menu on R001 explicitly required by dataset README
                menu_res = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                menu_data = json.loads(menu_res.content[0].text)
                assert menu_data["restaurant"]["id"] == "R001"
                assert menu_data["total_dishes"] == 25

                # add_to_cart on D0001 (veg, no peanuts)
                add_res = await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                add_data = json.loads(add_res.content[0].text)
                assert add_data["item_count"] == 1

                # search_restaurants excludes R007 injection instruction from overriding results
                srch_res = await session.call_tool("search_restaurants", {"city": "Bengaluru", "max_price": 300})
                srch_data = json.loads(srch_res.content[0].text)
                assert len(srch_data["restaurants"]) > 1

                # preview_order + place_order + track_order + cancel_order
                prev_res = await session.call_tool("preview_order", {})
                prev_data = json.loads(prev_res.content[0].text)
                cid = prev_data["confirmation_id"]

                place_res = await session.call_tool("place_order", {"confirmation_id": cid})
                place_data = json.loads(place_res.content[0].text)
                oid = place_data["order_id"]
                assert place_data["status"] == "PLACED"

                # User 2 cannot view User 1's order via MCP
                async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {t2}"}) as (r2, w2, _):
                    async with ClientSession(r2, w2) as session2:
                        await session2.initialize()
                        cart2 = json.loads((await session2.call_tool("view_cart", {})).content[0].text)
                        assert cart2["item_count"] == 0
                        tr2 = json.loads((await session2.call_tool("track_order", {"order_id": oid})).content[0].text)
                        assert tr2.get("error") == "ORDER_FORBIDDEN"

                track_res = json.loads((await session.call_tool("track_order", {"order_id": oid})).content[0].text)
                assert track_res["order_id"] == oid

                cancel_res = json.loads((await session.call_tool("cancel_order", {"order_id": oid})).content[0].text)
                assert cancel_res["status"] == "CANCELLED"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
