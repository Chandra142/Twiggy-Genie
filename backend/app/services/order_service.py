from datetime import timedelta
import secrets

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CartItem, Dish, Order, OrderConfirmation, OrderItem, Restaurant, User, utcnow
from app.services.cart_service import build_cart_payload, invalidate_user_confirmations
from app.services.guardrails import GuardrailError, validate_dish_for_user
from app.utils.constants import ALLERGEN_DISCLAIMER
from app.utils.security import (
    compute_cart_hash,
    generate_confirmation_id,
    generate_high_value_approval_id,
)


ORDER_STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
CANCELLABLE_STAGES = ("PLACED", "ACCEPTED")


def _build_stage_timestamps(placed_at, eta_minutes: int) -> dict:
    """Persist stage timestamps so order progress survives server restarts."""
    scale = max(0.001, float(settings.order_stage_time_scale))
    delivered_seconds = max(eta_minutes * 60, 420)
    return {
        "placed_at": placed_at,
        "accepted_at": placed_at + timedelta(seconds=30 * scale),
        "preparing_at": placed_at + timedelta(seconds=90 * scale),
        "out_for_delivery_at": placed_at + timedelta(seconds=240 * scale),
        "delivered_at": placed_at + timedelta(seconds=delivered_seconds * scale),
    }


def compute_order_status(order: Order, now=None) -> tuple[str, bool]:
    if order.cancelled_at is not None:
        return "CANCELLED", False
    ref = now or utcnow()
    if ref >= order.delivered_at:
        return "DELIVERED", False
    if ref >= order.out_for_delivery_at:
        return "OUT_FOR_DELIVERY", False
    if ref >= order.preparing_at:
        return "PREPARING", False
    if ref >= order.accepted_at:
        return "ACCEPTED", True
    return "PLACED", True


def serialize_order(order: Order, now=None) -> dict:
    ref = now or utcnow()
    if order.cancelled_at is not None:
        current_status = "CANCELLED"
        can_cancel = False
    elif ref >= order.delivered_at:
        current_status = "DELIVERED"
        can_cancel = False
    elif ref >= order.out_for_delivery_at:
        current_status = "OUT_FOR_DELIVERY"
        can_cancel = False
    elif ref >= order.preparing_at:
        current_status = "PREPARING"
        can_cancel = False
    elif ref >= order.accepted_at:
        current_status = "ACCEPTED"
        can_cancel = True
    else:
        current_status = "PLACED"
        can_cancel = True

    stage_times = {
        "PLACED": order.placed_at,
        "ACCEPTED": order.accepted_at,
        "PREPARING": order.preparing_at,
        "OUT_FOR_DELIVERY": order.out_for_delivery_at,
        "DELIVERED": order.delivered_at,
    }
    timeline = []
    for stage in ORDER_STAGES:
        ts = stage_times[stage]
        completed = (current_status != "CANCELLED") and (ref >= ts)
        timeline.append(
            {
                "stage": stage,
                "timestamp": ts.isoformat() + "Z",
                "completed": completed,
                "is_current": stage == current_status,
            }
        )
    if current_status == "CANCELLED" and order.cancelled_at is not None:
        timeline.append(
            {
                "stage": "CANCELLED",
                "timestamp": order.cancelled_at.isoformat() + "Z",
                "completed": True,
                "is_current": True,
            }
        )

    return {
        "order_id": order.id,
        "status": current_status,
        "can_cancel": can_cancel,
        "cancellation_policy": "Orders can be cancelled during PLACED or ACCEPTED stages (before preparation begins).",
        "cancelled_at": order.cancelled_at.isoformat() + "Z" if order.cancelled_at else None,
        "cancellation_reason": order.cancellation_reason,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "tax": order.tax,
        "total": order.total,
        "delivery_address": order.delivery_address,
        "delivery_city": order.delivery_city,
        "eta_minutes": order.eta_minutes,
        "eta_is_estimate": True,
        "restaurants": order.restaurant_summary or [],
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "restaurant_id": item.restaurant_id,
                "restaurant_name": item.restaurant_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
                "veg_type": item.veg_type,
                "jain_friendly": item.jain_friendly,
                "allergens": item.allergens_snapshot,
            }
            for item in order.items
        ],
        "placed_at": order.placed_at.isoformat() + "Z",
        "timeline": timeline,
        "allergen_disclaimer": ALLERGEN_DISCLAIMER,
    }


