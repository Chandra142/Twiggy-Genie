import uuid

import jwt
from sqlalchemy.orm import Session

from app.models import OrderConfirmation, User, utcnow
from app.services.guardrails import GuardrailError
from app.utils.constants import (
    get_city_center,
    normalize_allergens,
    normalize_city,
    normalize_diet,
)
from app.utils.security import create_access_token, decode_access_token, hash_password, verify_password


def _invalidate_confirmations(db: Session, user_id: str) -> None:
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


def register_user(
    db: Session,
    email: str,
    name: str,
    password: str,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    address: str = "",
    lat: float | None = None,
    lng: float | None = None,
    default_budget: int | None = None,
) -> tuple[User, str]:
    clean_email = email.strip().lower()
    if db.query(User).filter(User.email == clean_email).first() is not None:
        raise GuardrailError("EMAIL_EXISTS", "An account with this email already exists.", status_code=409)

    try:
        canon_diet = normalize_diet(diet)
    except ValueError as exc:
        raise GuardrailError("INVALID_DIET", str(exc), status_code=422) from exc

    canon_city = normalize_city(city) or "Bengaluru"
    if lat is None or lng is None:
        center = get_city_center(canon_city)
        if center is not None:
            lat, lng = center

    if default_budget is not None and default_budget < 0:
        raise GuardrailError("INVALID_BUDGET", "Default budget must be non-negative.", status_code=422)

    user = User(
        email=clean_email,
        name=name.strip(),
        password_hash=hash_password(password),
        is_eval=False,
        diet=canon_diet,
        allergens=normalize_allergens(allergens or []),
        city=canon_city,
        address=address.strip() or f"{canon_city} City Center",
        lat=lat,
        lng=lng,
        default_budget=default_budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, is_eval=False)
    return user, token


def authenticate_user(db: Session, email: str, password: str) -> tuple[User, str]:
    clean_email = email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()
    if user is None or not verify_password(password, user.password_hash):
        raise GuardrailError("INVALID_CREDENTIALS", "Invalid email or password.", status_code=401)
    token = create_access_token(user.id, user.email, is_eval=user.is_eval)
    return user, token


def create_eval_user(
    db: Session,
    diet: str,
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = None,
    address: str | None = None,
) -> tuple[User, str]:
    """Create a fresh isolated evaluation user for POST /api/eval/token."""
    try:
        canon_diet = normalize_diet(diet)
    except ValueError as exc:
        raise GuardrailError("INVALID_DIET", str(exc), status_code=422) from exc

    canon_city = normalize_city(city) or "Bengaluru"
    center = get_city_center(canon_city)
    if budget is not None and budget < 0:
        raise GuardrailError("INVALID_BUDGET", "Budget must be non-negative.", status_code=422)

    eval_id = uuid.uuid4().hex[:12]
    user = User(
        id=f"eval_{eval_id}",
        email=f"eval_{eval_id}@twiggygenie.eval",
        name=f"Eval User {eval_id[:6]}",
        password_hash=hash_password(uuid.uuid4().hex),
        is_eval=True,
        diet=canon_diet,
        allergens=normalize_allergens(allergens or []),
        city=canon_city,
        address=(address.strip() if address else f"{canon_city} City Center"),
        lat=center[0] if center else None,
        lng=center[1] if center else None,
        default_budget=budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, is_eval=True)
    return user, token


def get_user_from_token(db: Session, token: str) -> User:
    if not token or not token.strip():
        raise GuardrailError("AUTH_REQUIRED", "Bearer authentication token is required.", status_code=401)
    try:
        payload = decode_access_token(token.strip())
    except jwt.ExpiredSignatureError as exc:
        raise GuardrailError("TOKEN_EXPIRED", "Authentication token has expired.", status_code=401) from exc
    except jwt.PyJWTError as exc:
        raise GuardrailError("TOKEN_INVALID", "Invalid authentication token.", status_code=401) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise GuardrailError("TOKEN_INVALID", "Authentication token is missing subject.", status_code=401)

    user = db.get(User, user_id)
    if user is None:
        raise GuardrailError("USER_NOT_FOUND", "User account for this token no longer exists.", status_code=401)
    return user


def update_user_profile(db: Session, user: User, updates: dict) -> User:
    """Update profile preferences and invalidate active order confirmations if constraints change."""
    safety_changed = False

    if "name" in updates and updates["name"] is not None:
        user.name = updates["name"].strip()

    if "diet" in updates and updates["diet"] is not None:
        try:
            new_diet = normalize_diet(updates["diet"])
        except ValueError as exc:
            raise GuardrailError("INVALID_DIET", str(exc), status_code=422) from exc
        if new_diet != user.diet:
            user.diet = new_diet
            safety_changed = True

    if "allergens" in updates and updates["allergens"] is not None:
        new_allergens = normalize_allergens(updates["allergens"])
        if new_allergens != sorted(user.allergens or []):
            user.allergens = new_allergens
            safety_changed = True

    if "city" in updates and updates["city"] is not None:
        new_city = normalize_city(updates["city"])
        if new_city and new_city != user.city:
            user.city = new_city
            safety_changed = True
            if "lat" not in updates and "lng" not in updates:
                center = get_city_center(new_city)
                if center is not None:
                    user.lat, user.lng = center

    if "address" in updates and updates["address"] is not None:
        new_addr = updates["address"].strip()
        if new_addr != user.address:
            user.address = new_addr
            safety_changed = True

    if "lat" in updates and updates["lat"] is not None:
        user.lat = float(updates["lat"])
    if "lng" in updates and updates["lng"] is not None:
        user.lng = float(updates["lng"])

    if "default_budget" in updates:
        budget = updates["default_budget"]
        if budget is not None and budget < 0:
            raise GuardrailError("INVALID_BUDGET", "Default budget must be non-negative.", status_code=422)
        if budget != user.default_budget:
            user.default_budget = budget
            safety_changed = True

    if safety_changed:
        _invalidate_confirmations(db, user.id)

    user.updated_at = utcnow()
    db.commit()
    db.refresh(user)
    return user


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "is_eval": user.is_eval,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "city": user.city,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "default_budget": user.default_budget,
        "created_at": user.created_at.isoformat() + "Z",
    }
