"""Engine 1B: Automatic JSON-LD Schema Markup Classifier & Generator."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup

from app.models.site import Site


class SchemaMarkupGenerator:
    """Detects page intent/type and generates valid Schema.org JSON-LD payloads."""

    def detect_schema_type(self, site: Site, page_url: str, html_soup: Optional[BeautifulSoup]) -> str:
        path = urlparse(page_url).path.lower().strip("/")
        if not path:
            if site.business_type.lower() in ("localbusiness", "local", "store", "clinic", "restaurant"):
                return "LocalBusiness"
            return "Organization"

        if any(seg in path for seg in ("product", "products", "shop", "item")):
            return "Product"
        if any(seg in path for seg in ("faq", "faqs", "help", "questions")):
            return "FAQPage"
        if any(seg in path for seg in ("blog", "news", "post", "guide", "article")):
            return "Article"
        if any(seg in path for seg in ("contact", "location", "branch")):
            return "LocalBusiness"

        if html_soup:
            if html_soup.find(attrs={"class": re.compile(r"product|add-to-cart|price", re.I)}):
                return "Product"
            if len(html_soup.find_all(["details", "summary"])) >= 2:
                return "FAQPage"
            if html_soup.find("article"):
                return "Article"

        return "Article" if len(path.split("/")) >= 2 else "Organization"

    def generate_for_page(
        self,
        site: Site,
        page_url: str,
        page_title: str,
        page_description: str,
        schema_type: str = "auto",
        html_soup: Optional[BeautifulSoup] = None,
        extra_attributes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        extra = extra_attributes or {}
        resolved_type = (
            self.detect_schema_type(site, page_url, html_soup)
            if schema_type == "auto"
            else schema_type
        )
        now_iso = datetime.now(timezone.utc).date().isoformat()

        if resolved_type == "Product":
            price_val = str(extra.get("price", "0.00"))
            currency_val = str(extra.get("currency", "PKR" if site.target_country.upper() == "PK" else "USD"))
            if html_soup and price_val == "0.00":
                price_match = re.search(r"(?:Rs\.?|PKR|\$|USD)\s*([0-9,]+(?:\.[0-9]{1,2})?)", html_soup.get_text(" "))
                if price_match:
                    price_val = price_match.group(1).replace(",", "")

            json_ld: Dict[str, Any] = {
                "@context": "https://schema.org",
                "@type": "Product",
                "name": extra.get("name", page_title),
                "description": page_description,
                "url": page_url,
                "brand": {"@type": "Brand", "name": site.name},
                "offers": {
                    "@type": "Offer",
                    "url": page_url,
                    "priceCurrency": currency_val,
                    "price": price_val,
                    "availability": "https://schema.org/InStock",
                },
            }

        elif resolved_type == "FAQPage":
            faqs: List[Dict[str, str]] = extra.get("faqs", [])
            if not faqs and html_soup:
                for heading in html_soup.find_all(["h2", "h3", "summary"]):
                    q_text = heading.get_text(" ", strip=True)
                    if q_text.endswith("?"):
                        nxt = heading.find_next(["p", "div"])
                        a_text = nxt.get_text(" ", strip=True) if nxt else page_description
                        if a_text:
                            faqs.append({"question": q_text, "answer": a_text[:450]})
                        if len(faqs) >= 6:
                            break
            if not faqs:
                faqs = [
                    {
                        "question": f"What does {site.name} offer on {page_title}?",
                        "answer": page_description,
                    }
                ]

            json_ld = {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": item["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": item["answer"]},
                    }
                    for item in faqs
                ],
            }

        elif resolved_type == "LocalBusiness":
            json_ld = {
                "@context": "https://schema.org",
                "@type": "LocalBusiness",
                "name": extra.get("business_name", site.name),
                "description": page_description,
                "url": site.url,
                "telephone": extra.get("telephone", ""),
                "address": {
                    "@type": "PostalAddress",
                    "streetAddress": extra.get("street_address", ""),
                    "addressLocality": extra.get("city", ""),
                    "addressCountry": site.target_country,
                },
            }

        elif resolved_type == "VideoObject":
            json_ld = {
                "@context": "https://schema.org",
                "@type": "VideoObject",
                "name": extra.get("video_title", page_title),
                "description": page_description,
                "thumbnailUrl": [extra.get("thumbnail_url", f"{site.url.rstrip('/')}/favicon.ico")],
                "uploadDate": extra.get("upload_date", now_iso),
                "contentUrl": extra.get("video_url", page_url),
                "embedUrl": extra.get("embed_url", page_url),
            }

        elif resolved_type == "Article":
            json_ld = {
                "@context": "https://schema.org",
                "@type": "Article",
                "headline": page_title[:110],
                "description": page_description,
                "mainEntityOfPage": {"@type": "WebPage", "@id": page_url},
                "datePublished": extra.get("date_published", now_iso),
                "dateModified": now_iso,
                "author": {"@type": "Organization", "name": site.name, "url": site.url},
                "publisher": {"@type": "Organization", "name": site.name, "url": site.url},
            }

        else:
            json_ld = {
                "@context": "https://schema.org",
                "@type": "Organization",
                "name": site.name,
                "url": site.url,
                "description": page_description,
            }

        return {
            "page_url": page_url,
            "schema_type": resolved_type,
            "json_ld": json_ld,
        }


schema_generator = SchemaMarkupGenerator()
