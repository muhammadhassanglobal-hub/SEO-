"""System Tray controller keeping the 06:00-09:00 AM SEO Cron active in the Desktop background."""

from __future__ import annotations

import threading
from typing import Callable, Optional
from PIL import Image, ImageDraw


def _create_tray_icon_image() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (9, 13, 22, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(16, 185, 129, 255))
    draw.text((19, 21), "SEO", fill=(3, 21, 14, 255))
    return img


class DesktopTrayController:
    """Optional background tray icon with Open Dashboard and Quit actions."""

    def __init__(self, on_show: Callable[[], None], on_quit: Callable[[], None]) -> None:
        self._on_show = on_show
        self._on_quit = on_quit
        self._icon: Optional[object] = None

    def start_async(self) -> None:
        def _runner() -> None:
            try:
                import pystray

                menu = pystray.Menu(
                    pystray.MenuItem("Open SEO Command Center", lambda _i, _m: self._on_show()),
                    pystray.MenuItem("Quit Autonomous SEO Agent", lambda _i, _m: self._on_quit()),
                )
                self._icon = pystray.Icon(
                    "autonomous_seo_agent",
                    _create_tray_icon_image(),
                    "Autonomous SEO AI Agent",
                    menu,
                )
                self._icon.run()
            except Exception:
                pass

        t = threading.Thread(target=_runner, daemon=True)
        t.start()

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()  # type: ignore[attr-defined]
            except Exception:
                pass
