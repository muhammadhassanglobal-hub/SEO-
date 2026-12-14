"""LangGraph Autonomous Multi-Node SEO Orchestrator."""

from __future__ import annotations

from typing import Any, Callable, Coroutine, Dict, List

from app.agent.llm_router import llm_router
from app.agent.state import SEOAgentState
from app.connectors.cms_detector import detect_website_cms
from app.database import db_session_scope
from app.engines.competitor_research import competitor_engine
from app.engines.content_optimizer import content_optimizer
from app.engines.gsc_ga4_intelligence import ranking_intelligence
from app.engines.technical_auditor import technical_auditor
from app.models.action_queue import SEOAction
from app.models.site import Site
from app.websocket_manager import ws_manager


async def node_detect_cms(state: SEOAgentState) -> SEOAgentState:
    site_id = state["site_id"]
    with db_session_scope() as db:
        site = db.query(Site).filter(Site.id == site_id).first()
        if not site:
            raise LookupError(f"Site #{site_id} not found.")
        detection = await detect_website_cms(site.url)
        site.cms_type = detection["cms_type"]
        site.cms_confidence = detection["confidence"]
        state["site_url"] = site.url
        state["cms_type"] = site.cms_type
        state["execution_mode"] = site.execution_mode
        state["seed_keywords"] = list(site.primary_keywords or [site.name])

    await ws_manager.broadcast_log(
        module="langgraph_brain",
        site_id=site_id,
        message=f"[Node 1/5] CMS verified as '{state['cms_type']}' ({detection['confidence']*100:.0f}% confidence).",
    )
    return state


async def node_technical_audit(state: SEOAgentState) -> SEOAgentState:
    site_id = state["site_id"]
    with db_session_scope() as db:
        site = db.query(Site).filter(Site.id == site_id).first()
        report = await technical_auditor.run_full_audit(
            db=db, site=site, max_pages=10, auto_stage_fixes=True
        )
        state["audit_summary"] = {
            "report_id": report.id,
            "health_score": report.health_score,
            "pages_crawled": report.pages_crawled,
            "broken_links_count": len(report.broken_links),
            "redirect_chains_count": len(report.redirect_chains),
            "missing_alt_count": len(report.missing_alt_tags),
            "schemas_generated_count": len(report.generated_schemas),
        }
        state["generated_schemas"] = list(report.generated_schemas)
    return state


async def node_ranking_intelligence(state: SEOAgentState) -> SEOAgentState:
    site_id = state["site_id"]
    with db_session_scope() as db:
        site = db.query(Site).filter(Site.id == site_id).first()
        intel = await ranking_intelligence.sync_and_diagnose(
            db=db, site=site, auto_stage_recovery=True
        )
        state["ranking_drops"] = intel["drops"]
    return state


async def node_competitor_gap(state: SEOAgentState) -> SEOAgentState:
    site_id = state["site_id"]
    seed_kw = (state.get("seed_keywords") or ["seo optimization"])[0]
    with db_session_scope() as db:
        site = db.query(Site).filter(Site.id == site_id).first()
        comp = await competitor_engine.analyze_competitors(
            db=db,
            site=site,
            seed_keyword=seed_kw,
            country_code=site.target_country.lower(),
            top_n=5,
        )
        state["competitor_gaps"] = list(comp.content_gap_keywords)
    return state


async def node_synthesize_action_plan(state: SEOAgentState) -> SEOAgentState:
    site_id = state["site_id"]
    gaps = state.get("competitor_gaps", [])
    with db_session_scope() as db:
        site = db.query(Site).filter(Site.id == site_id).first()
        if gaps:
            top_gap_kw = gaps[0]["keyword"]
            await content_optimizer.generate_high_ctr_meta_ab(
                db=db,
                site=site,
                page_url=site.url,
                target_keyword=top_gap_kw,
                stage_update=True,
            )

        pending_actions = (
            db.query(SEOAction)
            .filter(SEOAction.site_id == site_id)
            .order_by(SEOAction.created_at.desc())
            .limit(10)
            .all()
        )
        state["staged_action_ids"] = [a.id for a in pending_actions]

    audit_info = state.get("audit_summary", {})
    fallback_plan = {
        "action_plan": [
            f"Technical Health Score is {audit_info.get('health_score', 0)}/100 across {audit_info.get('pages_crawled', 0)} crawled pages.",
            f"Resolve {audit_info.get('broken_links_count', 0)} broken links and {audit_info.get('redirect_chains_count', 0)} redirect chains.",
            f"Review {len(state.get('staged_action_ids', []))} autonomous fixes/schemas queued in {state.get('execution_mode', 'approval').upper()} mode.",
            f"Target top competitor content gap keywords: {[g['keyword'] for g in gaps[:3]]}.",
        ]
    }
    prompt = (
        f"Create a concise 4-point executive daily SEO action plan for {state.get('site_url')}:\n"
        f"- CMS: {state.get('cms_type')}\n"
        f"- Audit Summary: {audit_info}\n"
        f"- Ranking Drops: {len(state.get('ranking_drops', []))}\n"
        f"- Top Content Gaps: {gaps[:4]}\n"
        "Output JSON with key 'action_plan' containing a list of 4 actionable bullet strings."
    )
    res = await llm_router.generate_json(user_prompt=prompt, fallback_json=fallback_plan)
    state["daily_action_plan"] = res["data"].get("action_plan", fallback_plan["action_plan"])

    await ws_manager.broadcast_log(
        module="langgraph_brain",
        site_id=site_id,
        level="SUCCESS",
        message="[Node 5/5] Autonomous LangGraph SEO cycle completed and action plan synthesized.",
    )
    return state


class AutonomousSEOLangGraphRunner:
    """Compiles LangGraph StateGraph when installed, with deterministic async pipeline fallback."""

    def __init__(self) -> None:
        self._compiled_graph = self._try_compile_langgraph()

    @staticmethod
    def _try_compile_langgraph() -> Any:
        try:
            from langgraph.graph import END, StateGraph

            workflow = StateGraph(SEOAgentState)
            workflow.add_node("detect_cms", node_detect_cms)
            workflow.add_node("technical_audit", node_technical_audit)
            workflow.add_node("ranking_intelligence", node_ranking_intelligence)
            workflow.add_node("competitor_gap", node_competitor_gap)
            workflow.add_node("synthesize_plan", node_synthesize_action_plan)

            workflow.set_entry_point("detect_cms")
            workflow.add_edge("detect_cms", "technical_audit")
            workflow.add_edge("technical_audit", "ranking_intelligence")
            workflow.add_edge("ranking_intelligence", "competitor_gap")
            workflow.add_edge("competitor_gap", "synthesize_plan")
            workflow.add_edge("synthesize_plan", END)
            return workflow.compile()
        except Exception:
            return None

    async def run_autonomous_cycle(self, site_id: int) -> SEOAgentState:
        initial_state: SEOAgentState = {"site_id": site_id, "errors": []}
        if self._compiled_graph is not None:
            result = await self._compiled_graph.ainvoke(initial_state)
            return result

        # Deterministic sequential node execution if LangGraph wheel is absent
        steps: List[Callable[[SEOAgentState], Coroutine[Any, Any, SEOAgentState]]] = [
            node_detect_cms,
            node_technical_audit,
            node_ranking_intelligence,
            node_competitor_gap,
            node_synthesize_action_plan,
        ]
        state = initial_state
        for step_fn in steps:
            state = await step_fn(state)
        return state


seo_agent_graph = AutonomousSEOLangGraphRunner()
