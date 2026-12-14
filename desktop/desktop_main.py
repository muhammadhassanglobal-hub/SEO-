"""Desktop Application Launcher (Windows & macOS) via PyWebView + Embedded FastAPI Server."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from pathlib import Path
import httpx
import uvicorn
import webview

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from desktop.tray_controller import DesktopTrayController  # noqa: E402


def _find_free_port(preferred: int = 8000) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_server(base_url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/health", timeout=1.5)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)


def main() -> None:
    # Persist SQLite DB in user home app-data folder for packaged .exe/.app builds
    app_data_dir = Path.home() / ".autonomous_seo_agent"
    app_data_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{app_data_dir / 'seo_agent.db'}")

    port = _find_free_port(8000)
    base_url = f"http://127.0.0.1:{port}"

    from app.main import app  # noqa: E402

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    _wait_for_server(base_url)

    window = webview.create_window(
        title="Autonomous SEO AI Agent — Command Center",
        url=base_url,
        width=1360,
        height=860,
        min_size=(960, 640),
        background_color="#090d16",
    )

    def _show_window() -> None:
        window.show()

    def _quit_app() -> None:
        server.should_exit = True
        tray.stop()
        window.destroy()

    tray = DesktopTrayController(on_show=_show_window, on_quit=_quit_app)
    tray.start_async()

    try:
        webview.start(debug=False)
    finally:
        server.should_exit = True
        tray.stop()


if __name__ == "__main__":
    main()
