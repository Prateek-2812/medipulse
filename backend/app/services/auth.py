"""
app/services/auth.py
---------------------
Authentication service handling user retrieval, verification, and administrative CRUD.
"""

from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_password_hash, verify_password
from app.db.site1_models import User
from app.schemas.auth import UserCreate, UserUpdate


async def get_user_by_username(db1: AsyncSession, username: str) -> Optional[User]:
    """Retrieve user by username from Site 1 users table."""
    res = await db1.execute(select(User).where(User.username == username))
    return res.scalar_one_or_none()


async def get_user_by_email(db1: AsyncSession, email: str) -> Optional[User]:
    """Retrieve user by email from Site 1 users table."""
    res = await db1.execute(select(User).where(User.email == email))
    return res.scalar_one_or_none()


async def get_user_by_id(db1: AsyncSession, user_id: int) -> Optional[User]:
    """Retrieve user by ID."""
    return await db1.get(User, user_id)


async def authenticate_user(
    db1: AsyncSession, username: str, password: str
) -> Optional[User]:
    """Verify credentials and return user if active, else None."""
    user = await get_user_by_username(db1, username)
    if not user:
        return None
    if not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


async def create_user(db1: AsyncSession, user_in: UserCreate) -> User:
    """Create a new user with hashed password."""
    user = User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role=user_in.role,
        is_active=True,
    )
    db1.add(user)
    await db1.commit()
    await db1.refresh(user)
    return user


async def list_users(db1: AsyncSession, skip: int = 0, limit: int = 50) -> List[User]:
    """List users from Site 1."""
    res = await db1.execute(select(User).offset(skip).limit(limit))
    return list(res.scalars().all())


async def update_user(
    db1: AsyncSession, user: User, user_update: UserUpdate
) -> User:
    """Update user properties."""
    if user_update.email is not None:
        user.email = user_update.email
    if user_update.full_name is not None:
        user.full_name = user_update.full_name
    if user_update.role is not None:
        user.role = user_update.role
    if user_update.is_active is not None:
        user.is_active = user_update.is_active
    if user_update.password is not None:
        user.hashed_password = get_password_hash(user_update.password)

    await db1.commit()
    await db1.refresh(user)
    return user


async def delete_user(db1: AsyncSession, user: User) -> None:
    """Delete or deactivate user."""
    await db1.delete(user)
    await db1.commit()
