"""Authentication service for registration and login."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import UserRole
from backend.models.tables import User
from backend.schemas.auth import UserLoginRequest, UserRegisterRequest
from backend.services.errors import ConflictError, UnauthorizedError
from backend.services.security import create_access_token, hash_password, verify_password


def register_user(db: Session, payload: UserRegisterRequest) -> User:
    """Create a new standard user account after checking for duplicate email."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError("An account with this email already exists.", code="email_already_exists")

    user = User(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.USER,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: UserLoginRequest) -> tuple[User, str, int]:
    """Validate credentials and issue a signed JWT access token."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

    token, expires_in = create_access_token(user.user_id, user.role.value)
    return user, token, expires_in
