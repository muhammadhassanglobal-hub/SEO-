"""Universal CMS Auto-Detector (WordPress, Shopify, Webflow, Custom HTML/PHP, Next.js/SaaS)."""

from __future__ import annotations

from typing import Any, Dict, List
from urllib.parse import urljoin
import httpx
from bs4 import BeautifulSoup

from app.config import settings


async def detect_website_cms(url: str) -> Dict[str, Any]:
    """Fingerprints HTTP headers, DOM signatures, and REST endpoints to identify site CMS."""
    normalized_url = url.strip().rstrip("/")
    if not normalized_url.startswith(("http://", "https://")):
        normalized_url = f"https://{normalized_url}"

    scores: Dict[str, float] = {
        "wordpress": 0.0,
        "shopify": 0.0,
        "webflow": 0.0,
        "nextjs_saas": 0.0,
        "custom_html": 0.25,
    }
    signals: List[str] = []

    headers = {"User-Agent": settings.crawler_user_agent}
    async with httpx.AsyncClient(
        timeout=settings.http_timeout_seconds,
        follow_redirects=True,
        headers=headers,
        verify=True,
    ) as client:
        try:
            response = await client.get(normalized_url)
            raw_headers = {k.lower(): v.lower() for k, v in response.headers.items()}
            html = response.text or ""
            html_lower = html.lower()

            # Header fingerprinting
            if "x-shopify-stage" in raw_headers or "x-shopid" in raw_headers:
                scores["shopify"] += 0.85
                signals.append("Shopify HTTP headers detected")
            if "x-pingback" in raw_headers or 'rel="https://api.w.org/"' in raw_headers.get("link", ""):
                scores["wordpress"] += 0.80
                signals.append("WordPress REST API Link header detected")
            if "x-powered-by" in raw_headers and "php" in raw_headers["x-powered-by"]:
                scores["custom_html"] += 0.20
                signals.append("PHP runtime header detected")
            if "x-powered-by" in raw_headers and "next.js" in raw_headers["x-powered-by"]:
                scores["nextjs_saas"] += 0.75
                signals.append("Next.js header detected")

            # HTML & Meta Generator fingerprinting
            soup = BeautifulSoup(html, "lxml")
            generator_tag = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "generator"})
            if generator_tag and generator_tag.get("content"):
                gen_val = str(generator_tag["content"]).lower()
                if "wordpress" in gen_val or "woocommerce" in gen_val:
                    scores["wordpress"] += 0.85
                    signals.append(f"Meta generator: {generator_tag['content']}")
                elif "shopify" in gen_val:
                    scores["shopify"] += 0.85
                    signals.append(f"Meta generator: {generator_tag['content']}")
                elif "webflow" in gen_val:
                    scores["webflow"] += 0.85
                    signals.append(f"Meta generator: {generator_tag['content']}")

            if "/wp-content/" in html_lower or "/wp-includes/" in html_lower:
                scores["wordpress"] += 0.70
                signals.append("wp-content / wp-includes asset paths detected")

            if "cdn.shopify.com" in html_lower or "shopify.theme" in html_lower:
                scores["shopify"] += 0.80
                signals.append("cdn.shopify.com / Shopify.theme signature detected")

            html_root = soup.find("html")
            if html_root and (html_root.get("data-wf-site") or html_root.get("data-wf-page")):
                scores["webflow"] += 0.90
                signals.append("Webflow data-wf-site / data-wf-page DOM attributes detected")
            elif "assets.website-files.com" in html_lower or "cdn.prod.website-files.com" in html_lower:
                scores["webflow"] += 0.70
                signals.append("Webflow CDN assets detected")

            if "__next_data__" in html_lower or "/_next/static/" in html_lower:
                scores["nextjs_saas"] += 0.65
                signals.append("Next.js __NEXT_DATA__ hydration payload detected")

            # Secondary lightweight probe for headless/obscured WordPress
            if scores["wordpress"] < 0.6 and max(scores.values()) < 0.7:
                try:
                    wp_probe = await client.get(urljoin(normalized_url + "/", "wp-json/"))
                    if wp_probe.status_code == 200 and "namespaces" in wp_probe.text:
                        scores["wordpress"] += 0.85
                        signals.append("/wp-json/ endpoint verified")
                except Exception:
                    pass

        except Exception as exc:
            return {
                "cms_type": "custom_html",
                "confidence": 0.4,
                "signals": [f"Live probe unreachable ({exc}); defaulted to custom_html"],
                "resolved_url": normalized_url,
            }

    best_cms = max(scores, key=lambda key: scores[key])
    confidence = round(min(0.99, scores[best_cms]), 2)
    if best_cms == "nextjs_saas":
        # Map SaaS/Next.js to custom_html connector unless headless CMS credentials are provided
        signals.append("Modern JS/SaaS stack detected; mapped to universal custom_html/webhook connector")

    return {
        "cms_type": best_cms,
        "confidence": confidence,
        "signals": signals or ["Standard HTML/PHP document structure"],
        "resolved_url": str(response.url) if "response" in locals() else normalized_url,
    }
