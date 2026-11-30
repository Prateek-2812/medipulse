"""
app/db/site1_models.py
----------------------
SQLAlchemy ORM models for Site 1 — Patient & Admission Data.

Tables
------
admission_type_lookup    lookup, replicated to Sites 2 & 3
patients                 patient demographics, replicated to Site 2
admissions               logical table (schema ref, kept empty in practice)
admissions_emergency     H-fragment: admission_type_id = 1
admissions_urgent        H-fragment: admission_type_id = 2
admissions_elective      H-fragment: admission_type_id = 3
admissions_other         H-fragment: admission_type_id NOT IN (1,2,3) or NULL
"""

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, ForeignKey,
    Integer, SmallInteger, String, TIMESTAMP,
)
from sqlalchemy.orm import relationship

from app.db.base import BaseSite1


# ─── Lookup ───────────────────────────────────────────────────────────────────
class AdmissionTypeLookup(BaseSite1):
    __tablename__ = "admission_type_lookup"

    id          = Column(SmallInteger, primary_key=True)
    description = Column(String(60), nullable=False)


# ─── Patient Demographics ─────────────────────────────────────────────────────
class Patient(BaseSite1):
    __tablename__ = "patients"

    patient_nbr = Column(BigInteger, primary_key=True)
    race        = Column(String(25))
    gender      = Column(String(10), nullable=False)
    age         = Column(String(10), nullable=False)

    admissions_emergency = relationship("AdmissionEmergency", back_populates="patient")
    admissions_urgent    = relationship("AdmissionUrgent",    back_populates="patient")
    admissions_elective  = relationship("AdmissionElective",  back_populates="patient")
    admissions_other     = relationship("AdmissionOther",     back_populates="patient")


# ─── Logical Admissions (schema reference) ───────────────────────────────────
class Admission(BaseSite1):
    __tablename__ = "admissions"

    encounter_id             = Column(BigInteger, primary_key=True)
    patient_nbr              = Column(BigInteger, ForeignKey("patients.patient_nbr"), nullable=False)
    admission_type_id        = Column(SmallInteger, ForeignKey("admission_type_lookup.id"))
    discharge_disposition_id = Column(SmallInteger)
    admission_source_id      = Column(SmallInteger)
    time_in_hospital         = Column(SmallInteger, nullable=False)
    number_outpatient        = Column(SmallInteger, nullable=False, default=0)
    number_emergency         = Column(SmallInteger, nullable=False, default=0)
    number_inpatient         = Column(SmallInteger, nullable=False, default=0)


# ─── Shared column mixin for fragment tables ──────────────────────────────────
class _AdmissionFragmentMixin:
    encounter_id             = Column(BigInteger, primary_key=True)
    patient_nbr              = Column(BigInteger, ForeignKey("patients.patient_nbr"), nullable=False)
    discharge_disposition_id = Column(SmallInteger)
    admission_source_id      = Column(SmallInteger)
    time_in_hospital         = Column(SmallInteger, nullable=False)
    number_outpatient        = Column(SmallInteger, nullable=False, default=0)
    number_emergency         = Column(SmallInteger, nullable=False, default=0)
    number_inpatient         = Column(SmallInteger, nullable=False, default=0)


# ─── Fragment 1: Emergency ────────────────────────────────────────────────────
class AdmissionEmergency(_AdmissionFragmentMixin, BaseSite1):
    __tablename__ = "admissions_emergency"
    __table_args__ = (
        CheckConstraint("admission_type_id = 1", name="chk_emrg_type"),
    )

    admission_type_id = Column(SmallInteger, nullable=False, default=1)
    patient = relationship("Patient", back_populates="admissions_emergency")


# ─── Fragment 2: Urgent ───────────────────────────────────────────────────────
class AdmissionUrgent(_AdmissionFragmentMixin, BaseSite1):
    __tablename__ = "admissions_urgent"
    __table_args__ = (
        CheckConstraint("admission_type_id = 2", name="chk_urgn_type"),
    )

    admission_type_id = Column(SmallInteger, nullable=False, default=2)
    patient = relationship("Patient", back_populates="admissions_urgent")


# ─── Fragment 3: Elective ─────────────────────────────────────────────────────
class AdmissionElective(_AdmissionFragmentMixin, BaseSite1):
    __tablename__ = "admissions_elective"
    __table_args__ = (
        CheckConstraint("admission_type_id = 3", name="chk_elec_type"),
    )

    admission_type_id = Column(SmallInteger, nullable=False, default=3)
    patient = relationship("Patient", back_populates="admissions_elective")


# ─── Fragment 4: Other / Unknown ──────────────────────────────────────────────
class AdmissionOther(_AdmissionFragmentMixin, BaseSite1):
    __tablename__ = "admissions_other"
    __table_args__ = (
        CheckConstraint(
            "admission_type_id IS NULL OR admission_type_id NOT IN (1, 2, 3)",
            name="chk_othr_type",
        ),
    )

    admission_type_id = Column(SmallInteger)
    patient = relationship("Patient", back_populates="admissions_other")


# ─── Fragment routing helper ──────────────────────────────────────────────────
_FRAGMENT_MAP = {1: AdmissionEmergency, 2: AdmissionUrgent, 3: AdmissionElective}


def admission_fragment_class(admission_type_id):
    """Return the correct fragment ORM class for a given admission_type_id."""
    return _FRAGMENT_MAP.get(admission_type_id, AdmissionOther)


# ─── Auth & User Management (Site 1) ──────────────────────────────────────────
class User(BaseSite1):
    __tablename__ = "users"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    username        = Column(String(50), unique=True, nullable=False, index=True)
    email           = Column(String(100), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name       = Column(String(100), nullable=True)
    role            = Column(String(30), nullable=False, default="healthcare_user")  # 'admin' | 'healthcare_user'
    is_active       = Column(Boolean, nullable=False, default=True)
    created_at      = Column(TIMESTAMP(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class AuditLog(BaseSite1):
    __tablename__ = "audit_logs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    user_id      = Column(Integer, nullable=True)
    username     = Column(String(50), nullable=False)
    action       = Column(String(50), nullable=False)  # 'VIEW_PATIENT', 'SEARCH_PATIENTS', 'RUN_PREDICTION', 'VIEW_EXPLANATION'
    encounter_id = Column(BigInteger, nullable=True)
    patient_nbr  = Column(BigInteger, nullable=True)
    timestamp    = Column(TIMESTAMP(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    details      = Column(String(255), nullable=True)
