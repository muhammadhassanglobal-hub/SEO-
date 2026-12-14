"""Routes for Site Onboarding, Universal CMS Auto-Detection, Safety Mode Toggle, and Live LLM Switching."""

from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agent.llm_router import llm_router
from app.connectors.cms_detector import detect_website_cms
from app.database import get_db
from app.models.site import Site
from app.schemas.site_schema import (
    LLMProviderSwitchRequest,
    SiteCreateRequest,
    SiteCredentialsUpdateRequest,
    SiteModeUpdateRequest,
    SiteResponse,
)
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/sites", tags=["Sites & LLM Switcher"])


@router.get("", response_model=List[SiteResponse])
def list_sites(db: Session = Depends(get_db)) -> List[Site]:
    return db.query(Site).order_by(Site.created_at.desc()).all()


@router.post("/detect-cms")
async def probe_cms(url: str) -> Dict[str, Any]:
    return await detect_website_cms(url)


@router.post("", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
async def register_site(payload: SiteCreateRequest, db: Session = Depends(get_db)) -> Site:
    clean_url = str(payload.url).rstrip("/")
    existing = db.query(Site).filter(Site.url == clean_url).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Site '{clean_url}' is already registered.")

    if payload.cms_type:
        cms_type = payload.cms_type.lower().strip()
        confidence = 1.0
    else:
        detection = await detect_website_cms(clean_url)
        cms_type = detection["cms_type"]
        confidence = detection["confidence"]

    site = Site(
        name=payload.name.strip(),
        url=clean_url,
        cms_type=cms_type,
        cms_confidence=confidence,
        execution_mode=payload.execution_mode,
        cms_credentials=payload.cms_credentials,
        gsc_property_uri=payload.gsc_property_uri,
        ga4_property_id=payload.ga4_property_id,
        business_type=payload.business_type,
        target_country=payload.target_country.upper(),
        target_language=payload.target_language.lower(),
        primary_keywords=payload.primary_keywords,
    )
    db.add(site)
    db.commit()
    db.refresh(site)

    await ws_manager.broadcast_log(
        module="sites_api",
        site_id=site.id,
        level="SUCCESS",
        message=(
            f"Registered '{site.name}' ({site.url}) | Auto-detected CMS: {site.cms_type} "
            f"| Safety Mode: {site.execution_mode.upper()}"
        ),
    )
    return site


@router.patch("/{site_id}/mode", response_model=SiteResponse)
async def toggle_execution_mode(
    site_id: int, payload: SiteModeUpdateRequest, db: Session = Depends(get_db)
) -> Site:
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    site.execution_mode = payload.execution_mode
    db.commit()
    db.refresh(site)

    await ws_manager.broadcast_log(
        module="sites_api",
        site_id=site.id,
        level="WARN" if payload.execution_mode == "autopilot" else "INFO",
        message=f"Switched '{site.name}' safety mode to {site.execution_mode.upper()}.",
    )
    return site


@router.patch("/{site_id}/credentials", response_model=SiteResponse)
def update_site_credentials(
    site_id: int, payload: SiteCredentialsUpdateRequest, db: Session = Depends(get_db)
) -> Site:
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    site.cms_credentials = payload.cms_credentials
    if payload.gsc_property_uri is not None:
        site.gsc_property_uri = payload.gsc_property_uri
    if payload.ga4_property_id is not None:
        site.ga4_property_id = payload.ga4_property_id
    if payload.primary_keywords is not None:
        site.primary_keywords = payload.primary_keywords

    db.commit()
    db.refresh(site)
    return site


@router.delete("/{site_id}")
def delete_site(site_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")
    db.delete(site)
    db.commit()
    return {"deleted": True, "site_id": site_id}


@router.get("/llm/config")
def get_llm_provider_config() -> Dict[str, Any]:
    return llm_router.get_active_config()


@router.post("/llm/switch")
async def switch_llm_provider(payload: LLMProviderSwitchRequest) -> Dict[str, Any]:
    updated = llm_router.switch_provider(
        provider=payload.provider,
        model=payload.model,
        api_key=payload.api_key,
        fallback_provider=payload.fallback_provider,
        persist_to_env=payload.persist_to_env,
    )
    await ws_manager.broadcast_log(
        module="llm_router",
        level="INFO",
        message=f"Active AI LLM Provider switched to '{payload.provider.upper()}' (fallback: {updated['fallback_provider']}).",
    )
    return updated
