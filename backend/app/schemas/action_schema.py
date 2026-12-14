"""Pydantic schemas for Action Approval Queue, Rollback Snapshots, and Push Subscriptions."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class SEOActionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    site_id: int
    action_type: str
    target_url: str
    cms_resource_type: str
    cms_resource_id: Optional[str]
    title: str
    reasoning: str
    priority: str
    payload_before: Dict[str, Any]
    payload_after: Dict[str, Any]
    status: str
    execution_mode: str
    snapshot_id: Optional[int]
    error_message: Optional[str]
    created_at: datetime
    executed_at: Optional[datetime]


class BackupSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    site_id: int
    action_id: int
    cms_type: str
    target_url: str
    cms_resource_type: str
    cms_resource_id: Optional[str]
    state_before: Dict[str, Any]
    state_after: Dict[str, Any]
    checksum_sha256: str
    is_rolled_back: bool
    created_at: datetime
    rolled_back_at: Optional[datetime]


class PushSubscriptionCreateRequest(BaseModel):
    endpoint: str
    keys: Dict[str, str]
    device_label: str = Field(default="android_pwa")
