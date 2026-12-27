from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.services.auth_service import get_user_from_token
from app.services.guardrails import GuardrailError


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Authorization header must use Bearer <token> format.")
    return parts[1].strip()


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = extract_bearer_token(authorization)
    try:
        return get_user_from_token(db, token)
    except GuardrailError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc


def get_current_token(authorization: str | None = Header(default=None)) -> str:
    return extract_bearer_token(authorization)
