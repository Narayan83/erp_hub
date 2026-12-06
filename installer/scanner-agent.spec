# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPEC).resolve().parent.parent
CORE = ROOT / "core"
ENTRYPOINT = ROOT / "apps" / "web_scanner_agent" / "main.py"

if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

hiddenimports = [
    "erp_core.wia_scanner",
    "pythoncom",
    "pywintypes",
    *collect_submodules("win32com.client"),
]

a = Analysis(
    [str(ENTRYPOINT)],
    pathex=[str(ROOT), str(CORE)],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "_pytest", "IPython", "notebook", "unittest"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="HospitalScannerAgent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
