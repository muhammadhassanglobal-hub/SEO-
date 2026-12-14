"""Shopify Admin REST API Connector (Products, Pages, Metafields, Alt Text, Redirects, JSON-LD)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse
import httpx

from app.config import settings
from app.connectors.base_connector import BaseCMSConnector


class ShopifyConnector(BaseCMSConnector):
    """Mutates and rolls back Shopify SEO via Shopify Admin API 2024-10."""

    API_VERSION = "2024-10"

    def _shop_base(self) -> str:
        domain = self.credentials.get("shop_domain") or urlparse(self.site.url).netloc
        domain = str(domain).replace("https://", "").replace("http://", "").strip("/")
        return f"https://{domain}/admin/api/{self.API_VERSION}"

    def _headers(self) -> Dict[str, str]:
        token = self.credentials.get("access_token")
        if not token:
            raise ValueError(
                "Shopify credentials missing: provide 'shop_domain' and 'access_token' in site.cms_credentials."
            )
        return {
            "X-Shopify-Access-Token": str(token),
            "Content-Type": "application/json",
            "User-Agent": settings.crawler_user_agent,
        }

    async def _resolve_shopify_resource(
        self, client: httpx.AsyncClient, target_url: str
    ) -> tuple[str, str, Dict[str, Any]]:
        path = urlparse(target_url).path.strip("/")
        parts = path.split("/")
        handle = parts[-1] if parts else ""

        if "products" in parts and handle:
            resp = await client.get(f"{self._shop_base()}/products.json", params={"handle": handle})
            resp.raise_for_status()
            products = resp.json().get("products", [])
            if products:
                return "product", str(products[0]["id"]), products[0]

        resp = await client.get(f"{self._shop_base()}/pages.json", params={"handle": handle})
        resp.raise_for_status()
        pages = resp.json().get("pages", [])
        if pages:
            return "page", str(pages[0]["id"]), pages[0]

        raise LookupError(f"Shopify product or page not found for URL: {target_url}")

    async def fetch_resource_state(
        self,
        target_url: str,
        resource_type: str = "product",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self.credentials.get("access_token"):
            async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as pub_client:
                resp = await pub_client.get(target_url)
                return {
                    "mode": "public_readonly",
                    "target_url": target_url,
                    "status_code": resp.status_code,
                    "html_excerpt": resp.text[:4000],
                }

        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            if resource_id:
                plural = "products" if resource_type == "product" else "pages"
                resp = await client.get(f"{self._shop_base()}/{plural}/{resource_id}.json")
                resp.raise_for_status()
                item = resp.json().get(resource_type) or {}
                r_type, r_id = resource_type, str(resource_id)
            else:
                r_type, r_id, item = await self._resolve_shopify_resource(client, target_url)

            owner_resource = "products" if r_type == "product" else "pages"
            mf_resp = await client.get(f"{self._shop_base()}/{owner_resource}/{r_id}/metafields.json")
            metafields = mf_resp.json().get("metafields", []) if mf_resp.status_code == 200 else []
            seo_meta = {
                f"{m.get('namespace')}.{m.get('key')}": {"id": m.get("id"), "value": m.get("value")}
                for m in metafields
                if m.get("namespace") == "global"
            }

            return {
                "resource_type": r_type,
                "resource_id": r_id,
                "title": item.get("title", ""),
                "body_html": item.get("body_html", ""),
                "images": item.get("images", []),
                "seo_metafields": seo_meta,
            }

    async def _upsert_global_metafield(
        self,
        client: httpx.AsyncClient,
        owner_plural: str,
        resource_id: str,
        key: str,
        value: str,
    ) -> None:
        mf_resp = await client.get(
            f"{self._shop_base()}/{owner_plural}/{resource_id}/metafields.json"
        )
        existing_id: Optional[int] = None
        if mf_resp.status_code == 200:
            for mf in mf_resp.json().get("metafields", []):
                if mf.get("namespace") == "global" and mf.get("key") == key:
                    existing_id = mf.get("id")
                    break

        if existing_id:
            resp = await client.put(
                f"{self._shop_base()}/metafields/{existing_id}.json",
                json={"metafield": {"id": existing_id, "value": value, "type": "single_line_text_field"}},
            )
        else:
            resp = await client.post(
                f"{self._shop_base()}/{owner_plural}/{resource_id}/metafields.json",
                json={
                    "metafield": {
                        "namespace": "global",
                        "key": key,
                        "value": value,
                        "type": "single_line_text_field",
                    }
                },
            )
        resp.raise_for_status()

    async def apply_action(
        self,
        action_type: str,
        target_url: str,
        payload: Dict[str, Any],
        resource_type: str = "product",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            if action_type == "create_redirect":
                resp = await client.post(
                    f"{self._shop_base()}/redirects.json",
                    json={
                        "redirect": {
                            "path": payload["source_path"],
                            "target": payload["target_url"],
                        }
                    },
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "shopify", "redirect": resp.json().get("redirect")}

            if not resource_id:
                resource_type, resource_id, current_item = await self._resolve_shopify_resource(
                    client, target_url
                )
            else:
                plural = "products" if resource_type == "product" else "pages"
                r_curr = await client.get(f"{self._shop_base()}/{plural}/{resource_id}.json")
                r_curr.raise_for_status()
                current_item = r_curr.json().get(resource_type, {})

            owner_plural = "products" if resource_type == "product" else "pages"
            singular = "product" if resource_type == "product" else "page"

            if action_type == "update_meta":
                if payload.get("meta_title"):
                    await self._upsert_global_metafield(
                        client, owner_plural, resource_id, "title_tag", payload["meta_title"]
                    )
                if payload.get("meta_description"):
                    await self._upsert_global_metafield(
                        client, owner_plural, resource_id, "description_tag", payload["meta_description"]
                    )
                return {"status": "applied", "cms": "shopify", "resource_id": resource_id}

            if action_type == "fix_alt_text" and resource_type == "product":
                image_id = payload.get("image_id")
                if not image_id and current_item.get("images"):
                    image_id = current_item["images"][0]["id"]
                if not image_id:
                    raise ValueError("No Shopify product image_id found for alt update.")
                resp = await client.put(
                    f"{self._shop_base()}/products/{resource_id}/images/{image_id}.json",
                    json={"image": {"id": int(image_id), "alt": payload["alt_text"]}},
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "shopify", "image_id": str(image_id)}

            if action_type == "inject_schema":
                schema_str = json.dumps(payload["schema_json_ld"], ensure_ascii=False, indent=2)
                block = (
                    f'\n<!-- autonomous-seo-schema-start -->\n'
                    f'<script type="application/ld+json">\n{schema_str}\n</script>\n'
                    f'<!-- autonomous-seo-schema-end -->\n'
                )
                body_html = current_item.get("body_html") or ""
                cleaned = re.sub(
                    r"<!-- autonomous-seo-schema-start -->.*?<!-- autonomous-seo-schema-end -->",
                    "",
                    body_html,
                    flags=re.DOTALL,
                )
                resp = await client.put(
                    f"{self._shop_base()}/{owner_plural}/{resource_id}.json",
                    json={singular: {"id": int(resource_id), "body_html": cleaned + block}},
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "shopify", "resource_id": resource_id}

            if action_type == "update_content":
                patch: Dict[str, Any] = {"id": int(resource_id), "body_html": payload["content_html"]}
                if payload.get("title"):
                    patch["title"] = payload["title"]
                resp = await client.put(
                    f"{self._shop_base()}/{owner_plural}/{resource_id}.json",
                    json={singular: patch},
                )
                resp.raise_for_status()
                return {"status": "applied", "cms": "shopify", "resource_id": resource_id}

            raise ValueError(f"Unsupported Shopify action_type: {action_type}")

    async def restore_snapshot(
        self,
        target_url: str,
        state_before: Dict[str, Any],
        resource_type: str = "product",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        r_type = state_before.get("resource_type") or resource_type
        r_id = state_before.get("resource_id") or resource_id
        if not r_id:
            raise ValueError("Cannot restore Shopify snapshot without resource_id.")

        owner_plural = "products" if r_type == "product" else "pages"
        singular = "product" if r_type == "product" else "page"

        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds, headers=self._headers()
        ) as client:
            resp = await client.put(
                f"{self._shop_base()}/{owner_plural}/{r_id}.json",
                json={
                    singular: {
                        "id": int(r_id),
                        "title": state_before.get("title", ""),
                        "body_html": state_before.get("body_html", ""),
                    }
                },
            )
            resp.raise_for_status()

            seo_meta = state_before.get("seo_metafields", {})
            if "global.title_tag" in seo_meta and seo_meta["global.title_tag"].get("value") is not None:
                await self._upsert_global_metafield(
                    client, owner_plural, str(r_id), "title_tag", str(seo_meta["global.title_tag"]["value"])
                )
            if "global.description_tag" in seo_meta and seo_meta["global.description_tag"].get("value") is not None:
                await self._upsert_global_metafield(
                    client, owner_plural, str(r_id), "description_tag", str(seo_meta["global.description_tag"]["value"])
                )

            return {"status": "rolled_back", "cms": "shopify", "resource_id": str(r_id)}
