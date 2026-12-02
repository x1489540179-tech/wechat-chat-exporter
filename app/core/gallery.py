# -*- coding: utf-8 -*-
"""Read-only, cache-only gallery for a single selected conversation.

Paging bounds the returned items, but ChatStore currently loads a whole chat
for each call. Offset pages are consistent only while its records don't change.
"""
import os

from app.core.export import MISSING_IMAGE_THUMB


def _local_file(path, allowed_root):
    if not path or not allowed_root:
        return ''
    try:
        candidate = os.path.normcase(os.path.realpath(path))
        root = os.path.normcase(os.path.realpath(allowed_root))
        if os.path.commonpath([candidate, root]) != root or not os.path.isfile(candidate):
            return ''
    except (OSError, ValueError):
        return ''
    return path


def list_gallery(store, username, kinds=None, offset=0, limit=60):
    """Return one page newest first, without copying or downloading media.

    Missing media is returned as a placeholder, and a known thumbnail is marked
    explicitly. The caller must ensure the account and username are authorized.
    """
    kinds = list(dict.fromkeys(('image', 'sticker') if kinds is None else kinds))
    if not kinds or set(kinds) - {'image', 'sticker'}:
        raise ValueError('画廊仅支持图片和表情')
    if not username or not isinstance(offset, int) or not isinstance(limit, int):
        raise ValueError('无效的会话或分页参数')
    if offset < 0 or limit < 1 or limit > 100:
        raise ValueError('分页参数超出范围')
    # messages() is chronological; keep equal timestamp messages distinct by
    # paging the merged list, rather than using a non-unique local_id as cursor.
    records = [m for m in reversed(store.messages(username)) if m.get('kind') in kinds]
    page = records[offset:offset + limit]
    items = []
    for index, msg in enumerate(page, start=offset):
        kind = msg['kind']
        root = store.images_dir if kind == 'image' else store.sticker_dir
        path = _local_file(msg.get('media', ''), root)
        thumbnail = bool(path and kind == 'image' and
                         MISSING_IMAGE_THUMB in (msg.get('text') or ''))
        items.append({'index': index, 'kind': kind, 'time': msg.get('time', ''),
                      'ts': msg.get('ts'), 'sender': msg.get('sender', ''),
                      'local_id': msg.get('local_id'), 'sort_seq': msg.get('sort_seq'),
                      'media': path, 'missing': not bool(path), 'thumbnail': thumbnail})
    return {'items': items, 'offset': offset, 'limit': limit,
            'total': len(records), 'has_more': offset + len(page) < len(records),
            'next_offset': offset + len(page)}
