"""Engine 6: Daily Automated Cron Scheduler (06:00 GSC, 07:00 Health, 08:00 Competitors, 09:00 Action Plan & Push)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List
from zoneinfo import ZoneInfo
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.database import db_session_scope
from app.engines.competitor_research import competitor_engine
from app.engines.content_optimizer import content_optimizer
from app.engines.gsc_ga4_intelligence import ranking_intelligence
from app.engines.technical_auditor import technical_auditor
from app.models.action_queue import SEOAction
from app.models.site import Site
from app.scheduler.notifier import notification_dispatcher
from app.websocket_manager import ws_manager


class DailySEOCronScheduler:
    """Manages the 06:00, 07:00, 08:00, and 09:00 AM automated daily SEO pipeline."""

    def __init__(self) -> None:
        try:
            self.tz = ZoneInfo(settings.timezone)
        except Exception:
            self.tz = ZoneInfo("UTC")

        self.scheduler = AsyncIOScheduler(timezone=self.tz)
        self._daily_status: Dict[str, Dict[str, Any]] = {}
        self._status_date: str = ""
        self._reset_checklist_if_new_day()

    def _reset_checklist_if_new_day(self) -> None:
        today_str = datetime.now(self.tz).date().isoformat()
        if self._status_date != today_str:
            self._status_date = today_str
            self._daily_status = {
                "job_0600_gsc_traffic": {
                    "time": "06:00 AM",
                    "title": "Fetch 24h GSC Rankings, Traffic & Drop Diagnostics",
                    "status": "scheduled",
                    "last_run": None,
                    "summary": "",
                },
                "job_0700_site_health": {
                    "time": "07:00 AM",
                    "title": "Technical Health, Broken Links (404) & Indexing Audit",
                    "status": "scheduled",
                    "last_run": None,
                    "summary": "",
                },
                "job_0800_competitors": {
                    "time": "08:00 AM",
                    "title": "Scan Competitor Pages & Trending Keyword Gaps",
                    "status": "scheduled",
                    "last_run": None,
                    "summary": "",
                },
                "job_0900_action_plan": {
                    "time": "09:00 AM",
                    "title": "Prepare Daily SEO Action Plan, Stage Fixes & Push Notification",
                    "status": "scheduled",
                    "last_run": None,
                    "summary": "",
                },
            }

    def start(self) -> None:
        if self.scheduler.running:
            return

        self.scheduler.add_job(
            self.run_0600_gsc_report,
            CronTrigger(hour=6, minute=0, timezone=self.tz),
            id="job_0600_gsc_traffic",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.run_0700_health_check,
            CronTrigger(hour=7, minute=0, timezone=self.tz),
            id="job_0700_site_health",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.run_0800_competitor_scan,
            CronTrigger(hour=8, minute=0, timezone=self.tz),
            id="job_0800_competitors",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.run_0900_action_plan_and_notify,
            CronTrigger(hour=9, minute=0, timezone=self.tz),
            id="job_0900_action_plan",
            replace_existing=True,
        )
        self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def get_checklist_status(self) -> Dict[str, Any]:
        self._reset_checklist_if_new_day()
        jobs_info: List[Dict[str, Any]] = []
        for job_id, meta in self._daily_status.items():
            ap_job = self.scheduler.get_job(job_id) if self.scheduler.running else None
            next_run = ap_job.next_run_time.isoformat() if ap_job and ap_job.next_run_time else None
            jobs_info.append({"job_id": job_id, "next_run": next_run, **meta})
        return {
            "date": self._status_date,
            "timezone": str(self.tz),
            "scheduler_running": self.scheduler.running,
            "daily_tasks": jobs_info,
        }

    async def run_0600_gsc_report(self) -> Dict[str, Any]:
        self._reset_checklist_if_new_day()
        self._daily_status["job_0600_gsc_traffic"]["status"] = "running"
        total_kw = 0
        total_drops = 0

        with db_session_scope() as db:
            sites = db.query(Site).filter(Site.is_active.is_(True)).all()
            for site in sites:
                res = await ranking_intelligence.sync_and_diagnose(db, site, auto_stage_recovery=True)
                total_kw += res["keywords_tracked"]
                total_drops += res["drops_detected_count"]

        summary = f"Tracked {total_kw} keywords across active sites; {total_drops} ranking drops diagnosed."
        self._daily_status["job_0600_gsc_traffic"].update(
            {
                "status": "completed",
                "last_run": datetime.now(timezone.utc).isoformat(),
                "summary": summary,
            }
        )
        await ws_manager.broadcast_event("cron_status_updated", self.get_checklist_status())
        return {"job": "06:00_gsc", "summary": summary}

    async def run_0700_health_check(self) -> Dict[str, Any]:
        self._reset_checklist_if_new_day()
        self._daily_status["job_0700_site_health"]["status"] = "running"
        scores: List[str] = []

        with db_session_scope() as db:
            sites = db.query(Site).filter(Site.is_active.is_(True)).all()
            for site in sites:
                rep = await technical_auditor.run_full_audit(
                    db, site, max_pages=15, auto_stage_fixes=True
                )
                scores.append(f"{site.name}: {rep.health_score}/100 ({len(rep.broken_links)} 404s)")

        summary = " | ".join(scores) if scores else "No active sites registered yet."
        self._daily_status["job_0700_site_health"].update(
            {
                "status": "completed",
                "last_run": datetime.now(timezone.utc).isoformat(),
                "summary": summary,
            }
        )
        await ws_manager.broadcast_event("cron_status_updated", self.get_checklist_status())
        return {"job": "07:00_health", "summary": summary}

    async def run_0800_competitor_scan(self) -> Dict[str, Any]:
        self._reset_checklist_if_new_day()
        self._daily_status["job_0800_competitors"]["status"] = "running"
        gaps_found = 0

        with db_session_scope() as db:
            sites = db.query(Site).filter(Site.is_active.is_(True)).all()
            for site in sites:
                seed = (site.primary_keywords or [site.name])[0]
                comp = await competitor_engine.analyze_competitors(
                    db, site, seed_keyword=seed, country_code=site.target_country.lower(), top_n=6
                )
                gaps_found += len(comp.content_gap_keywords)

        summary = f"Scanned SERP competitors; discovered {gaps_found} high-opportunity content gap keywords."
        self._daily_status["job_0800_competitors"].update(
            {
                "status": "completed",
                "last_run": datetime.now(timezone.utc).isoformat(),
                "summary": summary,
            }
        )
        await ws_manager.broadcast_event("cron_status_updated", self.get_checklist_status())
        return {"job": "08:00_competitors", "summary": summary}

    async def run_0900_action_plan_and_notify(self) -> Dict[str, Any]:
        self._reset_checklist_if_new_day()
        self._daily_status["job_0900_action_plan"]["status"] = "running"

        with db_session_scope() as db:
            sites = db.query(Site).filter(Site.is_active.is_(True)).all()
            for site in sites:
                seed = (site.primary_keywords or [site.name])[0]
                await content_optimizer.generate_high_ctr_meta_ab(
                    db, site, page_url=site.url, target_keyword=seed, stage_update=True
                )

            pending_count = db.query(SEOAction).filter(SEOAction.status == "pending").count()
            applied_today = (
                db.query(SEOAction)
                .filter(SEOAction.status == "applied")
                .count()
            )
            avg_health = (
                round(sum(s.latest_health_score for s in sites) / len(sites), 1)
                if sites
                else 0.0
            )

            notif_title = f"Daily 09:00 AM SEO Summary (Avg Health: {avg_health}/100)"
            notif_body = (
                f"{len(sites)} active site(s) scanned | {pending_count} fixes ready for 1-click Approval | "
                f"{applied_today} actions live with instant Rollback backups."
            )
            delivery = await notification_dispatcher.dispatch_notification(
                db=db,
                title=notif_title,
                body=notif_body,
                extra_data={
                    "sites_count": len(sites),
                    "pending_approvals": pending_count,
                    "avg_health_score": avg_health,
                },
            )

        self._daily_status["job_0900_action_plan"].update(
            {
                "status": "completed",
                "last_run": datetime.now(timezone.utc).isoformat(),
                "summary": notif_body,
            }
        )
        await ws_manager.broadcast_event("cron_status_updated", self.get_checklist_status())
        return {"job": "09:00_action_plan", "summary": notif_body, "delivery": delivery}

    async def trigger_job_manually(self, job_id: str) -> Dict[str, Any]:
        dispatch_map = {
            "job_0600_gsc_traffic": self.run_0600_gsc_report,
            "job_0700_site_health": self.run_0700_health_check,
            "job_0800_competitors": self.run_0800_competitor_scan,
            "job_0900_action_plan": self.run_0900_action_plan_and_notify,
        }
        if job_id not in dispatch_map:
            raise LookupError(f"Unknown cron job_id: {job_id}")
        return await dispatch_map[job_id]()


daily_scheduler = DailySEOCronScheduler()
