"""Pydantic schemas for Technical SEO Audits and JSON-LD Schema Generation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class AuditTriggerRequest(BaseModel):
    site_id: int
    max_pages: int = Field(default=15, ge=1, le=200)
    use_headless_browser: bool = Field(default=False)
    auto_stage_fixes: bool = Field(default=True)


class SchemaGenerateRequest(BaseModel):
    site_id: int
    page_url: str
    schema_type: Literal[
        "auto",
        "Product",
        "FAQPage",
        "Article",
        "LocalBusiness",
        "Organization",
        "VideoObject",
    ] = "auto"
    extra_attributes: Dict[str, Any] = Field(default_factory=dict)
    stage_injection: bool = Field(default=True)


class AuditReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    site_id: int
    health_score: float
    pages_crawled: int
    cwv_metrics: Dict[str, Any]
    broken_links: List[Dict[str, Any]]
    redirect_chains: List[Dict[str, Any]]
    missing_alt_tags: List[Dict[str, Any]]
    duplicate_metas: List[Dict[str, Any]]
    canonical_issues: List[Dict[str, Any]]
    robots_sitemap_status: Dict[str, Any]
    generated_schemas: List[Dict[str, Any]]
    created_at: datetime
