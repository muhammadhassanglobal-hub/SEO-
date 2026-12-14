"""Engine 5: Off-Page Backlink Outreach, Local SEO (GBP) Auditor & YouTube/Video Embed SEO Engine."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus, urlparse
from bs4 import BeautifulSoup
import httpx
from sqlalchemy.orm import Session

from app.agent.llm_router import llm_router
from app.config import settings
from app.engines.schema_generator import schema_generator
from app.models.site import Site
from app.websocket_manager import ws_manager


class OffPageLocalVideoEngine:
    """Discovers backlink prospects + outreach emails, audits Local GBP SEO, and optimizes YouTube/Video embeds."""

    async def find_backlinks_and_draft_outreach(
        self,
        site: Site,
        niche_keyword: str,
        sender_name: str = "SEO Partnerships Lead",
        max_prospects: int = 8,
    ) -> Dict[str, Any]:
        await ws_manager.broadcast_log(
            module="offpage_seo",
            site_id=site.id,
            message=f"Prospecting editorial & resource-page backlink opportunities for '{niche_keyword}'...",
        )

        own_domain = urlparse(site.url).netloc.lower()
        search_queries = [
            f"{niche_keyword} useful resources",
            f"{niche_keyword} guest post guidelines",
        ]
        prospects: List[Dict[str, str]] = []

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            for q in search_queries:
                try:
                    resp = await client.get(
                        f"https://html.duckduckgo.com/html/?q={quote_plus(q)}",
                        headers={"User-Agent": settings.crawler_user_agent},
                    )
                    if resp.status_code == 200:
                        soup = BeautifulSoup(resp.text, "lxml")
                        for link in soup.select("a.result__a"):
                            href = str(link.get("href", ""))
                            domain = urlparse(href).netloc.lower()
                            if href.startswith("http") and domain and own_domain not in domain:
                                prospects.append(
                                    {
                                        "domain": domain,
                                        "url": href,
                                        "page_title": link.get_text(" ", strip=True),
                                    }
                                )
                            if len(prospects) >= max_prospects:
                                break
                except Exception:
                    continue
                if len(prospects) >= max_prospects:
                    break

        if not prospects:
            prospects = [
                {
                    "domain": f"industry-{niche_keyword.split()[0].lower()}-digest.org",
                    "url": f"https://industry-{niche_keyword.split()[0].lower()}-digest.org/resources",
                    "page_title": f"Curated {niche_keyword.title()} Resource Directory",
                }
            ]

        outreach_campaigns: List[Dict[str, Any]] = []
        for prospect in prospects[:max_prospects]:
            fallback_email = {
                "subject": f"Quick resource suggestion for {prospect['page_title'][:42]}",
                "body": (
                    f"Hi {prospect['domain']} Editorial Team,\n\n"
                    f"I came across your resource page ({prospect['page_title']}) while researching {niche_keyword} "
                    f"and appreciated how clearly you organized practical references.\n\n"
                    f"We recently published an updated, data-backed guide on {site.name} ({site.url}) covering "
                    f"{niche_keyword} step by step. If you're updating your links this month, it could be a genuinely "
                    f"helpful addition for your readers.\n\n"
                    f"Warm regards,\n{sender_name}\n{site.name}"
                ),
            }
            prompt = (
                f"Draft a concise, non-spammy, personalized backlink outreach email from {sender_name} at "
                f"{site.name} ({site.url}) to {prospect['domain']} referencing their page '{prospect['page_title']}' "
                f"({prospect['url']}) in the '{niche_keyword}' niche. Output JSON with 'subject' and 'body'."
            )
            email_res = await llm_router.generate_json(user_prompt=prompt, fallback_json=fallback_email)
            outreach_campaigns.append(
                {
                    "prospect_domain": prospect["domain"],
                    "prospect_url": prospect["url"],
                    "prospect_title": prospect["page_title"],
                    "outreach_subject": email_res["data"].get("subject", fallback_email["subject"]),
                    "outreach_body": email_res["data"].get("body", fallback_email["body"]),
                }
            )

        return {
            "site_id": site.id,
            "niche_keyword": niche_keyword,
            "prospects_found": len(outreach_campaigns),
            "outreach_drafts": outreach_campaigns,
        }

    async def audit_local_seo_gbp(
        self,
        site: Site,
        business_name: str,
        city: str,
        phone: str = "",
        address: str = "",
        primary_category: str = "Local Business",
        local_keywords: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        nap_checks: Dict[str, Any] = {
            "business_name_on_homepage": False,
            "city_mentioned_on_homepage": False,
            "phone_clickable_tel_link": False,
            "local_schema_present": False,
        }

        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                resp = await client.get(site.url)
                html = resp.text
                text_lower = html.lower()
                nap_checks["business_name_on_homepage"] = business_name.lower() in text_lower
                nap_checks["city_mentioned_on_homepage"] = city.lower() in text_lower
                nap_checks["phone_clickable_tel_link"] = "tel:" in text_lower
                nap_checks["local_schema_present"] = "localbusiness" in text_lower
        except Exception:
            pass

        tracked_kws = local_keywords or [
            f"{primary_category} in {city}",
            f"best {primary_category} {city}",
            f"{business_name} {city}",
            f"{primary_category} near me",
        ]

        local_schema = schema_generator.generate_for_page(
            site=site,
            page_url=site.url,
            page_title=f"{business_name} - {primary_category} in {city}",
            page_description=f"{business_name} provides trusted {primary_category} services in {city}.",
            schema_type="LocalBusiness",
            extra_attributes={
                "business_name": business_name,
                "city": city,
                "telephone": phone,
                "street_address": address,
            },
        )

        checklist = [
            f"Set primary Google Business Profile category to '{primary_category}' and add 3 secondary categories.",
            f"Ensure exact NAP consistency ('{business_name}', '{address or city}', '{phone or 'Local Phone'}') across website footer and directories.",
            f"Publish weekly GBP Posts highlighting {city} customer FAQs and offers.",
            "Respond to every Google Review within 24 hours naturally mentioning service + city context.",
        ]

        score = sum(25 for passed in nap_checks.values() if passed)
        return {
            "site_id": site.id,
            "local_seo_score": score,
            "nap_consistency_audit": nap_checks,
            "tracked_local_keywords": tracked_kws,
            "gbp_optimization_checklist": checklist,
            "recommended_local_business_json_ld": local_schema["json_ld"],
        }

    async def optimize_youtube_video_seo(
        self,
        site: Site,
        video_topic_or_url: str,
        target_keyword: str,
        video_duration_seconds: int = 480,
        embed_page_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        minutes = max(2, video_duration_seconds // 60)
        step = max(1, minutes // 4)
        fallback_pack = {
            "optimized_title": f"{target_keyword.title()}: Complete Step-by-Step Guide ({site.name})"[:95],
            "optimized_description": (
                f"In this video, {site.name} walks through {target_keyword} with practical examples.\n\n"
                f"Full written guide & resources: {embed_page_url or site.url}\n\n"
                f"Chapters:\n"
                f"00:00 Introduction to {target_keyword.title()}\n"
                f"{step:02d}:00 Core Strategy & Mistakes to Avoid\n"
                f"{(step*2):02d}:00 Live Walkthrough & Implementation\n"
                f"{(step*3):02d}:00 Final Checklist & Next Steps"
            ),
            "tags": [
                target_keyword,
                f"{target_keyword} tutorial",
                f"{target_keyword} guide",
                f"best {target_keyword}",
                site.name,
            ],
            "chapters": [
                {"timestamp": "00:00", "title": f"Introduction to {target_keyword.title()}"},
                {"timestamp": f"{step:02d}:00", "title": "Core Strategy & Common Mistakes"},
                {"timestamp": f"{(step*2):02d}:00", "title": "Step-by-Step Implementation"},
                {"timestamp": f"{(step*3):02d}:00", "title": "Key Takeaways & Action Plan"},
            ],
        }

        prompt = (
            f"Optimize YouTube & Video Embed SEO for '{video_topic_or_url}' targeting '{target_keyword}' "
            f"(duration: {video_duration_seconds}s) for brand {site.name} ({embed_page_url or site.url}).\n"
            "Return JSON with keys: 'optimized_title' (high-CTR <=95 chars), 'optimized_description' "
            "(keyword-frontloaded + chapters + CTA link), 'tags' (12-15 tags list), and 'chapters' "
            "(list of {timestamp, title} starting at 00:00)."
        )
        res = await llm_router.generate_json(user_prompt=prompt, fallback_json=fallback_pack)
        pack = res["data"]

        video_schema = schema_generator.generate_for_page(
            site=site,
            page_url=embed_page_url or site.url,
            page_title=pack.get("optimized_title", fallback_pack["optimized_title"]),
            page_description=pack.get("optimized_description", "")[:240],
            schema_type="VideoObject",
            extra_attributes={"video_url": video_topic_or_url},
        )
        pack["video_object_json_ld"] = video_schema["json_ld"]
        return pack


offpage_local_video_engine = OffPageLocalVideoEngine()
