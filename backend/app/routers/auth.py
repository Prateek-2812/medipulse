"""
app/routers/auth.py
--------------------
Authentication endpoints: login, token issuance, and profile retrieval.
"""

from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db
from app.core.deps import get_current_user
from app.core.security import create_access_token
from app.db.site1_models import User
from app.schemas.auth import LoginRequest, Token, UserResponse
from app.services.auth import authenticate_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=Token, summary="JWT User Login")
async def login(
    login_data: LoginRequest,
    db1: AsyncSession = Depends(get_site1_db),
):
    """
    Authenticate user credentials and issue a signed JWT token containing user role.
    Accepts JSON body: { "username": "...", "password": "..." }.
    """
    user = await authenticate_user(
        db1, username=login_data.username, password=login_data.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        subject=user.username,
        role=user.role,
        user_id=user.id,
    )
    return Token(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        username=user.username,
        user_id=user.id,
    )


@router.post("/token", response_model=Token, summary="OAuth2 compatible login endpoint", include_in_schema=False)
async def login_oauth2(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db1: AsyncSession = Depends(get_site1_db),
):
    """Form-encoded login for Swagger UI interactive authentication."""
    user = await authenticate_user(
        db1, username=form_data.username, password=form_data.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    access_token = create_access_token(
        subject=user.username,
        role=user.role,
        user_id=user.id,
    )
    return Token(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        username=user.username,
        user_id=user.id,
    )


@router.get("/me", response_model=UserResponse, summary="Get current authenticated user profile")
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
):
    """Return profile information of current authenticated user."""
    return current_user