def _revalidate_cart_rows(db: Session, user: User) -> list[tuple[CartItem, Dish, Restaurant]]:
    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, CartItem.restaurant_id == Restaurant.id)
        .filter(CartItem.user_id == user.id)
        .order_by(CartItem.id)
        .all()
    )
    if not rows:
        raise GuardrailError("EMPTY_CART", "Your cart is empty. Add eligible dishes before previewing or placing an order.", status_code=400)
    for cart_item, dish, restaurant in rows:
        validate_dish_for_user(dish, restaurant, user, quantity=cart_item.quantity, check_open=True)
    return rows


def preview_order(db: Session, user: User, max_budget: int | None = None) -> dict:
    """
    Revalidate cart contents, calculate authoritative totals server-side,
    and mint a single-use, expiring confirmation_id bound to this user and cart hash.
    """
    if max_budget is not None and max_budget < 0:
        raise GuardrailError("INVALID_BUDGET", "Budget limit must be non-negative.", status_code=400)

    _revalidate_cart_rows(db, user)
    cart = build_cart_payload(db, user)

    if max_budget is not None and cart["total"] > max_budget:
        raise GuardrailError(
            "BUDGET_EXCEEDED",
            f"Order total ₹{cart['total']} (subtotal ₹{cart['subtotal']} + delivery ₹{cart['delivery_fee']} + GST ₹{cart['tax']}) exceeds your specified budget limit of ₹{max_budget}.",
            status_code=409,
            details={
                "total": cart["total"],
                "subtotal": cart["subtotal"],
                "delivery_fee": cart["delivery_fee"],
                "tax": cart["tax"],
                "max_budget": max_budget,
            },
        )

    default_budget = user.default_budget
    budget_exceeded = default_budget is not None and cart["total"] > default_budget
    requires_budget_override = budget_exceeded
    requires_high_value = cart["total"] > settings.high_value_threshold_inr

    cart_hash = compute_cart_hash(
        items=cart["items"],
        diet=user.diet,
        allergens=user.allergens or [],
        default_budget=default_budget,
        address=user.address or "",
        city=user.city or "",
        max_budget=max_budget,
    )

    # Invalidate older active confirmations so only the latest preview is valid.
    invalidate_user_confirmations(db, user.id)

    now = utcnow()
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)
    confirmation_id = generate_confirmation_id()

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_hash=cart_hash,
        cart_snapshot=cart,
        subtotal=cart["subtotal"],
        delivery_fee=cart["delivery_fee"],
        tax=cart["tax"],
        total=cart["total"],
        max_budget=max_budget,
        budget_exceeded=budget_exceeded,
        requires_budget_override=requires_budget_override,
        requires_high_value_approval=requires_high_value,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(confirmation)
    db.commit()

    next_steps = ["Review the authoritative summary and ask the user to confirm before calling place_order."]
    if requires_budget_override:
        next_steps.append(
            f"Total ₹{cart['total']} exceeds the user's default budget of ₹{default_budget}. "
            "Confirm explicitly whether to override the budget (pass confirm_budget_override=true to place_order)."
        )
    if requires_high_value:
        next_steps.append(
            f"High-value order (> ₹{settings.high_value_threshold_inr}): an ADDITIONAL explicit approval is required. "
            "After the user explicitly approves this amount, call confirm_high_value_order(confirmation_id, acknowledged_total) "
            "and pass the returned high_value_approval_id to place_order."
        )

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat() + "Z",
        "expires_in_seconds": settings.confirmation_ttl_seconds,
        "items": cart["items"],
        "restaurants": cart["restaurants"],
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "tax": cart["tax"],
        "total": cart["total"],
        "eta_minutes": cart["eta_minutes"],
        "eta_is_estimate": True,
        "delivery_address": user.address,
        "delivery_city": user.city,
        "max_budget": max_budget,
        "default_budget": default_budget,
        "budget_exceeded": budget_exceeded,
        "requires_budget_override": requires_budget_override,
        "budget_warning": cart["budget_warning"],
        "requires_high_value_approval": requires_high_value,
        "high_value_threshold": settings.high_value_threshold_inr,
        "next_steps": next_steps,
        "allergen_disclaimer": ALLERGEN_DISCLAIMER,
    }


