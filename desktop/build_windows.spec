# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

project_root = Path(".").resolve().parent

a = Analysis(
    ["desktop_main.py"],
    pathex=[str(project_root), str(project_root / "backend")],
    binaries=[],
    datas=[
        (str(project_root / "frontend"), "frontend"),
        (str(project_root / ".env.example"), "."),
    ],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "apscheduler.triggers.cron",
        "sqlalchemy.sql.default_comparator",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AutonomousSEOAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(project_root / "frontend" / "assets" / "icons" / "icon-512.png"),
)
