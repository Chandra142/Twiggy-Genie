from collections import deque
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.routes.deps import get_current_user
from app.schemas.api import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.services.auth_service import (
    authenticate_user,
    create_eval_user,
    register_user,
    serialize_user,
    update_user_profile,
)
from app.services.guardrails import GuardrailError


router = APIRouter(prefix="/api", tags=["auth"])

# Lightweight per-IP rate limiter for /api/eval/token to deter accidental floods
# without ever blocking normal evaluation runs (allows 120 requests/minute/IP).
_eval_hits: dict[str, deque[float]] = {}
_EVAL_LIMIT = 120
_EVAL_WINDOW_SEC = 60.0


def _check_eval_rate_limit(client_ip: str) -> None:
    now = time.monotonic()
    bucket = _eval_hits.setdefault(client_ip, deque())
    while bucket and now - bucket[0] > _EVAL_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= _EVAL_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded for eval token endpoint. Please retry shortly.")
    bucket.append(now)


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    try:
        user, token = register_user(
            db,
            email=payload.email,
            name=payload.name,
            password=payload.password,
            diet=payload.diet,
            allergens=payload.allergens,
            city=payload.city,
            address=payload.address,
            lat=payload.lat,
            lng=payload.lng,
            default_budget=payload.default_budget,
        )
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc
    return {"token": token, "user": serialize_user(user)}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    try:
        user, token = authenticate_user(db, email=payload.email, password=payload.password)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc
    return {"token": token, "user": serialize_user(user)}


@router.post("/auth/logout")
def logout(_user: User = Depends(get_current_user)):
    # JWTs are stateless; clients clear the stored token on logout.
    return {"ok": True, "message": "Logged out. Please discard your client token."}


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user)):
    return serialize_user(user)


@router.put("/profile")
@router.patch("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    try:
        updated = update_user_profile(db, user, updates)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc
    return serialize_user(updated)


@router.post("/eval/token", response_model=EvalTokenResponse)
def issue_eval_token(payload: EvalTokenRequest, request: Request, db: Session = Depends(get_db)):
    """Mandatory competition evaluation endpoint: creates a fresh isolated user and returns a Bearer token."""
    client_ip = request.client.host if request.client else "unknown"
    _check_eval_rate_limit(client_ip)
    try:
        _user, token = create_eval_user(
            db,
            diet=payload.diet,
            allergens=payload.allergens,
            city=payload.city,
            budget=payload.budget,
            address=payload.address,
        )
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc
    return EvalTokenResponse(token=token)
