"""Routes for Full Technical SEO Audits and JSON-LD Schema Markup Generation/Injection."""

from __future__ import annotations

from typing import Any, Dict, List
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException
import httpx
from sqlalchemy.orm import Session

from app.agent.safety_rollback import safety_vault
from app.config import settings
from app.database import get_db
from app.engines.schema_generator import schema_generator
from app.engines.technical_auditor import technical_auditor
from app.models.audit_report import AuditReport
from app.models.site import Site
from app.schemas.audit_schema import (
    AuditReportResponse,
    AuditTriggerRequest,
    SchemaGenerateRequest,
)

router = APIRouter(prefix="/api/audit", tags=["Technical SEO & Schema"])


@router.post("/run", response_model=AuditReportResponse)
async def trigger_technical_audit(
    payload: AuditTriggerRequest, db: Session = Depends(get_db)
) -> AuditReport:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    return await technical_auditor.run_full_audit(
        db=db,
        site=site,
        max_pages=payload.max_pages,
        use_headless_browser=payload.use_headless_browser,
        auto_stage_fixes=payload.auto_stage_fixes,
    )


@router.get("/site/{site_id}", response_model=List[AuditReportResponse])
def list_site_audits(site_id: int, db: Session = Depends(get_db)) -> List[AuditReport]:
    return (
        db.query(AuditReport)
        .filter(AuditReport.site_id == site_id)
        .order_by(AuditReport.created_at.desc())
        .limit(15)
        .all()
    )


@router.post("/schema/generate")
async def generate_and_stage_schema(
    payload: SchemaGenerateRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    site = db.query(Site).filter(Site.id == payload.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found.")

    soup = None
    page_title = site.name
    page_desc = f"Official page on {site.name}"
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, follow_redirects=True) as client:
            resp = await client.get(payload.page_url)
            if resp.status_code < 400:
                soup = BeautifulSoup(resp.text, "lxml")
                if soup.title and soup.title.string:
                    page_title = soup.title.string.strip()
                m_desc = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "description"})
                if m_desc and m_desc.get("content"):
                    page_desc = str(m_desc["content"]).strip()
    except Exception:
        pass

    schema_pack = schema_generator.generate_for_page(
        site=site,
        page_url=payload.page_url,
        page_title=page_title,
        page_description=page_desc,
        schema_type=payload.schema_type,
        html_soup=soup,
        extra_attributes=payload.extra_attributes,
    )

    if payload.stage_injection:
        action = await safety_vault.stage_or_execute_action(
            db=db,
            site=site,
            action_type="inject_schema",
            target_url=payload.page_url,
            title=f"Inject {schema_pack['schema_type']} JSON-LD Schema",
            payload_after={"schema_json_ld": schema_pack["json_ld"]},
            reasoning=f"Generated {schema_pack['schema_type']} structured data markup.",
        )
        schema_pack["staged_action_id"] = action.id
        schema_pack["action_status"] = action.status

    return schema_pack
