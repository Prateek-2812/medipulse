"""
app/services/audit.py
----------------------
Audit logging service to record who accessed which patient record and when.
Persists audit log entries to the audit_logs table on Site 1.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.site1_models import AuditLog


async def record_audit_log(
    db1: AsyncSession,
    username: str,
    action: str,
    encounter_id: Optional[int] = None,
    patient_nbr: Optional[int] = None,
    user_id: Optional[int] = None,
    details: Optional[str] = None,
) -> AuditLog:
    """Record an audit trail event for patient data access."""
    log_entry = AuditLog(
        user_id=user_id,
        username=username,
        action=action,
        encounter_id=encounter_id,
        patient_nbr=patient_nbr,
        details=details,
        timestamp=datetime.now(timezone.utc),
    )
    db1.add(log_entry)
    await db1.commit()
    await db1.refresh(log_entry)
    return log_entry


async def get_audit_logs(
    db1: AsyncSession,
    limit: int = 100,
    offset: int = 0,
    encounter_id: Optional[int] = None,
    username: Optional[str] = None,
    action: Optional[str] = None,
) -> List[AuditLog]:
    """Retrieve audit logs with optional filtering."""
    stmt = select(AuditLog)
    if encounter_id is not None:
        stmt = stmt.where(AuditLog.encounter_id == encounter_id)
    if username is not None:
        stmt = stmt.where(AuditLog.username == username)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)

    stmt = stmt.order_by(desc(AuditLog.timestamp)).offset(offset).limit(limit)
    res = await db1.execute(stmt)
    return list(res.scalars().all())
