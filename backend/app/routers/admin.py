"""
app/routers/admin.py
---------------------
Administrative user management and patient access audit log retrieval.
All endpoints require the 'admin' role.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_site1_db
from app.core.deps import require_admin
from app.db.site1_models import User
from app.schemas.auth import AuditLogResponse, UserCreate, UserResponse, UserUpdate
from app.services.audit import get_audit_logs
from app.services.auth import (
    create_user,
    delete_user,
    get_user_by_email,
    get_user_by_id,
    get_user_by_username,
    list_users,
    update_user,
)

router = APIRouter(prefix="/admin", tags=["Admin User Management"])


@router.get("/users", response_model=List[UserResponse], summary="List all users (Admin only)")
async def admin_list_users(
    skip: int = Query(default=0, ge=0),
    offset: Optional[int] = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    """Retrieve all system users with roles and status."""
    effective_skip = offset if offset is not None else skip
    return await list_users(db1, skip=effective_skip, limit=limit)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED, summary="Create a new user (Admin only)")
async def admin_create_user(
    user_in: UserCreate,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    """Create a new user account with role ('admin' or 'healthcare_user')."""
    existing_user = await get_user_by_username(db1, user_in.username)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Username '{user_in.username}' is already registered",
        )
    existing_email = await get_user_by_email(db1, user_in.email)
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email '{user_in.email}' is already registered",
        )

    return await create_user(db1, user_in)


@router.get("/users/{user_id}", response_model=UserResponse, summary="Get user details by ID (Admin only)")
async def admin_get_user(
    user_id: int,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    user = await get_user_by_id(db1, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )
    return user


@router.put("/users/{user_id}", response_model=UserResponse, summary="Update user by ID (Admin only)")
async def admin_update_user(
    user_id: int,
    user_update: UserUpdate,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    user = await get_user_by_id(db1, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )
    return await update_user(db1, user, user_update)


@router.delete("/users/{user_id}", summary="Delete user by ID (Admin only)")
async def admin_delete_user(
    user_id: int,
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    if current_admin.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete own administrator account",
        )
    user = await get_user_by_id(db1, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )
    await delete_user(db1, user)
    return {"status": "deleted", "user_id": user_id}


@router.get("/audit-logs", response_model=List[AuditLogResponse], summary="Get patient data access audit logs (Admin only)")
async def admin_get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    encounter_id: Optional[int] = Query(default=None),
    username: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    current_admin: User = Depends(require_admin),
    db1: AsyncSession = Depends(get_site1_db),
):
    """Audit log tracking who accessed which patient encounter and when."""
    return await get_audit_logs(
        db1, limit=limit, offset=offset, encounter_id=encounter_id, username=username, action=action
    )
