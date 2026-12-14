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
    [],
    exclude_binaries=True,
    name="AutonomousSEOAgent",
    debug=False,
    strip=False,
    upx=True,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="AutonomousSEOAgent",
)
app = BUNDLE(
    coll,
    name="AutonomousSEOAgent.app",
    icon=str(project_root / "frontend" / "assets" / "icons" / "icon-512.png"),
    bundle_identifier="com.autonomousseo.agent",
)
