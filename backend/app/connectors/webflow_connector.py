"""Webflow Data API v2 Connector (Page SEO Meta, OpenGraph, CMS Items, and Head JSON-LD)."""

from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import urlparse
import httpx

from app.config import settings
from app.connectors.base_connector import BaseCMSConnector


class WebflowConnector(BaseCMSConnector):
    """Mutates and rolls back Webflow Page SEO & CMS items via Webflow Data API v2."""

    API_BASE = "https://api.webflow.com/v2"

    def _headers(self) -> Dict[str, str]:
        token = self.credentials.get("api_token")
        if not token:
            raise ValueError(
                "Webflow credentials missing: provide 'api_token' and 'site_id' in site.cms_credentials."
            )
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": settings.crawler_user_agent,
        }

    async def _resolve_page_id(self, client: httpx.AsyncClient, target_url: str) -> str:
        wf_site_id = self.credentials.get("webflow_site_id") or self.credentials.get("site_id")
        if not wf_site_id:
            raise ValueError("Webflow 'webflow_site_id' is required in site.cms_credentials.")

        slug = urlparse(target_url).path.strip("/")
        resp = await client.get(f"{self.API_BASE}/sites/{wf_site_id}/pages")
        resp.raise_for_status()
        pages = resp.json().get("pages", [])
        for page in pages:
            page_slug = (page.get("slug") or "").strip("/")
            if page_slug == slug or (not slug and page.get("slug") in (None, "", "index", "home")):
                return str(page["id"])
        if pages:
            return str(pages[0]["id"])
        raise LookupError(f"No Webflow page matched URL: {target_url}")

    async def fetch_resource_state(
        self,
        target_url: str,
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self.credentials.get("api_token"):
            async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as pub_client:
                resp = await pub_client.get(target_url)
                return {
                    "mode": "public_readonly",
                    "target_url": target_url,
                    "status_code": resp.status_code,
                }

        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            page_id = resource_id or await self._resolve_page_id(client, target_url)
            resp = await client.get(f"{self.API_BASE}/pages/{page_id}")
            resp.raise_for_status()
            data = resp.json()
            return {
                "resource_type": "page",
                "resource_id": str(page_id),
                "title": data.get("title", ""),
                "seo": data.get("seo", {}),
                "openGraph": data.get("openGraph", {}),
            }

    async def apply_action(
        self,
        action_type: str,
        target_url: str,
        payload: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            if action_type == "update_meta":
                page_id = resource_id or await self._resolve_page_id(client, target_url)
                patch_body = {
                    "seo": {
                        "title": payload.get("meta_title", ""),
                        "description": payload.get("meta_description", ""),
                    },
                    "openGraph": {
                        "title": payload.get("meta_title", ""),
                        "description": payload.get("meta_description", ""),
                    },
                }
                resp = await client.put(f"{self.API_BASE}/pages/{page_id}", json=patch_body)
                resp.raise_for_status()
                return {"status": "applied", "cms": "webflow", "resource_id": str(page_id)}

            if action_type == "update_content" and self.credentials.get("collection_id") and resource_id:
                col_id = self.credentials["collection_id"]
                resp = await client.patch(
                    f"{self.API_BASE}/collections/{col_id}/items/{resource_id}",
                    json={
                        "fieldData": {
                            "name": payload.get("title"),
                            "post-body": payload.get("content_html"),
                        }
                    },
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "webflow", "resource_id": str(resource_id)}

            raise ValueError(f"Action '{action_type}' requires Webflow page meta or collection item target.")

    async def restore_snapshot(
        self,
        target_url: str,
        state_before: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        page_id = state_before.get("resource_id") or resource_id
        if not page_id:
            raise ValueError("Cannot restore Webflow snapshot without page resource_id.")

        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            resp = await client.put(
                f"{self.API_BASE}/pages/{page_id}",
                json={
                    "title": state_before.get("title", ""),
                    "seo": state_before.get("seo", {}),
                    "openGraph": state_before.get("openGraph", {}),
                },
            )
            resp.raise_for_status()
            return {"status": "rolled_back", "cms": "webflow", "resource_id": str(page_id)}
