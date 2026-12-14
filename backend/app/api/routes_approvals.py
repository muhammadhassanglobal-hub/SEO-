"""Routes for 1-Click Approval, Rejection, Backup Snapshots, and 1-Click Undo / Rollback."""

from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agent.safety_rollback import safety_vault
from app.database import get_db
from app.models.action_queue import SEOAction
from app.models.backup_snapshot import BackupSnapshot
from app.schemas.action_schema import BackupSnapshotResponse, SEOActionResponse

router = APIRouter(prefix="/api/approvals", tags=["Approval Queue & 1-Click Rollback"])


@router.get("/actions", response_model=List[SEOActionResponse])
def list_actions(
    site_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
) -> List[SEOAction]:
    query = db.query(SEOAction)
    if site_id is not None:
        query = query.filter(SEOAction.site_id == site_id)
    if status:
        query = query.filter(SEOAction.status == status)
    return query.order_by(SEOAction.created_at.desc()).limit(100).all()


@router.post("/actions/{action_id}/approve", response_model=SEOActionResponse)
async def approve_seo_action(action_id: int, db: Session = Depends(get_db)) -> SEOAction:
    try:
        return await safety_vault.approve_action(db, action_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/actions/{action_id}/reject", response_model=SEOActionResponse)
async def reject_seo_action(action_id: int, db: Session = Depends(get_db)) -> SEOAction:
    try:
        return await safety_vault.reject_action(db, action_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/snapshots", response_model=List[BackupSnapshotResponse])
def list_backup_snapshots(
    site_id: Optional[int] = None, db: Session = Depends(get_db)
) -> List[BackupSnapshot]:
    query = db.query(BackupSnapshot)
    if site_id is not None:
        query = query.filter(BackupSnapshot.site_id == site_id)
    return query.order_by(BackupSnapshot.created_at.desc()).limit(100).all()


@router.post("/snapshots/{snapshot_id}/rollback", response_model=BackupSnapshotResponse)
async def rollback_cms_snapshot(
    snapshot_id: int, db: Session = Depends(get_db)
) -> BackupSnapshot:
    try:
        return await safety_vault.rollback_snapshot(db, snapshot_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rollback failed: {exc}") from exc
