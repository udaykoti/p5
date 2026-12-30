"""Authentication routes: register, login, and current-user profile."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from pydantic import BaseModel, Field, field_validator

from backend.api.deps import get_current_user
from backend.database.session import get_db
from backend.models.tables import User
from backend.schemas.auth import (
    PASSWORD_DIGIT,
    PASSWORD_LOWER,
    PASSWORD_UPPER,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from backend.services.auth_service import authenticate_user, register_user
from backend.services.errors import UnauthorizedError
from backend.services.security import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Auth"])


class UpdateProfileRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must contain at least 2 non-space characters.")
        return cleaned


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_strength(cls, value: str) -> str:
        if not PASSWORD_UPPER.search(value):
            raise ValueError("Password must include at least one uppercase letter.")
        if not PASSWORD_LOWER.search(value):
            raise ValueError("Password must include at least one lowercase letter.")
        if not PASSWORD_DIGIT.search(value):
            raise ValueError("Password must include at least one number.")
        return value


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> User:
    return register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and receive a JWT access token",
)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user, token, expires_in = authenticate_user(db, payload)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Return the currently authenticated user",
)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update the authenticated user's display name",
)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    current_user.name = payload.name
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post(
    "/change-password",
    summary="Change the authenticated user's password after verifying current password",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise UnauthorizedError("Current password is incorrect.", code="invalid_credentials")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"updated": True}
