from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets

import bcrypt
import jwt

from app.config import settings


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, is_eval: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "is_eval": is_eval,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def generate_confirmation_id() -> str:
    return f"conf_{secrets.token_urlsafe(24)}"


def generate_high_value_approval_id() -> str:
    return f"hv_{secrets.token_urlsafe(24)}"


def compute_cart_hash(
    items: list[dict],
    diet: str,
    allergens: list[str],
    default_budget: int | None,
    address: str,
    city: str,
    max_budget: int | None = None,
) -> str:
    """Bind confirmation tokens to exact cart contents, prices, and user safety constraints."""
    canonical_items = sorted(
        (
            {
                "dish_id": i["dish_id"],
                "restaurant_id": i["restaurant_id"],
                "quantity": i["quantity"],
                "unit_price": i["unit_price"],
            }
            for i in items
        ),
        key=lambda x: x["dish_id"],
    )
    payload = {
        "items": canonical_items,
        "diet": diet,
        "allergens": sorted(allergens),
        "default_budget": default_budget,
        "max_budget": max_budget,
        "address": address.strip(),
        "city": city.strip(),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def redact_sensitive(data: object) -> object:
    """Strip likely secrets/tokens from dicts before storing or logging traces."""
    sensitive_keys = {"token", "password", "password_hash", "authorization", "api_key", "secret"}
    if isinstance(data, dict):
        return {
            k: ("***" if k.lower() in sensitive_keys else redact_sensitive(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_sensitive(v) for v in data]
    return data
