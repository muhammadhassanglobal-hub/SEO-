"""Real-time WebSocket log streamer with ring-buffer history for Web, Desktop, and Android."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Set
from fastapi import WebSocket

logger = logging.getLogger("seo_agent.ws")


class WebSocketLogManager:
    """Manages active WebSocket clients and broadcasts structured live agent logs."""

    def __init__(self, max_history: int = 250) -> None:
        self._connections: Set[WebSocket] = set()
        self._history: Deque[Dict[str, Any]] = deque(maxlen=max_history)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
            history_snapshot = list(self._history)

        # Replay recent logs immediately so newly opened dashboards are up to date
        for entry in history_snapshot[-60:]:
            try:
                await websocket.send_json(entry)
            except Exception:
                break

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    def get_recent_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        items = list(self._history)
        return items[-max(1, limit):]

    async def broadcast_log(
        self,
        module: str,
        message: str,
        level: str = "INFO",
        site_id: Optional[int] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        payload: Dict[str, Any] = {
            "type": "agent_log",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level.upper(),
            "module": module,
            "site_id": site_id,
            "message": message,
            "data": data or {},
        }

        logger.info("[%s] (%s) %s", payload["level"], module, message)

        async with self._lock:
            self._history.append(payload)
            clients = list(self._connections)

        stale_clients: List[WebSocket] = []
        for client in clients:
            try:
                await client.send_json(payload)
            except Exception:
                stale_clients.append(client)

        if stale_clients:
            async with self._lock:
                for dead in stale_clients:
                    self._connections.discard(dead)

    async def broadcast_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        envelope = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        }
        async with self._lock:
            clients = list(self._connections)

        stale_clients: List[WebSocket] = []
        for client in clients:
            try:
                await client.send_json(envelope)
            except Exception:
                stale_clients.append(client)

        if stale_clients:
            async with self._lock:
                for dead in stale_clients:
                    self._connections.discard(dead)


ws_manager = WebSocketLogManager()
