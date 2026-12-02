# -*- coding: utf-8 -*-
"""本地聊天文字检索，无索引文件；只读取已解密的所选会话。"""
import hashlib
import heapq
import os
import sqlite3
from pathlib import Path


def search_text(store, targets, keyword, limit=100, progress=None):
    """返回按时间倒序的匹配文本、消息定位信息和可能的读取错误。

    最多返回 200 条；为检测截断额外保留一条。仅搜索普通文本消息，
    不搜索图片、表情或富消息。整个过程不创建搜索索引或联网。
    """
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 200:
        raise ValueError('请输入 1–200 个字符的搜索词')
    if not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError('返回条数必须为 1–200')
    if not isinstance(targets, (list, tuple)) or not targets:
        raise ValueError('请至少选择一个会话')
    if any(not isinstance(name, str) or not name for name in targets):
        raise ValueError('会话标识无效')
    targets = list(dict.fromkeys(targets))
    if len(targets) > 1000:
        raise ValueError('一次最多搜索 1000 个会话')
    wanted = {f'Msg_{hashlib.md5(user.encode()).hexdigest()}': user for user in targets}
    needle = keyword.casefold()
    errors = []
    try:
        contacts = store.contacts()
    except (OSError, sqlite3.Error):
        contacts = {}
        errors.append('联系人名称读取失败，结果使用会话标识')
    heap = []
    kept_keys = set()
    ordinal = 0
    # 打开每个分库一次；按会话读取，不把全部记录装入内存。
    total_dbs = len(store.message_dbs)
    for db_index, db in enumerate(store.message_dbs):
        if progress:
            progress(int(db_index / max(total_dbs, 1) * 100),
                     f'正在搜索消息库 {db_index + 1}/{total_dbs}')
        connection = None
        try:
            connection = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
            tables = {name for (name,) in connection.execute(
                "select name from sqlite_master where type='table' and name like 'Msg_%'")}
            names = {rid: name for rid, name in
                     connection.execute('select rowid, user_name from Name2Id')}
            for table in tables.intersection(wanted):
                username = wanted[table]
                columns = {row[1] for row in connection.execute(f'pragma table_info("{table}")')}
                sort_col = 'sort_seq' if 'sort_seq' in columns else '0'
                rows = connection.execute(
                    f'select local_id, local_type, real_sender_id, create_time, '
                    f'message_content, packed_info_data, {sort_col} from "{table}" '
                    'where (local_type & 4294967295) = 1 '
                    'order by create_time desc, ' +
                    ('sort_seq desc, ' if 'sort_seq' in columns else '') + 'local_id desc')
                for row_index, (local_id, local_type, sender_id, timestamp, content, packed, seq) in enumerate(rows):
                    if progress and row_index and row_index % 256 == 0:
                        progress(int(db_index / max(total_dbs, 1) * 100),
                                 f'正在搜索消息库 {db_index + 1}/{total_dbs}')
                    try:
                        msg = store._parse(username, names, contacts,
                                           (local_id, local_type, sender_id, timestamp, content, packed))
                    except (ValueError, OverflowError, TypeError, OSError):
                        errors.append(f'{os.path.basename(db)} 中有无法解析的文字消息')
                        continue
                    text = msg.get('text') or ''
                    position = text.casefold().find(needle)
                    if msg.get('kind') != 'text' or position < 0:
                        continue
                    identity = (username, timestamp, seq or 0, local_id, sender_id or 0, content)
                    if identity in kept_keys:
                        continue
                    # casefold 可能改变字符长度，摘要仅用于预览；定位靠时间/ID。
                    start = max(0, min(position, len(text)) - 80)
                    end = min(len(text), start + 240)
                    snippet = ('…' if start else '') + text[start:end] + ('…' if end < len(text) else '')
                    rank = (int(timestamp or 0), int(seq or 0), int(local_id or 0))
                    result = {'username': username, 'chat_name': contacts.get(username, username),
                              'local_id': local_id, 'ts': timestamp, 'sort_seq': seq or 0,
                              'time': msg.get('time', ''), 'sender': msg.get('sender', ''),
                              'text': snippet, 'source_db': os.path.basename(db)}
                    ordinal += 1
                    entry = (rank, ordinal, identity, result)
                    if len(heap) < limit + 1:
                        heapq.heappush(heap, entry)
                        kept_keys.add(identity)
                    elif rank > heap[0][0]:
                        removed = heapq.heapreplace(heap, entry)
                        kept_keys.discard(removed[2])
                        kept_keys.add(identity)
        except (OSError, sqlite3.Error, ValueError) as exc:
            errors.append(f'{os.path.basename(db)} 无法读取：{type(exc).__name__}')
        finally:
            if connection is not None:
                connection.close()
    ordered = sorted(heap, key=lambda x: (x[0], x[1]), reverse=True)
    if progress:
        progress(100, '搜索完成')
    return {'results': [entry[3] for entry in ordered[:limit]],
            'truncated': len(ordered) > limit,
            'errors': list(dict.fromkeys(errors)),
            'scope': '仅已解密数据库中的普通文字；未包含未解密或 WAL 中的记录。'}
