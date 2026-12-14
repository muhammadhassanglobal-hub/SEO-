"""WordPress REST API Connector (Posts, Pages, Media Alt Tags, Yoast/RankMath Meta, Schema, Redirects)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse
import httpx

from app.config import settings
from app.connectors.base_connector import BaseCMSConnector


class WordPressConnector(BaseCMSConnector):
    """Mutates and rolls back WordPress SEO state via WP REST API + Application Passwords."""

    def _base_api(self) -> str:
        api_base = self.credentials.get("wp_api_url") or f"{self.site.url.rstrip('/')}/wp-json"
        return api_base.rstrip("/")

    def _auth(self) -> Optional[tuple[str, str]]:
        username = self.credentials.get("username")
        app_password = self.credentials.get("app_password")
        if username and app_password:
            return (str(username), str(app_password))
        return None

    def _require_credentials(self) -> tuple[str, str]:
        auth = self._auth()
        if not auth:
            raise ValueError(
                "WordPress credentials missing: provide 'username' and 'app_password' in site.cms_credentials."
            )
        return auth

    @staticmethod
    def _endpoint_for_type(resource_type: str) -> str:
        mapping = {
            "post": "wp/v2/posts",
            "article": "wp/v2/posts",
            "page": "wp/v2/pages",
            "media": "wp/v2/media",
            "product": "wc/v3/products",
        }
        return mapping.get(resource_type.lower(), "wp/v2/pages")

    async def _resolve_resource_by_slug(
        self, client: httpx.AsyncClient, target_url: str
    ) -> tuple[str, str, Dict[str, Any]]:
        parsed = urlparse(target_url)
        slug = parsed.path.strip("/").split("/")[-1] if parsed.path.strip("/") else ""
        for r_type, ep in (("page", "wp/v2/pages"), ("post", "wp/v2/posts")):
            params = {"slug": slug} if slug else {"per_page": 1}
            resp = await client.get(f"{self._base_api()}/{ep}", params=params)
            if resp.status_code == 200:
                items = resp.json()
                if isinstance(items, list) and items:
                    item = items[0]
                    return r_type, str(item["id"]), item
        raise LookupError(f"Could not resolve WordPress post/page for URL: {target_url}")

    async def fetch_resource_state(
        self,
        target_url: str,
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        auth = self._auth()
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            auth=auth,
            headers={"User-Agent": settings.crawler_user_agent},
        ) as client:
            if not auth:
                # Read-only public fallback when credentials are not yet configured
                resp = await client.get(target_url)
                return {
                    "mode": "public_readonly",
                    "target_url": target_url,
                    "status_code": resp.status_code,
                    "html_excerpt": resp.text[:4000],
                }

            if resource_id:
                ep = self._endpoint_for_type(resource_type)
                resp = await client.get(
                    f"{self._base_api()}/{ep}/{resource_id}", params={"context": "edit"}
                )
                resp.raise_for_status()
                data = resp.json()
                resolved_type = resource_type
                resolved_id = str(resource_id)
            else:
                resolved_type, resolved_id, data = await self._resolve_resource_by_slug(
                    client, target_url
                )

            title_val = data.get("title", {})
            content_val = data.get("content", {})
            return {
                "resource_type": resolved_type,
                "resource_id": resolved_id,
                "title": title_val.get("raw") or title_val.get("rendered", "") if isinstance(title_val, dict) else str(title_val),
                "content": content_val.get("raw") or content_val.get("rendered", "") if isinstance(content_val, dict) else str(content_val),
                "alt_text": data.get("alt_text", ""),
                "meta": data.get("meta", {}) if isinstance(data.get("meta"), dict) else {},
            }

    async def apply_action(
        self,
        action_type: str,
        target_url: str,
        payload: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        auth = self._require_credentials()
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            auth=auth,
            headers={"User-Agent": settings.crawler_user_agent},
        ) as client:
            if action_type == "create_new_post":
                post_body = {
                    "title": payload["title"],
                    "content": payload["content_html"],
                    "status": payload.get("publish_status", "publish"),
                    "meta": {
                        "_yoast_wpseo_title": payload.get("meta_title", payload["title"]),
                        "_yoast_wpseo_metadesc": payload.get("meta_description", ""),
                        "rank_math_title": payload.get("meta_title", payload["title"]),
                        "rank_math_description": payload.get("meta_description", ""),
                    },
                }
                resp = await client.post(f"{self._base_api()}/wp/v2/posts", json=post_body)
                resp.raise_for_status()
                created = resp.json()
                return {"status": "applied", "cms": "wordpress", "resource_id": str(created["id"]), "link": created.get("link")}

            if action_type == "create_redirect":
                redirect_body = {
                    "url": payload["source_path"],
                    "match_data": {"source": {"flag_query": "pass"}},
                    "action_code": int(payload.get("status_code", 301)),
                    "action_type": "url",
                    "action_data": {"url": payload["target_url"]},
                    "match_type": "url",
                    "group_id": int(payload.get("group_id", 1)),
                }
                resp = await client.post(
                    f"{self._base_api()}/redirection/v1/redirect", json=redirect_body
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "wordpress", "redirect": resp.json()}

            if not resource_id:
                resource_type, resource_id, current_obj = await self._resolve_resource_by_slug(
                    client, target_url
                )
            else:
                ep_lookup = self._endpoint_for_type(resource_type)
                r_curr = await client.get(
                    f"{self._base_api()}/{ep_lookup}/{resource_id}", params={"context": "edit"}
                )
                r_curr.raise_for_status()
                current_obj = r_curr.json()

            ep = self._endpoint_for_type(resource_type)
            update_body: Dict[str, Any] = {}

            if action_type == "update_meta":
                meta_title = payload.get("meta_title", "")
                meta_desc = payload.get("meta_description", "")
                update_body["meta"] = {
                    "_yoast_wpseo_title": meta_title,
                    "_yoast_wpseo_metadesc": meta_desc,
                    "rank_math_title": meta_title,
                    "rank_math_description": meta_desc,
                }
                if payload.get("update_post_title") and meta_title:
                    update_body["title"] = meta_title

            elif action_type == "fix_alt_text":
                update_body["alt_text"] = payload["alt_text"]

            elif action_type == "inject_schema":
                schema_json = json.dumps(payload["schema_json_ld"], ensure_ascii=False, indent=2)
                script_block = (
                    f'\n<!-- autonomous-seo-schema-start -->\n'
                    f'<script type="application/ld+json">\n{schema_json}\n</script>\n'
                    f'<!-- autonomous-seo-schema-end -->\n'
                )
                raw_content = (
                    current_obj.get("content", {}).get("raw")
                    or current_obj.get("content", {}).get("rendered", "")
                )
                cleaned = re.sub(
                    r"<!-- autonomous-seo-schema-start -->.*?<!-- autonomous-seo-schema-end -->",
                    "",
                    raw_content,
                    flags=re.DOTALL,
                )
                update_body["content"] = cleaned.strip() + script_block

            elif action_type == "update_content":
                update_body["content"] = payload["content_html"]
                if payload.get("title"):
                    update_body["title"] = payload["title"]
            else:
                raise ValueError(f"Unsupported WordPress action_type: {action_type}")

            resp = await client.post(f"{self._base_api()}/{ep}/{resource_id}", json=update_body)
            resp.raise_for_status()
            return {
                "status": "applied",
                "cms": "wordpress",
                "resource_type": resource_type,
                "resource_id": str(resource_id),
            }

    async def restore_snapshot(
        self,
        target_url: str,
        state_before: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        auth = self._require_credentials()
        r_type = state_before.get("resource_type") or resource_type
        r_id = state_before.get("resource_id") or resource_id
        if not r_id:
            raise ValueError("Cannot restore WordPress snapshot without resource_id.")

        ep = self._endpoint_for_type(r_type)
        restore_payload: Dict[str, Any] = {}
        if r_type.lower() == "media":
            restore_payload["alt_text"] = state_before.get("alt_text", "")
        else:
            if "title" in state_before:
                restore_payload["title"] = state_before["title"]
            if "content" in state_before:
                restore_payload["content"] = state_before["content"]
            if isinstance(state_before.get("meta"), dict) and state_before["meta"]:
                restore_payload["meta"] = state_before["meta"]

        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            auth=auth,
            headers={"User-Agent": settings.crawler_user_agent},
        ) as client:
            resp = await client.post(f"{self._base_api()}/{ep}/{r_id}", json=restore_payload)
            resp.raise_for_status()
            return {"status": "rolled_back", "cms": "wordpress", "resource_id": str(r_id)}
