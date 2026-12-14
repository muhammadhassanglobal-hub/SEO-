"""FastAPI Main Application Entrypoint with Lifespan Cron Startup, WebSockets, and Static Frontend Hosting."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.agent.llm_router import llm_router
from app.api import (
    routes_approvals,
    routes_audit,
    routes_competitors,
    routes_content,
    routes_offpage,
    routes_rankings,
    routes_scheduler,
    routes_sites,
)
from app.config import settings
from app.database import get_db, init_db
from app.models.action_queue import SEOAction
from app.models.backup_snapshot import BackupSnapshot
from app.models.keyword_ranking import KeywordRanking
from app.models.site import Site
from app.scheduler.daily_cron import daily_scheduler
from app.websocket_manager import ws_manager


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    daily_scheduler.start()
    await ws_manager.broadcast_log(
        module="system_boot",
        level="SUCCESS",
        message=(
            f"{settings.app_name} online | Active LLM: {settings.llm_provider.upper()} | "
            f"Daily Cron (06:00-09:00 {settings.timezone}) armed."
        ),
    )
    yield
    daily_scheduler.shutdown()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Cross-Platform Autonomous SEO AI Agent (WordPress, Shopify, Webflow, Custom HTML/PHP)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register all 8 modular API routers
app.include_router(routes_sites.router)
app.include_router(routes_audit.router)
app.include_router(routes_rankings.router)
app.include_router(routes_competitors.router)
app.include_router(routes_content.router)
app.include_router(routes_offpage.router)
app.include_router(routes_approvals.router)
app.include_router(routes_scheduler.router)


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    sites_count = db.query(Site).count()
    pending_actions = db.query(SEOAction).filter(SEOAction.status == "pending").count()
    applied_actions = db.query(SEOAction).filter(SEOAction.status == "applied").count()
    snapshots_count = db.query(BackupSnapshot).count()
    dropping_keywords = db.query(KeywordRanking).filter(KeywordRanking.is_dropping.is_(True)).count()

    return {
        "status": "healthy",
        "app_name": settings.app_name,
        "timezone": settings.timezone,
        "llm": llm_router.get_active_config(),
        "scheduler_running": daily_scheduler.scheduler.running,
        "metrics": {
            "total_sites": sites_count,
            "pending_approvals": pending_actions,
            "applied_actions": applied_actions,
            "backup_snapshots": snapshots_count,
            "ranking_drops_active": dropping_keywords,
        },
    }


@app.get("/api/logs/recent")
def get_recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    return ws_manager.get_recent_logs(limit=limit)


@app.websocket("/ws/logs")
async def websocket_live_logs(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            if raw.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


# Serve Frontend Dashboard automatically when frontend/ directory is present (Step 3, Desktop & PWA)
import sys; FRONTEND_DIR = (Path(sys._MEIPASS) / "frontend") if getattr(sys, "frozen", False) else (Path(__file__).resolve().parents[2] / "frontend")
if FRONTEND_DIR.exists():
    assets_dir = FRONTEND_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_dashboard_index() -> Any:
        index_file = FRONTEND_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse({"message": "Backend running. Add frontend/index.html in Step 3."})

    @app.get("/manifest.json", include_in_schema=False)
    def serve_pwa_manifest() -> Any:
        mf = FRONTEND_DIR / "manifest.json"
        return FileResponse(str(mf)) if mf.exists() else JSONResponse({}, status_code=404)

    @app.get("/service-worker.js", include_in_schema=False)
    def serve_service_worker() -> Any:
        sw = FRONTEND_DIR / "service-worker.js"
        return (
            FileResponse(str(sw), media_type="application/javascript")
            if sw.exists()
            else JSONResponse({}, status_code=404)
        )

