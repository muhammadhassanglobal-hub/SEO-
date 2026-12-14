"""Routes for 06:00-09:00 AM Cron Checklist, Full LangGraph Agent Run, and PWA Push Subscriptions."""

from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agent.seo_langgraph import seo_agent_graph
from app.config import settings
from app.database import get_db
from app.models.push_subscription import PushSubscription
from app.models.site import Site
from app.scheduler.daily_cron import daily_scheduler
from app.scheduler.notifier import notification_dispatcher
from app.schemas.action_schema import PushSubscriptionCreateRequest

router = APIRouter(prefix="/api/scheduler", tags=["Daily Cron, LangGraph & Push"])


@router.get("/daily-checklist")
def get_daily_cron_checklist() -> Dict[str, Any]:
    return daily_scheduler.get_checklist_status()


@router.post("/trigger/{job_id}")
async def manual_trigger_cron_job(job_id: str) -> Dict[str, Any]:
    try:
        return await daily_scheduler.trigger_job_manually(job_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/autonomous-cycle/{site_id}")
async def run_full_autonomous_langgraph_cycle(
    site_id: int, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    state = await seo_agent_graph.run_autonomous_cycle(site_id=site_id)
    return dict(state)


@router.get("/push/vapid-public-key")
def get_vapid_public_key() -> Dict[str, str]:
    return {"public_key": settings.vapid_public_key}


@router.post("/push/subscribe")
def subscribe_pwa_push(
    payload: PushSubscriptionCreateRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    existing = (
        db.query(PushSubscription)
        .filter(PushSubscription.endpoint == payload.endpoint)
        .first()
    )
    p256dh = payload.keys.get("p256dh", "")
    auth = payload.keys.get("auth", "")
    if existing:
        existing.p256dh = p256dh
        existing.auth = auth
        existing.device_label = payload.device_label
    else:
        db.add(
            PushSubscription(
                endpoint=payload.endpoint,
                p256dh=p256dh,
                auth=auth,
                device_label=payload.device_label,
            )
        )
    db.commit()
    return {"subscribed": True, "device_label": payload.device_label}


@router.post("/push/test")
async def send_test_notification(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return await notification_dispatcher.dispatch_notification(
        db=db,
        title="Autonomous SEO AI Agent Active",
        body="Live WebSocket + Android/Desktop Push channel verified.",
    )
