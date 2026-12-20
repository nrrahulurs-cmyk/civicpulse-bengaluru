from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import GeoPointType, GeoPolygonType


def utc_now() -> datetime:
    return datetime.now(UTC)


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "org_type IN ('authority', 'corporation', 'parastatal_agency', 'department')",
            name="org_type_valid",
        ),
        Index("ix_organizations_org_type", "org_type"),
    )

    org_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    org_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_org_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="SET NULL"), nullable=True
    )
    helpline: Mapped[str | None] = mapped_column(String(32), nullable=True)
    portal_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Jurisdiction(Base):
    __tablename__ = "jurisdictions"
    __table_args__ = (Index("ix_jurisdictions_org_id", "org_id"),)

    jurisdiction_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    jurisdiction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(200), nullable=False)
    official_ward_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    geom: Mapped[str | None] = mapped_column(GeoPolygonType(), nullable=True)
    dataset_version: Mapped[str] = mapped_column(String(64), default="baseline", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Ward(Base):
    __tablename__ = "wards"
    __table_args__ = (
        UniqueConstraint("org_id", "ward_number", name="uq_wards_org_ward_number"),
        Index(
            "ix_wards_bbox",
            "bbox_min_lat",
            "bbox_max_lat",
            "bbox_min_lon",
            "bbox_max_lon",
        ),
    )

    ward_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jurisdiction_id: Mapped[int] = mapped_column(
        ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    ward_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(200), nullable=False)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    geom: Mapped[str | None] = mapped_column(GeoPolygonType(), nullable=True)
    source_dataset: Mapped[str] = mapped_column(String(120), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (Index("ix_assets_org_ward", "org_id", "ward_id"),)

    asset_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="RESTRICT"), nullable=False
    )
    ward_id: Mapped[int | None] = mapped_column(
        ForeignKey("wards.ward_id", ondelete="SET NULL"), nullable=True
    )
    asset_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    name_kn: Mapped[str] = mapped_column(String(200), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_geom: Mapped[str | None] = mapped_column(GeoPointType(), nullable=True)
    condition_status: Mapped[str] = mapped_column(String(32), default="operational", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class SlaPolicy(Base):
    __tablename__ = "sla_policies"
    __table_args__ = (
        UniqueConstraint("org_id", "category_code", "priority", name="uq_sla_org_cat_priority"),
        CheckConstraint("sla_hours > 0", name="sla_hours_positive"),
    )

    sla_policy_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=True
    )
    category_code: Mapped[str] = mapped_column(String(48), nullable=False)
    priority: Mapped[str] = mapped_column(String(24), nullable=False)
    sla_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    escalation_l1_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    escalation_l2_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    is_demo_baseline: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
