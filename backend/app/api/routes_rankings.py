"""Routes for GSC & GA4 Live Ranking Intelligence and Ranking Drop Recovery."""

from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.engines.gsc_ga4_intelligence import ranking_intelligence
from app.models.keyword_ranking import KeywordRanking
from app.models.site import Site

router = APIRouter(prefix="/api/rankings", tags=["GSC & GA4 Ranking Intelligence"])


@router.post("/sync/{site_id}")
async def sync_site_rankings(
    site_id: int, auto_stage_recovery: bool = True, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")
    return await ranking_intelligence.sync_and_diagnose(
        db=db, site=site, auto_stage_recovery=auto_stage_recovery
    )


@router.get("/site/{site_id}")
def get_site_rankings(
    site_id: int, drops_only: bool = False, db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    query = db.query(KeywordRanking).filter(KeywordRanking.site_id == site_id)
    if drops_only:
        query = query.filter(KeywordRanking.is_dropping.is_(True))

    rows = query.order_by(KeywordRanking.recorded_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "keyword": r.keyword,
            "page_url": r.page_url,
            "impressions": r.impressions,
            "clicks": r.clicks,
            "ctr": r.ctr,
            "current_position": r.current_position,
            "previous_position": r.previous_position,
            "position_delta": r.position_delta,
            "ga4_sessions": r.ga4_sessions,
            "ga4_engagement_rate": r.ga4_engagement_rate,
            "is_dropping": r.is_dropping,
            "drop_root_cause": r.drop_root_cause,
            "recommended_fix": r.recommended_fix,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in rows
    ]
