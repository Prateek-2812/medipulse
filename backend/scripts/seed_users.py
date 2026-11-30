#!/usr/bin/env python3
"""
scripts/seed_users.py
---------------------
Seeds the Site 1 PostgreSQL database with default system users:
  1. An Administrator account (role: admin)
  2. A Healthcare Professional / Doctor account (role: healthcare_user)

Idempotent: updates existing accounts or inserts new ones.
Run with:
    python backend/scripts/seed_users.py
"""

import asyncio
import os
import sys
from pathlib import Path

# Allow running from anywhere within the repository
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.core.config import settings
from app.core.database import AsyncSessionSite1, engine_site1
from app.core.security import get_password_hash
from app.db.base import BaseSite1
from app.db.site1_models import User

# Default seed credentials (can be overridden via environment variables)
DEFAULT_USERS = [
    {
        "username": os.environ.get("ADMIN_USERNAME", "admin"),
        "email": os.environ.get("ADMIN_EMAIL", "admin@hospital.org"),
        "full_name": "System Administrator",
        "password": os.environ.get("ADMIN_PASSWORD", "AdminPass123!"),
        "role": "admin",
    },
    {
        "username": os.environ.get("DOCTOR_USERNAME", "doctor"),
        "email": os.environ.get("DOCTOR_EMAIL", "doctor@hospital.org"),
        "full_name": "Dr. Sarah Chen, MD",
        "password": os.environ.get("DOCTOR_PASSWORD", "DoctorPass123!"),
        "role": "healthcare_user",
    },
]


async def seed():
    print("=" * 60)
    print("Seeding Initial Users into Site 1 Authentication Database")
    print(f"Target Site 1: {settings.site1_db_host}:{settings.site1_db_port}/{settings.site1_db_name}")
    print("=" * 60)

    # 1. Ensure Site 1 schema contains users and audit_logs tables
    async with engine_site1.begin() as conn:
        await conn.run_sync(BaseSite1.metadata.create_all)
    print("[DB] Verified tables: users, audit_logs on Site 1.")

    # 2. Insert or update users
    async with AsyncSessionSite1() as session:
        for udata in DEFAULT_USERS:
            username = udata["username"]
            role = udata["role"]
            plain_pass = udata["password"]

            stmt = select(User).where(User.username == username)
            res = await session.execute(stmt)
            user = res.scalars().first()

            if user is None:
                new_user = User(
                    username=username,
                    email=udata["email"],
                    full_name=udata["full_name"],
                    hashed_password=get_password_hash(plain_pass),
                    role=role,
                    is_active=True,
                )
                session.add(new_user)
                await session.commit()
                await session.refresh(new_user)
                print(f"[CREATED] User '{username}' (role: {role}) | ID: {new_user.id}")
            else:
                user.email = udata["email"]
                user.full_name = udata["full_name"]
                user.hashed_password = get_password_hash(plain_pass)
                user.role = role
                user.is_active = True
                await session.commit()
                print(f"[UPDATED] User '{username}' (role: {role}) | ID: {user.id}")

    print("\nDefault Login Credentials:")
    for udata in DEFAULT_USERS:
        print(f"  • Role: {udata['role']:<15} Username: {udata['username']:<10} Password: {udata['password']}")
    print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(seed())
    except Exception as exc:
        print(f"[ERROR] Failed to seed users: {exc}", file=sys.stderr)
        sys.exit(1)
