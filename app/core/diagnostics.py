# -*- coding: utf-8 -*-
"""只读的兼容性和导出诊断；诊断结果不能证明记录完整。"""
import json
from pathlib import Path


def _safe_child(root, relative):
    """接受库相对路径，拒绝越过给定目录的路径。"""
    root = Path(root).resolve()
    try:
        path = (root / relative).resolve()
        path.relative_to(root)
        return path
    except (OSError, ValueError, TypeError):
        return None


def _archive_media(export_result):
    """统计归档清单中可识别的缺失项；这不包括未解析出路径的媒体。"""
    if not export_result or not export_result.get('dir'):
        return {'available': False, 'missing_recorded': None, 'reason': '尚无可检查的归档'}
    root = Path(export_result['dir']).resolve()
    try:
        batch = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        chats = batch.get('chats')
        if not isinstance(chats, list):
            raise ValueError('无会话清单')
        missing = 0
        inspected = 0
        for chat in chats:
            folder = chat.get('folder') if isinstance(chat, dict) else None
            if not folder:
                raise ValueError('会话清单缺少目录')
            item = _safe_child(root, Path(folder) / 'manifest.json')
            if item is None:
                raise ValueError('会话目录无效')
            manifest = json.loads(item.read_text(encoding='utf-8'))
            entries = manifest.get('missing_media')
            if not isinstance(entries, list):
                raise ValueError('缺失媒体清单无效')
            inspected += 1
            missing += len(entries)
        return {'available': True, 'missing_recorded': missing,
                'chats_inspected': inspected,
                'export_failed_chats': len(export_result.get('errors') or [])}
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {'available': False, 'missing_recorded': None,
                'reason': '归档清单不存在、不可读或不完整'}


def build_report(db_dir, data_dir, db_rels, wechat_version='',
                 core_result=None, prepare_result=None, export_result=None):
    """汇总可观察的风险，且不修改微信数据或解密副本。

    db_rels 使用调用方已有的 chat_db_rels；任务结果必须来自同一账号。
    没有任务结果时状态为未知，绝不视作通过。
    """
    db_root, copy_root = Path(db_dir), Path(data_dir)
    rels = list(dict.fromkeys(str(x).replace('\\', '/') for x in db_rels))
    wal_files, nonempty_wals, unreadable_wals = [], [], []
    missing_source, missing_copy, stale_copy = [], [], []
    for rel in rels:
        src, dst = _safe_child(db_root, rel), _safe_child(copy_root, rel)
        if src is None or dst is None:
            continue
        wal = Path(str(src) + '-wal')
        try:
            if wal.exists():
                wal_files.append(rel + '-wal')
                if wal.stat().st_size > 0:
                    nonempty_wals.append(rel + '-wal')
        except OSError:
            unreadable_wals.append(rel + '-wal')
        try:
            source_stat = src.stat()
        except OSError:
            missing_source.append(rel)
            continue
        try:
            copy_stat = dst.stat()
        except OSError:
            missing_copy.append(rel)
            continue
        if copy_stat.st_size != source_stat.st_size or copy_stat.st_mtime < source_stat.st_mtime:
            stale_copy.append(rel)

    key_file = copy_root / 'keys.json'
    key_state = 'missing'
    missing_keys = None
    try:
        if key_file.exists():
            data = json.loads(key_file.read_text(encoding='utf-8'))
            values = data.get('keys')
            if not isinstance(values, dict):
                raise ValueError('密钥文件格式无效')
            key_state = 'readable'
            missing_keys = [rel for rel in rels if rel not in values]
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        key_state = 'unreadable'

    core = core_result if isinstance(core_result, dict) else {}
    prep = prepare_result if isinstance(prepare_result, dict) else {}
    failed = list(dict.fromkeys((core.get('failed_dbs') or []) +
                                (prep.get('decrypt_failed') or [])))
    stage_errors = []
    for kind, label in (('images', '图片'), ('wxam', '图片转换'), ('stickers', '表情')):
        item = prep.get(kind)
        if isinstance(item, dict):
            if item.get('error'):
                stage_errors.append({'kind': label, 'error': str(item['error'])})
            if item.get('failed'):
                stage_errors.append({'kind': label, 'failed': item['failed']})

    return {
        'wechat_version': wechat_version or None,
        'version_note': ('上游公开实测版本为 4.2.0.13；其他版本需实际验证。'
                         if wechat_version else '未识别微信版本，无法判断兼容性。'),
        'wal': {'count': len(wal_files), 'nonempty_count': len(nonempty_wals),
                'files': wal_files, 'unreadable': unreadable_wals},
        'databases': {'key_state': key_state, 'missing_keys': missing_keys,
                      'missing_source': missing_source, 'missing_copy': missing_copy,
                      'possibly_stale_copy': stale_copy,
                      'last_failed': failed if (core_result is not None or
                                                prepare_result is not None) else None},
        'media': {'preparation_checked': prepare_result is not None,
                  'preparation_errors': stage_errors,
                  'archive': _archive_media(export_result)},
        'limitations': [
            '检测到非空 WAL 不等于一定有未合并聊天；本工具未合并 WAL，近期记录可能缺失。',
            '清单只统计已识别路径的复制失败；缺失的图片或表情可能没有路径，不能由此断言完整。',
            '数据库复制时间和大小检查仅供提示；无异常也不能证明记录完整或版本兼容。',
        ],
    }
