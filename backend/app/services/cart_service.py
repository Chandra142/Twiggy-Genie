from sqlalchemy.orm import Session

from app.config import settings
from app.models import CartItem, Dish, OrderConfirmation, Restaurant, User, utcnow
from app.services.guardrails import (
    GuardrailError,
    calculate_charges,
    evaluate_dish_eligibility,
    validate_dish_for_user,
    validate_quantity,
)
from app.utils.constants import ALLERGEN_DISCLAIMER, estimate_delivery


def invalidate_user_confirmations(db: Session, user_id: str) -> None:
    """Invalidate any unused confirmations whenever cart contents or user constraints change."""
    now = utcnow()
    (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .update({"invalidated_at": now}, synchronize_session=False)
    )


def build_cart_payload(db: Session, user: User) -> dict:
    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, CartItem.restaurant_id == Restaurant.id)
        .filter(CartItem.user_id == user.id)
        .order_by(CartItem.id)
        .all()
    )

    items: list[dict] = []
    subtotal = 0
    max_eta = 0
    restaurants_seen: dict[str, dict] = {}
    safety_issues: list[dict] = []

    for cart_item, dish, restaurant in rows:
        line_total = dish.price * cart_item.quantity
        subtotal += line_total

        eta_info = estimate_delivery(
            restaurant.lat,
            restaurant.lng,
            dish.prep_minutes,
            user_lat=user.lat,
            user_lng=user.lng,
            user_city=user.city,
            restaurant_city=restaurant.city,
        )
        max_eta = max(max_eta, eta_info["eta_minutes"])

        eligible, reasons = evaluate_dish_eligibility(dish, restaurant, user)
        if not eligible:
            safety_issues.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "restaurant_id": restaurant.id,
                    "reasons": reasons,
                }
            )

        restaurants_seen[restaurant.id] = {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "is_open": restaurant.is_open,
            "eta_minutes": eta_info["eta_minutes"],
        }

        items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "restaurant_is_open": restaurant.is_open,
                "quantity": cart_item.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "prep_minutes": dish.prep_minutes,
                "eta_minutes": eta_info["eta_minutes"],
                "eligible": eligible,
                "restriction_reasons": reasons,
            }
        )

    charges = calculate_charges(subtotal)
    budget_limit = user.default_budget
    budget_exceeded = budget_limit is not None and charges["total"] > budget_limit
    requires_high_value = charges["total"] > settings.high_value_threshold_inr

    return {
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        "restaurants": list(restaurants_seen.values()),
        "subtotal": charges["subtotal"],
        "delivery_fee": charges["delivery_fee"],
        "tax": charges["tax"],
        "total": charges["total"],
        "eta_minutes": max_eta if items else None,
        "eta_is_estimate": True if items else False,
        "default_budget": budget_limit,
        "budget_exceeded": budget_exceeded,
        "budget_warning": (
            f"Cart total ₹{charges['total']} exceeds your default budget of ₹{budget_limit} by ₹{charges['total'] - budget_limit}."
            if budget_exceeded
            else None
        ),
        "requires_high_value_approval": requires_high_value,
        "high_value_threshold": settings.high_value_threshold_inr,
        "safety_issues": safety_issues,
        "free_delivery_threshold": settings.free_delivery_threshold_inr,
        "gst_rate_percent": settings.gst_rate_percent,
        "allergen_disclaimer": ALLERGEN_DISCLAIMER,
    }


def _find_dish_and_restaurant(db: Session, dish_id: str) -> tuple[Dish | None, Restaurant | None]:
    did = (dish_id or "").strip()
    dish = db.get(Dish, did)
    if dish is None:
        dish = db.query(Dish).filter(Dish.id.ilike(did)).first()
    if dish is None:
        return None, None
    restaurant = db.get(Restaurant, dish.restaurant_id)
    return dish, restaurant