def confirm_high_value_order(
    db: Session,
    user: User,
    confirmation_id: str,
    acknowledged_total: int,
) -> dict:
    """
    Separate second explicit confirmation step required for orders above ₹2,000.
    Generates a single-use high_value_approval_id bound to this confirmation_id and total.
    """
    cid = (confirmation_id or "").strip()
    conf = db.get(OrderConfirmation, cid)
    if conf is None:
        raise GuardrailError("CONFIRMATION_INVALID", "Confirmation ID was not found.", status_code=404)
    if conf.user_id != user.id:
        raise GuardrailError("CONFIRMATION_FORBIDDEN", "This confirmation ID belongs to another user.", status_code=403)
    if conf.used_at is not None:
        raise GuardrailError("CONFIRMATION_REUSED", "This confirmation ID has already been used.", status_code=409)
    if conf.invalidated_at is not None:
        raise GuardrailError("CONFIRMATION_INVALIDATED", "This confirmation was invalidated because your cart or profile changed. Please preview again.", status_code=409)
    if utcnow() >= conf.expires_at:
        raise GuardrailError("CONFIRMATION_EXPIRED", "This confirmation ID has expired. Please call preview_order again.", status_code=409)
    if not conf.requires_high_value_approval:
        raise GuardrailError("HIGH_VALUE_NOT_REQUIRED", "This order does not exceed the high-value threshold.", status_code=400)
    if int(acknowledged_total) != conf.total:
        raise GuardrailError(
            "TOTAL_MISMATCH",
            f"Acknowledged total ₹{acknowledged_total} does not match the authoritative order total ₹{conf.total}.",
            status_code=409,
        )

    # Verify the cart still matches the preview before issuing high-value approval.
    _revalidate_cart_rows(db, user)
    live_cart = build_cart_payload(db, user)
    live_hash = compute_cart_hash(
        items=live_cart["items"],
        diet=user.diet,
        allergens=user.allergens or [],
        default_budget=user.default_budget,
        address=user.address or "",
        city=user.city or "",
        max_budget=conf.max_budget,
    )
    if live_hash != conf.cart_hash:
        conf.invalidated_at = utcnow()
        db.commit()
        raise GuardrailError("CONFIRMATION_CART_MISMATCH", "Your cart or profile changed since preview. Please preview again.", status_code=409)

    approval_id = generate_high_value_approval_id()
    conf.high_value_approval_id = approval_id
    conf.high_value_approved_at = utcnow()
    db.commit()

    return {
        "confirmation_id": conf.confirmation_id,
        "high_value_approval_id": approval_id,
        "approved_total": conf.total,
        "expires_at": conf.expires_at.isoformat() + "Z",
        "message": (
            f"High-value approval recorded for ₹{conf.total}. "
            "Pass both confirmation_id and high_value_approval_id to place_order."
        ),
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_approval_id: str | None = None,
    confirm_budget_override: bool = False,
    idempotency_key: str | None = None,
) -> dict:
    """
    Atomically consume a valid single-use confirmation ID and place the order.
    Revalidates cart hash, restaurant open status, diet, allergens, budgets, and high-value approval.
    """
    clean_idem = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    if clean_idem:
        existing_order = (
            db.query(Order)
            .filter(Order.user_id == user.id, Order.idempotency_key == clean_idem)
            .first()
        )
        if existing_order is not None:
            result = serialize_order(existing_order)
            result["duplicate_prevented"] = True
            result["message"] = "Duplicate request detected via idempotency key; returning original order."
            return result

    cid = (confirmation_id or "").strip()
    if not cid:
        raise GuardrailError("CONFIRMATION_REQUIRED", "A valid confirmation_id from preview_order is required to place an order.", status_code=400)

    conf = db.get(OrderConfirmation, cid)
    if conf is None:
        raise GuardrailError("CONFIRMATION_INVALID", "Invalid confirmation_id. Call preview_order first.", status_code=404)
    if conf.user_id != user.id:
        raise GuardrailError("CONFIRMATION_FORBIDDEN", "This confirmation_id does not belong to your account.", status_code=403)
    if conf.used_at is not None:
        raise GuardrailError("CONFIRMATION_REUSED", "This confirmation_id has already been used and cannot be replayed.", status_code=409)
    if conf.invalidated_at is not None:
        raise GuardrailError("CONFIRMATION_INVALIDATED", "This confirmation_id was invalidated because your cart or profile changed. Please call preview_order again.", status_code=409)

    now = utcnow()
    if now >= conf.expires_at:
        raise GuardrailError("CONFIRMATION_EXPIRED", "This confirmation_id has expired. Please call preview_order again.", status_code=409)

    # Revalidate every item against current DB state (open status, prices, diet, allergens).
    _revalidate_cart_rows(db, user)
    live_cart = build_cart_payload(db, user)
    live_hash = compute_cart_hash(
        items=live_cart["items"],
        diet=user.diet,
        allergens=user.allergens or [],
        default_budget=user.default_budget,
        address=user.address or "",
        city=user.city or "",
        max_budget=conf.max_budget,
    )
    if live_hash != conf.cart_hash or live_cart["total"] != conf.total:
        conf.invalidated_at = now
        db.commit()
        raise GuardrailError(
            "CONFIRMATION_CART_MISMATCH",
            "Your cart, prices, or profile constraints changed after preview_order. Confirmation invalidated; please preview again.",
            status_code=409,
        )

    if conf.max_budget is not None and live_cart["total"] > conf.max_budget:
        raise GuardrailError(
            "BUDGET_EXCEEDED",
            f"Order total ₹{live_cart['total']} exceeds your explicit budget limit of ₹{conf.max_budget}.",
            status_code=409,
        )

    if conf.requires_budget_override and not confirm_budget_override:
        raise GuardrailError(
            "BUDGET_OVERRIDE_REQUIRED",
            f"Order total ₹{live_cart['total']} exceeds your default budget of ₹{user.default_budget}. Explicit confirmation with confirm_budget_override=true is required.",
            status_code=409,
            details={"total": live_cart["total"], "default_budget": user.default_budget},
        )

    if conf.requires_high_value_approval:
        provided = (high_value_approval_id or "").strip()
        expected = conf.high_value_approval_id or ""
        if not provided or not expected or not secrets.compare_digest(provided, expected):
            raise GuardrailError(
                "HIGH_VALUE_APPROVAL_REQUIRED",
                (
                    f"Order total ₹{live_cart['total']} exceeds ₹{settings.high_value_threshold_inr}. "
                    "A normal preview confirmation does not authorize high-value orders. "
                    "Call confirm_high_value_order(confirmation_id, acknowledged_total) after getting a second explicit approval from the user, "
                    "then retry place_order with the returned high_value_approval_id."
                ),
                status_code=409,
                details={
                    "confirmation_id": conf.confirmation_id,
                    "total": live_cart["total"],
                    "high_value_threshold": settings.high_value_threshold_inr,
                },
            )

    # Atomic conditional update guarantees single-use consumption even under concurrent requests.
    consume_stmt = (
        update(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id == conf.confirmation_id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(used_at=now)
    )
    res = db.execute(consume_stmt)
    if res.rowcount != 1:
        db.rollback()
        raise GuardrailError(
            "CONFIRMATION_REUSED",
            "This confirmation_id was already consumed or expired concurrently.",
            status_code=409,
        )

    eta_minutes = live_cart["eta_minutes"] or 30
    stage_times = _build_stage_timestamps(now, eta_minutes)

    order = Order(
        user_id=user.id,
        confirmation_id=conf.confirmation_id,
        idempotency_key=clean_idem,
        status="PLACED",
        subtotal=live_cart["subtotal"],
        delivery_fee=live_cart["delivery_fee"],
        tax=live_cart["tax"],
        total=live_cart["total"],
        delivery_address=user.address or f"{user.city} City Center",
        delivery_city=user.city or "",
        delivery_lat=user.lat,
        delivery_lng=user.lng,
        eta_minutes=eta_minutes,
        restaurant_summary=live_cart["restaurants"],
        **stage_times,
    )
    db.add(order)
    db.flush()

    for item in live_cart["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                restaurant_id=item["restaurant_id"],
                restaurant_name=item["restaurant_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                line_total=item["line_total"],
                veg_type=item["veg_type"],
                jain_friendly=item["jain_friendly"],
                allergens_snapshot=item["allergens"],
                prep_minutes=item["prep_minutes"],
            )
        )

    # Empty the user's cart after successful order placement.
    db.query(CartItem).filter(CartItem.user_id == user.id).delete(synchronize_session=False)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise GuardrailError(
            "DUPLICATE_ORDER",
            "An order for this confirmation or idempotency key already exists.",
            status_code=409,
        ) from exc

    db.refresh(order)
    result = serialize_order(order)
    result["message"] = f"Order {order.id} placed successfully! Estimated delivery in ~{order.eta_minutes} minutes."
    return result


def get_order_for_user(db: Session, user: User, order_id: str) -> dict:
    oid = (order_id or "").strip()
    order = db.get(Order, oid)
    if order is None:
        order = db.query(Order).filter(Order.id.ilike(oid)).first()
    if order is None:
        raise GuardrailError("ORDER_NOT_FOUND", f"Order '{order_id}' was not found.", status_code=404)
    if order.user_id != user.id:
        raise GuardrailError("ORDER_FORBIDDEN", "You do not have permission to access this order.", status_code=403)

    data = serialize_order(order)
    if order.status != data["status"]:
        order.status = data["status"]
        db.commit()
    return data


def list_orders_for_user(db: Session, user: User) -> list[dict]:
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    results = []
    dirty = False
    for order in orders:
        data = serialize_order(order)
        if order.status != data["status"]:
            order.status = data["status"]
            dirty = True
        results.append(data)
    if dirty:
        db.commit()
    return results


def cancel_order_for_user(db: Session, user: User, order_id: str, reason: str = "") -> dict:
    oid = (order_id or "").strip()
    order = db.get(Order, oid)
    if order is None:
        order = db.query(Order).filter(Order.id.ilike(oid)).first()
    if order is None:
        raise GuardrailError("ORDER_NOT_FOUND", f"Order '{order_id}' was not found.", status_code=404)
    if order.user_id != user.id:
        raise GuardrailError("ORDER_FORBIDDEN", "You do not have permission to cancel this order.", status_code=403)

    current = serialize_order(order)
    if current["status"] == "CANCELLED":
        raise GuardrailError("ALREADY_CANCELLED", f"Order '{order.id}' is already cancelled.", status_code=409)
    if not current["can_cancel"]:
        raise GuardrailError(
            "CANCELLATION_NOT_ALLOWED",
            f"Order '{order.id}' is already in '{current['status']}' stage. Orders can only be cancelled during PLACED or ACCEPTED stages.",
            status_code=409,
            details={"order_id": order.id, "status": current["status"]},
        )

    order.cancelled_at = utcnow()
    order.status = "CANCELLED"
    order.cancellation_reason = (reason or "Cancelled by user").strip()[:255]
    db.commit()
    db.refresh(order)
    data = serialize_order(order)
    data["message"] = f"Order {order.id} has been cancelled."
    return data


def get_reorder_suggestions(db: Session, user: User, limit: int = 5) -> list[dict]:
    """G2: Suggest previously ordered dishes after revalidating diet, allergens, price, and availability."""
    past_items = (
        db.query(OrderItem, Order)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    seen: set[str] = set()
    suggestions: list[dict] = []
    for item, _order in past_items:
        if item.dish_id in seen:
            continue
        seen.add(item.dish_id)
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            continue
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            continue
        try:
            validate_dish_for_user(dish, restaurant, user, quantity=1, check_open=True)
        except GuardrailError:
            # Skip dishes that are now closed or violate updated diet/allergen profile.
            continue
        suggestions.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "price": dish.price,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "rating": dish.rating,
                "prep_minutes": dish.prep_minutes,
            }
        )
        if len(suggestions) >= limit:
            break
    return suggestions
