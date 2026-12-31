"""Database schema.

VAERS reports are normalized: one row per report, with vaccines and MedDRA symptom terms as
many-to-many relations. Joining the raw files instead yields one row per vaccine x symptom row,
which repeats narratives and leaks them across train/test splits.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from adeguard.ml import EMBEDDING_DIMENSIONS


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB}


# --- VAERS source data ---------------------------------------------------------------------


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("sex IN ('F', 'M')", name="sex"),
        CheckConstraint("recovered IN ('Y', 'N')", name="recovered"),
        CheckConstraint("age_years >= 0", name="age"),
        Index("ix_reports_search", "search", postgresql_using="gin"),
        Index(
            "ix_reports_serious_received",
            "received_date",
            postgresql_where=text("is_serious"),
        ),
    )

    vaers_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    revision: Mapped[int] = mapped_column(comment="VAERS ORDER; follow-ups increment it")
    received_date: Mapped[date] = mapped_column(index=True)
    first_received_date: Mapped[date] = mapped_column(
        comment="Earliest receipt among loaded revisions; use for temporal splits"
    )
    state: Mapped[str | None] = mapped_column(CHAR(2))
    age_years: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    sex: Mapped[str | None] = mapped_column(CHAR(1))
    vaccinated_date: Mapped[date | None]
    onset_date: Mapped[date | None]
    onset_days: Mapped[int | None]

    narrative: Mapped[str | None] = mapped_column(Text)
    narrative_md5: Mapped[str | None] = mapped_column(
        CHAR(32),
        Computed("md5(lower(btrim(narrative)))", persisted=True),
        index=True,
        comment="Groups identical narratives so they stay in one ML split",
    )
    lab_data: Mapped[str | None] = mapped_column(Text)
    other_medications: Mapped[str | None] = mapped_column(Text)
    current_illness: Mapped[str | None] = mapped_column(Text)
    medical_history: Mapped[str | None] = mapped_column(Text)
    allergies: Mapped[str | None] = mapped_column(Text)

    died: Mapped[bool]
    life_threatening: Mapped[bool]
    hospitalized: Mapped[bool]
    hospital_days: Mapped[int | None]
    prolonged_hospitalization: Mapped[bool]
    disabled: Mapped[bool]
    birth_defect: Mapped[bool]
    er_visit: Mapped[bool]
    office_visit: Mapped[bool]
    recovered: Mapped[str | None] = mapped_column(CHAR(1))
    is_serious: Mapped[bool] = mapped_column(
        Computed(
            "died OR life_threatening OR hospitalized OR prolonged_hospitalization"
            " OR disabled OR birth_defect",
            persisted=True,
        ),
        comment="Any outcome VAERS records that meets the regulatory definition of serious",
    )
    search: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', coalesce(narrative, ''))", persisted=True),
        deferred=True,
    )

    vaccines: Mapped[list["ReportVaccine"]] = relationship(back_populates="report")
    symptoms: Mapped[list["Symptom"]] = relationship(secondary="report_symptoms", viewonly=True)


class Vaccine(Base):
    __tablename__ = "vaccines"
    __table_args__ = (UniqueConstraint("vax_type", "manufacturer", "name"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    vax_type: Mapped[str] = mapped_column(String(20))
    manufacturer: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))


class ReportVaccine(Base):
    """One administered dose. A report may list the same product more than once."""

    __tablename__ = "report_vaccines"

    vaers_id: Mapped[int] = mapped_column(
        ForeignKey("reports.vaers_id", ondelete="CASCADE"), primary_key=True
    )
    line_no: Mapped[int] = mapped_column(primary_key=True)
    vaccine_id: Mapped[int] = mapped_column(ForeignKey("vaccines.id"), index=True)
    lot: Mapped[str | None] = mapped_column(String(50))
    dose_series: Mapped[str | None] = mapped_column(String(5))
    route: Mapped[str | None] = mapped_column(String(5))
    site: Mapped[str | None] = mapped_column(String(5))

    report: Mapped[Report] = relationship(back_populates="vaccines")
    vaccine: Mapped[Vaccine] = relationship()


class Symptom(Base):
    __tablename__ = "symptoms"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    term: Mapped[str] = mapped_column(String(200), unique=True, comment="MedDRA preferred term")


class ReportSymptom(Base):
    __tablename__ = "report_symptoms"

    vaers_id: Mapped[int] = mapped_column(
        ForeignKey("reports.vaers_id", ondelete="CASCADE"), primary_key=True
    )
    symptom_id: Mapped[int] = mapped_column(ForeignKey("symptoms.id"), primary_key=True, index=True)


class Cluster(Base):
    """A group of reports with similar narratives."""

    __tablename__ = "clusters"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    label: Mapped[str] = mapped_column(String(300))
    size: Mapped[int]
    serious_rate: Mapped[float]
    top_symptoms: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class ReportEmbedding(Base):
    __tablename__ = "report_embeddings"
    __table_args__ = (
        Index(
            "ix_report_embeddings_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    vaers_id: Mapped[int] = mapped_column(
        ForeignKey("reports.vaers_id", ondelete="CASCADE"), primary_key=True
    )
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    cluster_id: Mapped[int | None] = mapped_column(
        ForeignKey("clusters.id", ondelete="SET NULL"),
        index=True,
        comment="Null when the report fits no cluster",
    )
    map_x: Mapped[float]
    map_y: Mapped[float]


class IngestionRun(Base):
    """Provenance: which files, identified by checksum, produced the current data."""

    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(String(100))
    checksums: Mapped[dict[str, Any]]
    row_counts: Mapped[dict[str, Any]]
    completed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Signal(Base):
    """Disproportionality of one vaccine-symptom pair. Rebuilt by adeguard.signals."""

    __tablename__ = "signals"
    __table_args__ = (
        CheckConstraint(
            "category IN ('clinical', 'investigation', 'product_use', 'target_disease')",
            name="category",
        ),
    )

    vax_type: Mapped[str] = mapped_column(String(20), primary_key=True)
    symptom_id: Mapped[int] = mapped_column(
        ForeignKey("symptoms.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    category: Mapped[str] = mapped_column(String(20))
    reports: Mapped[int]
    serious_reports: Mapped[int]
    expected: Mapped[float]
    prr: Mapped[float | None] = mapped_column(comment="Null: never seen with another vaccine")
    prr_low: Mapped[float | None]
    prr_high: Mapped[float | None]
    ror: Mapped[float | None]
    ror_age_adjusted: Mapped[float | None]
    chi_square: Mapped[float]
    ic: Mapped[float]
    ic025: Mapped[float]
    is_signal: Mapped[bool]

    symptom: Mapped[Symptom] = relationship()


# --- Application data ----------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('analyst', 'admin')", name="role"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), server_default="analyst")
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RefreshToken(Base):
    """One use each. Every token issued from one login shares a family."""

    __tablename__ = "refresh_tokens"

    token_hash: Mapped[str] = mapped_column(CHAR(64), primary_key=True, comment="SHA-256")
    family: Mapped[uuid.UUID] = mapped_column(index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class RateLimit(Base):
    """Fixed-window counters. Kept in Postgres so that all API instances share them."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(400), primary_key=True)
    window_start: Mapped[datetime]
    count: Mapped[int]


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("task", "version"),
        CheckConstraint("task IN ('ner', 'seriousness', 'embedding')", name="task"),
        Index(
            "uq_model_versions_active_task",
            "task",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    task: Mapped[str] = mapped_column(String(20))
    version: Mapped[str] = mapped_column(String(50))
    metrics: Mapped[dict[str, Any]]
    is_active: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Analysis(Base):
    """A narrative a user submitted, with the output and the model that produced it."""

    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint("serious_probability BETWEEN 0 AND 1", name="probability"),
        Index("ix_analyses_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    seriousness_model_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    ner_model_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    narrative: Mapped[str] = mapped_column(Text)
    serious_probability: Mapped[float]
    result: Mapped[dict[str, Any]] = mapped_column(comment="Entities and attributions")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (Index("ix_batches_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    items: Mapped[list["BatchItem"]] = relationship(order_by="BatchItem.position")


class BatchItem(Base):
    """A queued narrative. Requests claim rows with FOR UPDATE SKIP LOCKED."""

    __tablename__ = "batch_items"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'done', 'failed')", name="status"),
        Index("ix_batch_items_pending", "id", postgresql_where=text("status = 'pending'")),
        UniqueConstraint("batch_id", "position"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"))
    position: Mapped[int]
    narrative: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analyses.id", ondelete="SET NULL")
    )

    analysis: Mapped[Analysis | None] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
