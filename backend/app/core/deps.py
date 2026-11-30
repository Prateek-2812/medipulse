"""
app/core/deps.py
-----------------
FastAPI dependency injectors for authentication and role-based access control (RBAC).

Roles:
  - 'admin': Full access to all endpoints (users, DB monitoring, consistency audits, whitelist queries).
  - 'healthcare_user': Access to patient search, clinical predictions, and XAI explanations.
"""

from typing import Annotated, Optional
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db
from app.core.security import decode_access_token
from app.db.site1_models import User
from app.services.auth import get_user_by_username

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user(
    token: Annotated[Optional[str], Depends(oauth2_scheme)] = None,
    authorization: Annotated[Optional[str], Header()] = None,
    db1: AsyncSession = Depends(get_site1_db),
) -> User:
    """Extract and validate JWT token from Bearer header, then load User from Site 1."""
    raw_token = token
    if not raw_token and authorization:
        parts = authorization.split(" ")
        if len(parts) == 2 and parts[0].lower() == "bearer":
            raw_token = parts[1]

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(raw_token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    username: Optional[str] = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing subject",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await get_user_by_username(db1, username=username)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )
    return user


async def require_admin(
    current_user: Annotated[User, Depends(get_current_user)]
) -> User:
    """Ensure authenticated user has 'admin' privileges."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: requires 'admin' role privileges",
        )
    return current_user


async def require_healthcare_user(
    current_user: Annotated[User, Depends(get_current_user)]
) -> User:
    """Ensure authenticated user has 'healthcare_user' or 'admin' privileges."""
    if current_user.role not in ("healthcare_user", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: requires healthcare user privileges",
        )
    return current_user
