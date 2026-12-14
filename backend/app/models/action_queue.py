"""SEO Action Queue ORM model powering Approval Mode and Auto-Pilot execution."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SEOAction(Base):
    __tablename__ = "seo_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    site_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # e.g., update_meta, inject_schema, fix_alt_text, update_content, create_redirect, outreach_draft
    action_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_url: Mapped[str] = mapped_column(String(512), nullable=False)
    cms_resource_type: Mapped[str] = mapped_column(String(64), default="page", nullable=False)
    cms_resource_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[str] = mapped_column(String(24), default="high", nullable=False)

    payload_before: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    payload_after: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # pending | approved | applied | rejected | rolled_back | failed
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    execution_mode: Mapped[str] = mapped_column(String(32), default="approval", nullable=False)
    snapshot_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
