"""Competitor SERP Benchmark & Content Gap Analysis ORM model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CompetitorAnalysis(Base):
    __tablename__ = "competitor_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    site_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, index=True
    )

    seed_keyword: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    search_intent: Mapped[str] = mapped_column(String(48), default="Informational", nullable=False)
    avg_competitor_word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    top_competitors: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    content_gap_keywords: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    recommended_heading_outline: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
