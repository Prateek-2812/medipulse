"""
app/db/base.py
--------------
Each DB site needs its own DeclarativeBase so that SQLAlchemy metadata
(and therefore create_all / drop_all) is isolated per engine.

Usage:
    class Patient(BaseSite1):
        __tablename__ = "patients"
        ...
"""

from sqlalchemy.orm import DeclarativeBase


class BaseSite1(DeclarativeBase):
    """Base for all Site 1 (Patient & Admission) models."""
    pass


class BaseSite2(DeclarativeBase):
    """Base for all Site 2 (Diagnosis & Medication) models."""
    pass


class BaseSite3(DeclarativeBase):
    """Base for all Site 3 (Laboratory & Clinical) models."""
    pass
