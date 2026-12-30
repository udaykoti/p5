"""FastAPI dependencies for authentication and role enforcement."""

import secrets

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database.session import get_db
from backend.models.enums import UserRole
from backend.models.tables import User
from backend.services.errors import ForbiddenError, UnauthorizedError
from backend.services.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid Authorization header.", code="missing_token")

    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    try:
        user_id = int(str(sub))
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token subject claim.", code="invalid_token") from exc

    user = db.scalar(select(User).where(User.user_id == user_id))
    if user is None:
        raise UnauthorizedError("User account no longer exists.", code="user_not_found")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise ForbiddenError("Administrator privileges are required.", code="admin_required")
    return current_user


def require_worker_token(
    x_worker_token: str | None = Header(default=None, alias="X-Worker-Token"),
) -> str:
    """Authenticate worker REST requests using a constant-time shared token check."""
    expected = get_settings().worker_api_key
    if not x_worker_token or not secrets.compare_digest(x_worker_token, expected):
        raise UnauthorizedError("Invalid or missing worker token.", code="invalid_worker_token")
    return x_worker_token
