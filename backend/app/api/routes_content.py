"""Routes for Autonomous SEO Article/Product Writing, Legacy Content Refresh, and High-CTR A/B Metas."""

from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.engines.content_optimizer import content_optimizer
from app.models.site import Site
from app.schemas.content_schema import (
    ArticleGenerationRequest,
    ExistingContentRefreshRequest,
    MetaOptimizationRequest,
)

router = APIRouter(prefix="/api/content", tags=["Autonomous Content & On-Page Optimizer"])


@router.post("/generate")
async def generate_seo_article_or_product(
    payload: ArticleGenerationRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await content_optimizer.generate_seo_content(
        db=db,
        site=site,
        target_keyword=payload.target_keyword,
        content_type=payload.content_type,
        secondary_keywords=payload.secondary_keywords,
        word_count_target=payload.word_count_target,
        tone=payload.tone,
        stage_publish=payload.stage_publish,
    )


@router.post("/refresh")
async def refresh_legacy_page(
    payload: ExistingContentRefreshRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await content_optimizer.refresh_existing_page(
        db=db,
        site=site,
        page_url=payload.page_url,
        target_keyword=payload.target_keyword,
        cms_resource_id=payload.cms_resource_id,
        stage_update=payload.stage_update,
    )


@router.post("/meta-ab")
async def optimize_meta_ab(
    payload: MetaOptimizationRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await content_optimizer.generate_high_ctr_meta_ab(
        db=db,
        site=site,
        page_url=payload.page_url,
        target_keyword=payload.target_keyword,
        cms_resource_id=payload.cms_resource_id,
        stage_update=payload.stage_update,
    )
