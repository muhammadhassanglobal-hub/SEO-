"""Typed state definition for the LangGraph Autonomous SEO Agent pipeline."""

from __future__ import annotations

from typing import Any, Dict, List, TypedDict


class SEOAgentState(TypedDict, total=False):
    site_id: int
    site_url: str
    cms_type: str
    execution_mode: str
    seed_keywords: List[str]
    audit_summary: Dict[str, Any]
    ranking_drops: List[Dict[str, Any]]
    competitor_gaps: List[Dict[str, Any]]
    generated_schemas: List[Dict[str, Any]]
    staged_action_ids: List[int]
    daily_action_plan: List[str]
    errors: List[str]
