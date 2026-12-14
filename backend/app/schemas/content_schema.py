"""Pydantic schemas for Content Generation, Competitor Research, and Off-Page/Local/Video SEO."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class CompetitorResearchRequest(BaseModel):
    site_id: int
    seed_keyword: str = Field(..., min_length=2, max_length=200)
    country_code: str = Field(default="pk")
    top_n: int = Field(default=10, ge=3, le=10)


class ArticleGenerationRequest(BaseModel):
    site_id: int
    target_keyword: str = Field(..., min_length=2, max_length=200)
    content_type: Literal["blog_article", "product_description", "landing_page"] = "blog_article"
    secondary_keywords: List[str] = Field(default_factory=list)
    word_count_target: int = Field(default=1200, ge=250, le=5000)
    tone: str = Field(default="Authoritative, Human, High-Conversion")
    stage_publish: bool = Field(default=True)


class ExistingContentRefreshRequest(BaseModel):
    site_id: int
    page_url: str
    target_keyword: str
    cms_resource_id: Optional[str] = None
    stage_update: bool = Field(default=True)


class MetaOptimizationRequest(BaseModel):
    site_id: int
    page_url: str
    target_keyword: str
    cms_resource_id: Optional[str] = None
    stage_update: bool = Field(default=True)


class BacklinkOutreachRequest(BaseModel):
    site_id: int
    niche_keyword: str
    sender_name: str = Field(default="SEO Partnerships Lead")
    max_prospects: int = Field(default=8, ge=1, le=25)


class LocalSEOAuditRequest(BaseModel):
    site_id: int
    business_name: str
    city: str
    phone: str = Field(default="")
    address: str = Field(default="")
    primary_category: str = Field(default="Local Business")
    local_keywords: List[str] = Field(default_factory=list)


class VideoSEOOptimizeRequest(BaseModel):
    site_id: int
    video_topic_or_url: str
    target_keyword: str
    video_duration_seconds: int = Field(default=480, ge=30, le=14400)
    embed_page_url: Optional[str] = None
