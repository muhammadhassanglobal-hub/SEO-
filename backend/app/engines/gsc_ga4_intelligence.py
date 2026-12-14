"""Engine 2: Live GSC & GA4 Ranking Intelligence + Automated Ranking Drop Root-Cause & Recovery Engine."""

from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.agent.llm_router import llm_router
from app.agent.safety_rollback import safety_vault
from app.config import settings
from app.models.keyword_ranking import KeywordRanking
from app.models.site import Site
from app.websocket_manager import ws_manager


class RankingIntelligenceEngine:
    """Monitors Google Search Console & GA4 telemetry, detects ranking drops, and queues recovery actions."""

    def _fetch_gsc_comparative_rows(self, property_uri: str) -> List[Dict[str, Any]]:
        """Queries GSC Search Analytics API comparing recent 7 days vs prior 7 days."""
        creds_path = settings.google_service_account_json.strip()
        if not creds_path or not os.path.exists(creds_path):
            raise FileNotFoundError("GOOGLE_SERVICE_ACCOUNT_JSON file not configured.")

        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        scopes = ["https://www.googleapis.com/auth/webmasters.readonly"]
        credentials = service_account.Credentials.from_service_account_file(creds_path, scopes=scopes)
        service = build("searchconsole", "v1", credentials=credentials, cache_discovery=False)

        today = date.today()
        cur_end = today - timedelta(days=2)
        cur_start = cur_end - timedelta(days=6)
        prev_end = cur_start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=6)

        cur_resp = (
            service.searchanalytics()
            .query(
                siteUrl=property_uri,
                body={
                    "startDate": cur_start.isoformat(),
                    "endDate": cur_end.isoformat(),
                    "dimensions": ["query", "page"],
                    "rowLimit": 50,
                },
            )
            .execute()
        )
        prev_resp = (
            service.searchanalytics()
            .query(
                siteUrl=property_uri,
                body={
                    "startDate": prev_start.isoformat(),
                    "endDate": prev_end.isoformat(),
                    "dimensions": ["query", "page"],
                    "rowLimit": 50,
                },
            )
            .execute()
        )

        prev_map: Dict[tuple[str, str], Dict[str, Any]] = {}
        for row in prev_resp.get("rows", []):
            keys = row.get("keys", ["", ""])
            prev_map[(keys[0], keys[1])] = row

        merged: List[Dict[str, Any]] = []
        for row in cur_resp.get("rows", []):
            keys = row.get("keys", ["", ""])
            kw, page_url = keys[0], keys[1]
            prev = prev_map.get((kw, page_url), {})
            cur_pos = round(float(row.get("position", 50.0)), 2)
            prev_pos = round(float(prev.get("position", cur_pos)), 2)
            merged.append(
                {
                    "keyword": kw,
                    "page_url": page_url,
                    "impressions": int(row.get("impressions", 0)),
                    "clicks": int(row.get("clicks", 0)),
                    "ctr": round(float(row.get("ctr", 0.0)) * 100.0, 2),
                    "current_position": cur_pos,
                    "previous_position": prev_pos,
                    "position_delta": round(prev_pos - cur_pos, 2),  # Negative means ranking dropped
                }
            )
        return merged

    def _fetch_ga4_page_engagement(self, ga4_property_id: str) -> Dict[str, Dict[str, float]]:
        """Fetches page-level sessions and engagement rate from Google Analytics Data API v1beta."""
        creds_path = settings.google_service_account_json.strip()
        if not creds_path or not os.path.exists(creds_path) or not ga4_property_id:
            return {}

        from google.analytics.data_v1beta import BetaAnalyticsDataClient
        from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, RunReportRequest
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_file(creds_path)
        client = BetaAnalyticsDataClient(credentials=credentials)
        request = RunReportRequest(
            property=f"properties/{ga4_property_id.replace('properties/', '')}",
            dimensions=[Dimension(name="pagePath")],
            metrics=[Metric(name="sessions"), Metric(name="engagementRate")],
            date_ranges=[DateRange(start_date="7daysAgo", end_date="today")],
        )
        response = client.run_report(request)
        metrics_by_path: Dict[str, Dict[str, float]] = {}
        for row in response.rows:
            path = row.dimension_values[0].value
            metrics_by_path[path] = {
                "sessions": int(float(row.metric_values[0].value or 0)),
                "engagement_rate": round(float(row.metric_values[1].value or 0.0) * 100.0, 2),
            }
        return metrics_by_path

    async def sync_and_diagnose(
        self, db: Session, site: Site, auto_stage_recovery: bool = True
    ) -> Dict[str, Any]:
        await ws_manager.broadcast_log(
            module="gsc_ga4_intelligence",
            site_id=site.id,
            message=f"Syncing GSC & GA4 ranking intelligence for {site.name}...",
        )

        data_source = "live_gsc_api"
        try:
            if not site.gsc_property_uri:
                raise ValueError("site.gsc_property_uri is not configured yet.")
            gsc_rows = self._fetch_gsc_comparative_rows(site.gsc_property_uri)
        except Exception as exc:
            data_source = "seed_keyword_baseline"
            await ws_manager.broadcast_log(
                module="gsc_ga4_intelligence",
                site_id=site.id,
                level="WARN",
                message=f"GSC live API unavailable ({exc}); evaluating tracked seed keywords baseline.",
            )
            seeds = site.primary_keywords or [f"{site.name} official", f"best {site.business_type}"]
            gsc_rows = [
                {
                    "keyword": kw,
                    "page_url": site.url,
                    "impressions": 0,
                    "clicks": 0,
                    "ctr": 0.0,
                    "current_position": 0.0,
                    "previous_position": 0.0,
                    "position_delta": 0.0,
                }
                for kw in seeds
            ]

        try:
            ga4_map = self._fetch_ga4_page_engagement(site.ga4_property_id or "")
        except Exception:
            ga4_map = {}

        saved_records: List[KeywordRanking] = []
        drops_detected: List[Dict[str, Any]] = []

        for row in gsc_rows:
            from urllib.parse import urlparse

            path = urlparse(row["page_url"]).path or "/"
            ga_stats = ga4_map.get(path, {"sessions": 0, "engagement_rate": 0.0})

            # Position delta < -1.5 means position worsened by more than 1.5 spots (e.g. #4 -> #8 => -4.0)
            is_drop = row["position_delta"] <= -1.5 or (
                row["impressions"] >= 100 and row["ctr"] < 1.5 and row["current_position"] <= 12.0
            )
            root_cause = None
            fix_plan: Dict[str, Any] = {}

            if is_drop:
                diagnosis = await self._diagnose_drop(site, row, ga_stats)
                root_cause = diagnosis["root_cause"]
                fix_plan = diagnosis["recommended_fix"]

                if auto_stage_recovery and fix_plan.get("meta_title"):
                    await safety_vault.stage_or_execute_action(
                        db=db,
                        site=site,
                        action_type="update_meta",
                        target_url=row["page_url"],
                        title=f"Ranking Drop Recovery Meta Refresh: '{row['keyword']}'",
                        payload_after={
                            "meta_title": fix_plan["meta_title"],
                            "meta_description": fix_plan["meta_description"],
                        },
                        reasoning=root_cause,
                        priority="critical",
                    )

                drops_detected.append(
                    {
                        "keyword": row["keyword"],
                        "page_url": row["page_url"],
                        "previous_position": row["previous_position"],
                        "current_position": row["current_position"],
                        "position_delta": row["position_delta"],
                        "root_cause": root_cause,
                        "recommended_fix": fix_plan,
                    }
                )

            rec = KeywordRanking(
                site_id=site.id,
                keyword=row["keyword"],
                page_url=row["page_url"],
                impressions=row["impressions"],
                clicks=row["clicks"],
                ctr=row["ctr"],
                current_position=row["current_position"],
                previous_position=row["previous_position"],
                position_delta=row["position_delta"],
                ga4_sessions=int(ga_stats["sessions"]),
                ga4_engagement_rate=float(ga_stats["engagement_rate"]),
                is_dropping=is_drop,
                drop_root_cause=root_cause,
                recommended_fix=fix_plan,
            )
            db.add(rec)
            saved_records.append(rec)

        db.commit()
        return {
            "site_id": site.id,
            "data_source": data_source,
            "keywords_tracked": len(saved_records),
            "drops_detected_count": len(drops_detected),
            "drops": drops_detected,
        }

    async def _diagnose_drop(
        self, site: Site, row: Dict[str, Any], ga_stats: Dict[str, float]
    ) -> Dict[str, Any]:
        kw = row["keyword"]
        fallback_diag = {
            "root_cause": (
                f"SERP CTR ({row['ctr']}%) and position shifted from #{row['previous_position']} "
                f"to #{row['current_position']}. Fresh title hook, updated year/value proposition, "
                f"and semantic FAQ entities are needed to reclaim click share."
            ),
            "recommended_fix": {
                "meta_title": f"{kw.title()} - Complete Updated Guide | {site.name}"[:60],
                "meta_description": (
                    f"Looking for {kw}? Discover expert-verified insights, pricing, and "
                    f"actionable solutions at {site.name}. Updated today."
                )[:155],
                "content_additions": [
                    f"Add comparison table targeting '{kw}'",
                    "Refresh statistics and add 3 FAQ schema questions",
                    "Add 2 contextual internal links from high-authority pages",
                ],
            },
        }

        prompt = (
            f"Analyze this Google Search Console ranking drop for {site.name} ({site.url}):\n"
            f"- Keyword: {kw}\n"
            f"- URL: {row['page_url']}\n"
            f"- Position changed from {row['previous_position']} to {row['current_position']}\n"
            f"- Impressions: {row['impressions']}, Clicks: {row['clicks']}, CTR: {row['ctr']}%\n"
            f"- GA4 Engagement Rate: {ga_stats.get('engagement_rate', 0)}%\n\n"
            "Return JSON with keys: 'root_cause' (string) and 'recommended_fix' "
            "({'meta_title': <=60 chars, 'meta_description': <=155 chars, 'content_additions': [strings]})."
        )
        res = await llm_router.generate_json(user_prompt=prompt, fallback_json=fallback_diag)
        return res["data"]


ranking_intelligence = RankingIntelligenceEngine()
