"""Routes for Competitor SERP Scraping, Content Gap Discovery, and Search Intent Classification."""

from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.engines.competitor_research import competitor_engine
from app.models.competitor import CompetitorAnalysis
from app.models.site import Site
from app.schemas.content_schema import CompetitorResearchRequest

router = APIRouter(prefix="/api/competitors", tags=["Competitor & Keyword Research"])


@router.post("/analyze")
async def analyze_serp_competitors(
    payload: CompetitorResearchRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    rec = await competitor_engine.analyze_competitors(
        db=db,
        site=site,
        seed_keyword=payload.seed_keyword,
        country_code=payload.country_code,
        top_n=payload.top_n,
    )
    return {
        "id": rec.id,
        "site_id": rec.site_id,
        "seed_keyword": rec.seed_keyword,
        "search_intent": rec.search_intent,
        "avg_competitor_word_count": rec.avg_competitor_word_count,
        "top_competitors": rec.top_competitors,
        "content_gap_keywords": rec.content_gap_keywords,
        "recommended_heading_outline": rec.recommended_heading_outline,
        "created_at": rec.created_at.isoformat(),
    }


@router.get("/site/{site_id}")
def list_competitor_reports(site_id: int, db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = (
        db.query(CompetitorAnalysis)
        .filter(CompetitorAnalysis.site_id == site_id)
        .order_by(CompetitorAnalysis.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "seed_keyword": r.seed_keyword,
            "search_intent": r.search_intent,
            "avg_competitor_word_count": r.avg_competitor_word_count,
            "top_competitors": r.top_competitors,
            "content_gap_keywords": r.content_gap_keywords,
            "recommended_heading_outline": r.recommended_heading_outline,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/classify-intent")
def classify_keyword_intent(keyword: str) -> Dict[str, str]:
    return {
        "keyword": keyword,
        "search_intent": competitor_engine.classify_search_intent(keyword),
    }