def mutate_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    action: str = "add",
    replace_dish_id: str | None = None,
    max_budget: int | None = None,
) -> dict:
    """
    Safely add, set quantity, remove, or replace a dish in the authenticated user's cart.
    Invalidates active order confirmations whenever cart state changes.
    """
    act = (action or "add").strip().lower()
    if act not in ("add", "set", "remove", "replace"):
        raise GuardrailError("INVALID_ACTION", f"Unsupported cart action '{action}'. Use add, set, remove, or replace.", status_code=400)

    if max_budget is not None and max_budget < 0:
        raise GuardrailError("INVALID_BUDGET", "Budget limit must be non-negative.", status_code=400)

    if act == "remove":
        dish, _ = _find_dish_and_restaurant(db, dish_id)
        target_id = dish.id if dish else dish_id.strip()
        existing = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id, CartItem.dish_id == target_id)
            .first()
        )
        if existing is None:
            raise GuardrailError("CART_ITEM_NOT_FOUND", f"Dish '{dish_id}' is not in your cart.", status_code=404)
        db.delete(existing)
        invalidate_user_confirmations(db, user.id)
        db.commit()
        payload = build_cart_payload(db, user)
        payload["message"] = f"Removed '{target_id}' from your cart. Previous order confirmations were invalidated."
        return payload

    if act == "set" and quantity == 0:
        # Setting quantity to 0 removes the dish cleanly.
        return mutate_cart(db, user, dish_id=dish_id, quantity=0, action="remove")

    # Validate dish + quantity + safety rules BEFORE modifying cart (keeps old item safe on failed replace!).
    validate_quantity(quantity)
    dish, restaurant = _find_dish_and_restaurant(db, dish_id)
    validate_dish_for_user(dish, restaurant, user, quantity=quantity, check_open=True)
    assert dish is not None and restaurant is not None

    if act == "replace":
        if not replace_dish_id:
            raise GuardrailError("MISSING_REPLACE_DISH_ID", "replace_dish_id is required when action='replace'.", status_code=400)
        old_dish, _ = _find_dish_and_restaurant(db, replace_dish_id)
        old_id = old_dish.id if old_dish else replace_dish_id.strip()
        old_item = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id, CartItem.dish_id == old_id)
            .first()
        )
        if old_item is None:
            raise GuardrailError("CART_ITEM_NOT_FOUND", f"Dish to replace ('{replace_dish_id}') is not in your cart.", status_code=404)
        if old_id != dish.id:
            db.delete(old_item)
            db.flush()

    existing = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id == dish.id)
        .first()
    )

    if act == "add" and existing is not None:
        new_qty = existing.quantity + quantity
        validate_quantity(new_qty)
        existing.quantity = new_qty
    elif existing is not None:
        existing.quantity = quantity
    else:
        db.add(
            CartItem(
                user_id=user.id,
                dish_id=dish.id,
                restaurant_id=restaurant.id,
                quantity=quantity,
            )
        )

    db.flush()

    # Enforce explicit hard max_budget when caller requests strict budget checking.
    if max_budget is not None:
        tentative = build_cart_payload(db, user)
        if tentative["total"] > max_budget:
            db.rollback()
            raise GuardrailError(
                "BUDGET_EXCEEDED",
                f"Adding '{dish.name}' would bring the total (including fees & GST) to ₹{tentative['total']}, exceeding your budget limit of ₹{max_budget}.",
                status_code=409,
                details={
                    "attempted_total": tentative["total"],
                    "max_budget": max_budget,
                    "subtotal": tentative["subtotal"],
                    "delivery_fee": tentative["delivery_fee"],
                    "tax": tentative["tax"],
                },
            )

    invalidate_user_confirmations(db, user.id)
    db.commit()
    payload = build_cart_payload(db, user)
    if act == "replace":
        payload["message"] = f"Replaced '{replace_dish_id}' with {quantity}× '{dish.name}'."
    elif act == "set":
        payload["message"] = f"Updated '{dish.name}' quantity to {quantity}."
    else:
        payload["message"] = f"Added {quantity}× '{dish.name}' from {restaurant.name} to your cart."
    return payload


def clear_cart(db: Session, user: User) -> dict:
    db.query(CartItem).filter(CartItem.user_id == user.id).delete(synchronize_session=False)
    invalidate_user_confirmations(db, user.id)
    db.commit()
    payload = build_cart_payload(db, user)
    payload["message"] = "Cart cleared. Previous order confirmations were invalidated."
    return payload
