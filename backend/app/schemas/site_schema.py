"""Pydantic schemas for site registration, CMS detection, safety modes, and LLM switching."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

ExecutionModeType = Literal["approval", "autopilot"]
LLMProviderLiteral = Literal["gemini", "openai", "groq", "ollama"]


class SiteCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    url: HttpUrl
    execution_mode: ExecutionModeType = Field(default="approval")
    cms_type: Optional[str] = Field(default=None)
    cms_credentials: Dict[str, Any] = Field(default_factory=dict)
    gsc_property_uri: Optional[str] = Field(default=None)
    ga4_property_id: Optional[str] = Field(default=None)
    business_type: str = Field(default="Website")
    target_country: str = Field(default="PK")
    target_language: str = Field(default="en")
    primary_keywords: List[str] = Field(default_factory=list)


class SiteModeUpdateRequest(BaseModel):
    execution_mode: ExecutionModeType


class SiteCredentialsUpdateRequest(BaseModel):
    cms_credentials: Dict[str, Any]
    gsc_property_uri: Optional[str] = None
    ga4_property_id: Optional[str] = None
    primary_keywords: Optional[List[str]] = None


class SiteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    cms_type: str
    cms_confidence: float
    execution_mode: str
    gsc_property_uri: Optional[str]
    ga4_property_id: Optional[str]
    business_type: str
    target_country: str
    target_language: str
    primary_keywords: List[str]
    latest_health_score: float
    is_active: bool
    last_audited_at: Optional[datetime]
    created_at: datetime


class LLMProviderSwitchRequest(BaseModel):
    provider: LLMProviderLiteral
    model: Optional[str] = None
    api_key: Optional[str] = None
    fallback_provider: Optional[LLMProviderLiteral] = None
    persist_to_env: bool = Field(default=False)
