# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


root = Path.cwd()
block_cipher = None

binaries = [
    (str(root / "upstream-reference" / "bin" / "masscan.exe"), "."),
]

datas = [
    (str(root / "README.md"), "."),
]


a = Analysis(
    [str(root / "launch.pyw")],
    pathex=[str(root), str(root / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Masscan Windows GUI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Masscan Windows GUI",
)
