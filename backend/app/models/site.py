"""Managed Website / Store model with CMS credentials and Safety Mode flag."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    url: Mapped[str] = mapped_column(String(512), unique=True, nullable=False, index=True)
    cms_type: Mapped[str] = mapped_column(String(64), default="custom_html", nullable=False)
    cms_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    # Safety Mode: "approval" (1-click user confirm) | "autopilot" (auto-publish with backup)
    execution_mode: Mapped[str] = mapped_column(String(32), default="approval", nullable=False)

    # CMS API Credentials (WP App Password, Shopify Admin Token, Webflow Token, or SFTP/local path)
    cms_credentials: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Google Search Console & GA4 Identifiers
    gsc_property_uri: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    ga4_property_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # Local Business / Niche Metadata
    business_type: Mapped[str] = mapped_column(String(64), default="Website", nullable=False)
    target_country: Mapped[str] = mapped_column(String(64), default="PK", nullable=False)
    target_language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    primary_keywords: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    latest_health_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_audited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
