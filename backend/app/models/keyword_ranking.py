"""GSC & GA4 Live Keyword Ranking and Drop Diagnostics ORM model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class KeywordRanking(Base):
    __tablename__ = "keyword_rankings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    site_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True
    )

    keyword: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    page_url: Mapped[str] = mapped_column(String(512), nullable=False)
    search_intent: Mapped[str] = mapped_column(String(48), default="Informational", nullable=False)

    impressions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ctr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    current_position: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    previous_position: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    position_delta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    ga4_sessions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ga4_engagement_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    is_dropping: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    drop_root_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommended_fix: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
