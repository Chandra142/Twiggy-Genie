import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import User
from app.routes.deps import get_current_user
from app.schemas.api import (
    CancelOrderRequest,
    CartMutateRequest,
    HighValueConfirmRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from app.services.cart_service import build_cart_payload, clear_cart, mutate_cart
from app.services.catalog_service import get_menu, get_metadata, list_restaurants, search_restaurants
from app.services.guardrails import GuardrailError
from app.services.order_service import (
    cancel_order_for_user,
    confirm_high_value_order,
    get_order_for_user,
    get_reorder_suggestions,
    list_orders_for_user,
    place_order,
    preview_order,
)


router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/meta")
def metadata(db: Session = Depends(get_db)):
    return get_metadata(db)


@router.get("/restaurants")
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    only_open: bool = False,
    db: Session = Depends(get_db),
):
    return {"restaurants": list_restaurants(db, city=city, cuisine=cuisine, only_open=only_open)}


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_menu(db, restaurant_id, user)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.get("/search")
def search(
    q: str | None = Query(default=None, description="Dish, restaurant, or keyword"),
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens"),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    only_open: bool = True,
    limit: int = Query(default=15, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    extra_allergens = [a.strip() for a in exclude_allergens.split(",")] if exclude_allergens else []
    try:
        return search_restaurants(
            db,
            user,
            query=q,
            city=city,
            cuisine=cuisine,
            diet=diet,
            jain_only=jain_only,
            max_price=max_price,
            min_rating=min_rating,
            min_spice=min_spice,
            max_spice=max_spice,
            exclude_allergens=extra_allergens,
            max_eta_minutes=max_eta_minutes,
            only_open=only_open,
            limit=limit,
        )
    except (GuardrailError, ValueError) as exc:
        if isinstance(exc, GuardrailError):
            raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/suggestions/reorder")
def reorder_suggestions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"suggestions": get_reorder_suggestions(db, user)}


@router.get("/cart")
def view_cart_route(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_cart_payload(db, user)


@router.post("/cart/items")
def mutate_cart_route(
    payload: CartMutateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return mutate_cart(
            db,
            user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            action=payload.action,
            replace_dish_id=payload.replace_dish_id,
            max_budget=payload.max_budget,
        )
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.delete("/cart/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return mutate_cart(db, user, dish_id=dish_id, quantity=0, action="remove")
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.delete("/cart")
def clear_cart_route(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return clear_cart(db, user)


@router.post("/orders/preview")
def preview_order_route(
    payload: PreviewOrderRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        max_budget = payload.max_budget if payload else None
        return preview_order(db, user, max_budget=max_budget)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.post("/orders/confirm-high-value")
def confirm_high_value_route(
    payload: HighValueConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return confirm_high_value_order(
            db,
            user,
            confirmation_id=payload.confirmation_id,
            acknowledged_total=payload.acknowledged_total,
        )
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.post("/orders")
def place_order_route(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_order(
            db,
            user,
            confirmation_id=payload.confirmation_id,
            high_value_approval_id=payload.high_value_approval_id,
            confirm_budget_override=payload.confirm_budget_override,
            idempotency_key=payload.idempotency_key,
        )
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.get("/orders")
def list_orders_route(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": list_orders_for_user(db, user)}


@router.get("/orders/{order_id}")
def get_order_route(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_order_for_user(db, user, order_id)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.post("/orders/{order_id}/cancel")
def cancel_order_route(
    order_id: str,
    payload: CancelOrderRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        reason = payload.reason if payload else "Cancelled by user"
        return cancel_order_for_user(db, user, order_id, reason=reason)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


@router.get("/orders/{order_id}/stream")
async def stream_order_status(order_id: str, user: User = Depends(get_current_user)):
    """G3: Push live order status updates via Server-Sent Events."""
    # Verify ownership once up front before streaming.
    with SessionLocal() as db:
        try:
            initial = get_order_for_user(db, user, order_id)
        except GuardrailError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc

    async def event_generator():
        last_status = None
        for _ in range(180):  # up to ~15 minutes at 5s interval
            with SessionLocal() as db:
                try:
                    data = get_order_for_user(db, user, order_id)
                except GuardrailError:
                    break
            if data["status"] != last_status:
                last_status = data["status"]
                yield f"event: order_status\ndata: {json.dumps(data)}\n\n"
            if data["status"] in ("DELIVERED", "CANCELLED"):
                yield f"event: done\ndata: {json.dumps({'order_id': order_id, 'status': data['status']})}\n\n"
                break
            await asyncio.sleep(5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
