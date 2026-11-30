# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build definition for ClearHear (Windows, single portable .exe).

The one-folder build (``clearhear.spec``) starts faster and is the recommended
release format. This variant produces one self-contained ``ClearHear.exe`` that
unpacks itself to a temporary directory at launch, which is easier to send to
someone who may not keep a folder structure intact.
"""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [("clearhear/ui/assets", "clearhear/ui/assets")]
datas += collect_data_files("sounddevice")

hiddenimports = collect_submodules("sounddevice")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "IPython", "pytest"],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ClearHear",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="packaging/clearhear.ico",
)
