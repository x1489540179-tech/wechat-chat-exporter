# -*- coding: utf-8 -*-
"""Conservative, explicitly confirmed cleanup of local generated copies.

The caller must block cleanup while jobs run, show the preview to the user,
and request explicit confirmation before calling ``clean``. No directory is
recursively deleted; unknown files and empty directories are retained.
"""
import hashlib
import json
import os
import stat
from pathlib import Path


KINDS = ('keys', 'databases', 'media')
_MEDIA_EXTS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.wxgf',
               '.dat', '.wav', '.mp4', '.json'}


def _normalized(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(str(path))))


def _overlap(a, b):
    a, b = _normalized(a), _normalized(b)
    try:
        common = os.path.commonpath([a, b])
    except ValueError:
        return False
    return common == a or common == b


def _linked(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    return (stat.S_ISLNK(info.st_mode) or
            bool(getattr(info, 'st_file_attributes', 0) &
                 getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)))


def _check_ancestors(path):
    path = Path(os.path.abspath(path))
    for item in (path, *path.parents):
        if _linked(item):
            raise ValueError('路径包含符号链接或交叉点，拒绝清理：' + str(item))


def _roots(cfg, base_dir, folder):
    if not folder or folder in ('.', '..') or '/' in folder or '\\' in folder or ':' in folder:
        raise ValueError('无效的账号目录名')
    base = Path(os.path.abspath(base_dir))
    data_root, media_root = base / 'data', base / 'media'
    # Do not trust configurable roots or operate outside the program directory.
    if (_normalized(cfg.get('data_dir', '')) != _normalized(data_root) or
            _normalized(cfg.get('media_dir', '')) != _normalized(media_root)):
        raise ValueError('副本目录不在程序的默认位置，拒绝自动清理')
    roots = {'keys': data_root / folder, 'databases': data_root / folder,
             'media': media_root / folder}
    protected = [cfg.get('wechat_root'), cfg.get('export_dir')]
    if not all(protected):
        raise ValueError('微信源目录或导出目录未确定，拒绝自动清理')
    for root in set(roots.values()):
        _check_ancestors(root)
        for p in protected:
            if _overlap(root, p):
                raise ValueError('副本目录与微信源目录或导出目录重叠，拒绝清理')
    return roots


def _enumerate(root, kind):
    if not root.exists():
        return []
    if not root.is_dir():
        raise ValueError('副本路径不是文件夹：' + str(root))
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(current) / name
            if _linked(path):
                raise ValueError('副本目录包含符号链接或交叉点：' + str(path))
        for name in files:
            path = Path(current) / name
            lower = name.lower()
            rel = path.relative_to(root)
            eligible = ((kind == 'keys' and len(rel.parts) == 1 and lower == 'keys.json') or
                        (kind == 'databases' and (lower.endswith('.db') or
                         lower.endswith(('.db-wal', '.db-shm', '.db-journal')))) or
                        (kind == 'media' and path.suffix.lower() in _MEDIA_EXTS))
            if not eligible:
                continue
            info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('副本目录包含非普通文件：' + str(path))
            found.append((str(path), info.st_size, info.st_mtime_ns))
    return sorted(found)


def preview(cfg, base_dir, folder, kinds=None):
    """Return exact candidate files and a fingerprint; never reads contents."""
    kinds = list(dict.fromkeys(KINDS if kinds is None else kinds))
    if not kinds or any(k not in KINDS for k in kinds):
        raise ValueError('无效的清理范围')
    roots = _roots(cfg, base_dir, folder)
    groups, snapshot = {}, {}
    for kind in kinds:
        entries = _enumerate(roots[kind], kind)
        snapshot[kind] = entries
        groups[kind] = {'path': str(roots[kind] / 'keys.json') if kind == 'keys' else str(roots[kind]),
                        'bytes': sum(e[1] for e in entries), 'count': len(entries),
                        'files': [e[0] for e in entries]}
    # The persisted marker describes prepared media and databases. Any cleanup
    # invalidates it, including removing keys; never leave a false ready state.
    marker = roots['keys'] / 'prepared.json'
    if _linked(marker):
        raise ValueError('准备状态文件是符号链接或交叉点，拒绝清理')
    metadata = []
    if marker.exists():
        info = marker.stat(follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('准备状态文件不是普通文件')
        metadata.append((str(marker), info.st_size, info.st_mtime_ns))
    snapshot['metadata'] = metadata
    groups['metadata'] = {'path': str(marker), 'bytes': sum(e[1] for e in metadata),
                          'count': len(metadata), 'files': [e[0] for e in metadata]}
    digest = hashlib.sha256(json.dumps(
        {'folder': folder, 'groups': snapshot},
        ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    return {'groups': groups, 'fingerprint': digest}


def clean(cfg, base_dir, folder, kinds, fingerprint):
    """Delete only previously previewed files after an explicit user action.

    Recheck immediately before deleting; stop on errors, retain unknown files.
    """
    plan = preview(cfg, base_dir, folder, kinds)
    if not fingerprint or fingerprint != plan['fingerprint']:
        raise ValueError('待清理文件已变化，请重新查看清单并确认')
    removed = 0
    for kind in plan['groups']:
        for name in plan['groups'][kind]['files']:
            _check_ancestors(name)
            os.unlink(name)
            removed += 1
    return {'removed': removed}
