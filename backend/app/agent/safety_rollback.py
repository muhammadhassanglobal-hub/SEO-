"""Safety Gate & Write-Ahead Backup Snapshot Vault (Auto-Pilot Mode vs Approval Mode + 1-Click Undo)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.connectors.base_connector import get_cms_connector
from app.models.action_queue import SEOAction
from app.models.backup_snapshot import BackupSnapshot
from app.models.site import Site
from app.websocket_manager import ws_manager


class SafetyRollbackVault:
    """Enforces pre-mutation snapshots, Approval Mode gating, Auto-Pilot publishing, and 1-click Rollback."""

    @staticmethod
    def _compute_checksum(state_payload: Dict[str, Any]) -> str:
        canonical = json.dumps(state_payload, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    async def stage_or_execute_action(
        self,
        db: Session,
        site: Site,
        action_type: str,
        target_url: str,
        title: str,
        payload_after: Dict[str, Any],
        reasoning: str = "",
        priority: str = "high",
        cms_resource_type: str = "page",
        cms_resource_id: Optional[str] = None,
    ) -> SEOAction:
        """Queues action in Approval Mode, or creates backup snapshot & publishes in Auto-Pilot Mode."""
        connector = get_cms_connector(site)
        try:
            state_before = await connector.fetch_resource_state(
                target_url=target_url,
                resource_type=cms_resource_type,
                resource_id=cms_resource_id,
            )
        except Exception as exc:
            state_before = {"capture_warning": str(exc), "target_url": target_url}

        action = SEOAction(
            site_id=site.id,
            action_type=action_type,
            target_url=target_url,
            cms_resource_type=cms_resource_type,
            cms_resource_id=cms_resource_id or state_before.get("resource_id"),
            title=title,
            reasoning=reasoning,
            priority=priority,
            payload_before=state_before,
            payload_after=payload_after,
            status="pending",
            execution_mode=site.execution_mode,
        )
        db.add(action)
        db.commit()
        db.refresh(action)

        if site.execution_mode.lower() == "autopilot":
            await ws_manager.broadcast_log(
                module="safety_vault",
                site_id=site.id,
                message=f"[AUTO-PILOT] Creating backup snapshot & executing '{title}' on {target_url}",
            )
            return await self.execute_action_with_backup(db, site, action)

        await ws_manager.broadcast_log(
            module="safety_vault",
            site_id=site.id,
            message=f"[APPROVAL MODE] Staged '{title}' (#{action.id}) awaiting 1-click user approval.",
        )
        return action

    async def execute_action_with_backup(
        self, db: Session, site: Site, action: SEOAction
    ) -> SEOAction:
        """Commits immutable write-ahead BackupSnapshot first, then applies change via CMS connector."""
        connector = get_cms_connector(site)

        # Refresh live state right before mutation to ensure exact rollback fidelity
        try:
            fresh_before = await connector.fetch_resource_state(
                target_url=action.target_url,
                resource_type=action.cms_resource_type,
                resource_id=action.cms_resource_id,
            )
        except Exception:
            fresh_before = action.payload_before or {}

        snapshot = BackupSnapshot(
            site_id=site.id,
            action_id=action.id,
            cms_type=site.cms_type,
            target_url=action.target_url,
            cms_resource_type=action.cms_resource_type,
            cms_resource_id=action.cms_resource_id or fresh_before.get("resource_id"),
            state_before=fresh_before,
            state_after=action.payload_after,
            checksum_sha256=self._compute_checksum(fresh_before),
            is_rolled_back=False,
        )
        db.add(snapshot)
        db.commit()
        db.refresh(snapshot)

        action.snapshot_id = snapshot.id
        action.payload_before = fresh_before

        try:
            result = await connector.apply_action(
                action_type=action.action_type,
                target_url=action.target_url,
                payload=action.payload_after,
                resource_type=action.cms_resource_type,
                resource_id=action.cms_resource_id,
            )
            action.status = "applied"
            action.executed_at = datetime.now(timezone.utc)
            action.error_message = None
            if result.get("resource_id"):
                action.cms_resource_id = str(result["resource_id"])
            db.commit()
            db.refresh(action)

            await ws_manager.broadcast_log(
                module="safety_vault",
                site_id=site.id,
                level="SUCCESS",
                message=f"Applied SEO action #{action.id} ('{action.title}') with Backup Snapshot #{snapshot.id}.",
                data={"action_id": action.id, "snapshot_id": snapshot.id},
            )
            return action
        except Exception as exc:
            action.status = "failed"
            action.error_message = str(exc)
            db.commit()
            db.refresh(action)

            await ws_manager.broadcast_log(
                module="safety_vault",
                site_id=site.id,
                level="ERROR",
                message=f"Execution failed for action #{action.id}: {exc}",
            )
            return action

    async def approve_action(self, db: Session, action_id: int) -> SEOAction:
        action = db.query(SEOAction).filter(SEOAction.id == action_id).first()
        if not action:
            raise LookupError(f"SEOAction #{action_id} not found.")
        if action.status == "applied":
            return action
        site = db.query(Site).filter(Site.id == action.site_id).first()
        if not site:
            raise LookupError(f"Site #{action.site_id} not found.")

        action.status = "approved"
        db.commit()
        return await self.execute_action_with_backup(db, site, action)

    async def reject_action(self, db: Session, action_id: int) -> SEOAction:
        action = db.query(SEOAction).filter(SEOAction.id == action_id).first()
        if not action:
            raise LookupError(f"SEOAction #{action_id} not found.")
        action.status = "rejected"
        db.commit()
        db.refresh(action)
        await ws_manager.broadcast_log(
            module="safety_vault",
            site_id=action.site_id,
            level="WARN",
            message=f"Rejected SEO action #{action.id} ('{action.title}').",
        )
        return action

    async def rollback_snapshot(self, db: Session, snapshot_id: int) -> BackupSnapshot:
        """1-Click Undo: Restores exact pre-change payload on the target CMS."""
        snapshot = db.query(BackupSnapshot).filter(BackupSnapshot.id == snapshot_id).first()
        if not snapshot:
            raise LookupError(f"BackupSnapshot #{snapshot_id} not found.")
        if snapshot.is_rolled_back:
            return snapshot

        site = db.query(Site).filter(Site.id == snapshot.site_id).first()
        if not site:
            raise LookupError(f"Site #{snapshot.site_id} not found.")

        connector = get_cms_connector(site)
        await connector.restore_snapshot(
            target_url=snapshot.target_url,
            state_before=snapshot.state_before,
            resource_type=snapshot.cms_resource_type,
            resource_id=snapshot.cms_resource_id,
        )

        snapshot.is_rolled_back = True
        snapshot.rolled_back_at = datetime.now(timezone.utc)

        linked_action = db.query(SEOAction).filter(SEOAction.id == snapshot.action_id).first()
        if linked_action:
            linked_action.status = "rolled_back"

        db.commit()
        db.refresh(snapshot)

        await ws_manager.broadcast_log(
            module="safety_vault",
            site_id=site.id,
            level="WARN",
            message=f"1-Click Rollback complete for Snapshot #{snapshot.id} on {snapshot.target_url}.",
        )
        return snapshot


safety_vault = SafetyRollbackVault()
