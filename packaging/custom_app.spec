# -*- mode: python ; coding: utf-8 -*-
"""Customized portable build; runtime data stays beside the executable."""
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
datas, binaries, hiddenimports = [], [], []

# Native window, Python.NET runtime, and PyAV's bundled media libraries.
for pkg in ('webview', 'av'):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules('uvicorn')
hiddenimports += ['clr', 'zstandard', 'Crypto', 'PIL',
                  'multiprocessing', 'multiprocessing.spawn']

datas += [
    (os.path.join(ROOT, 'webui', 'dist'), os.path.join('webui', 'dist')),
    (os.path.join(ROOT, 'packaging', 'licenses'), 'licenses'),
]
everything_dir = os.path.join(ROOT, 'packaging', 'everything')
if os.path.isdir(everything_dir):
    datas.append((everything_dir, 'everything'))
# This Python runtime's ssl.py reads this local certificate on context creation.
ssl_extra = os.path.join(sys.base_prefix, 'Lib', 'codex-rejected-cas.pem')
if os.path.isfile(ssl_extra):
    datas.append((ssl_extra, '.'))
ffmpeg_dir = os.path.join(ROOT, 'packaging', 'ffmpeg')
if os.path.isdir(ffmpeg_dir):
    datas.append((ffmpeg_dir, 'ffmpeg'))

a = Analysis(
    [os.path.join(ROOT, 'run.py')], pathex=[ROOT], binaries=binaries,
    datas=datas, hiddenimports=hiddenimports, hookspath=[], runtime_hooks=[],
    excludes=['pilk'], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='WeChatExporter',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, icon=os.path.join(ROOT, 'branding', 'wechat-export.ico'),
    version=os.path.join(ROOT, 'packaging', 'version_info.txt'),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False,
               name='WeChatExporter')
