"""Routes for Off-Page Backlink Outreach, Local SEO (GBP), and YouTube/Video Embed SEO."""

from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.engines.offpage_local_video import offpage_local_video_engine
from app.models.site import Site
from app.schemas.content_schema import (
    BacklinkOutreachRequest,
    LocalSEOAuditRequest,
    VideoSEOOptimizeRequest,
)

router = APIRouter(prefix="/api/offpage", tags=["Off-Page, Local & Video SEO"])


@router.post("/backlinks/outreach")
async def generate_backlink_outreach(
    payload: BacklinkOutreachRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await offpage_local_video_engine.find_backlinks_and_draft_outreach(
        site=site,
        niche_keyword=payload.niche_keyword,
        sender_name=payload.sender_name,
        max_prospects=payload.max_prospects,
    )


@router.post("/local-gbp/audit")
async def run_local_gbp_audit(
    payload: LocalSEOAuditRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await offpage_local_video_engine.audit_local_seo_gbp(
        site=site,
        business_name=payload.business_name,
        city=payload.city,
        phone=payload.phone,
        address=payload.address,
        primary_category=payload.primary_category,
        local_keywords=payload.local_keywords,
    )


@router.post("/video-youtube/optimize")
async def optimize_video_seo(
    payload: VideoSEOOptimizeRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await offpage_local_video_engine.optimize_youtube_video_seo(
        site=site,
        video_topic_or_url=payload.video_topic_or_url,
        target_keyword=payload.target_keyword,
        video_duration_seconds=payload.video_duration_seconds,
        embed_page_url=payload.embed_page_url,
    )
