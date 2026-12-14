"""Technical SEO Audit & Core Web Vitals storage model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuditReport(Base):
    __tablename__ = "audit_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    site_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True
    )

    health_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pages_crawled: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Core Web Vitals & Speed Metrics
    cwv_metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Categorized Technical SEO Findings
    broken_links: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    redirect_chains: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    missing_alt_tags: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    duplicate_metas: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    canonical_issues: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    robots_sitemap_status: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    generated_schemas: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    crawled_pages_inventory: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
