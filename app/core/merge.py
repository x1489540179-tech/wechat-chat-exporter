# -*- coding: utf-8 -*-
"""Merge one exported chat with newly read messages, without modifying the old archive."""
import copy
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

SIDECAR = 'messages.json'
KINDS = {'text', 'image', 'sticker'}


def write_merge_sidecar(chat_dir, username, account_id, messages):
    """Write structured records for later merges; caller supplies relative media paths."""
    if not username or not account_id:
        raise ValueError('缺少账号或会话标识，无法创建可合并记录')
    root = Path(chat_dir).resolve()
    path = root / SIDECAR
    safe_messages = copy.deepcopy(messages)
    for row in safe_messages:
        for field in ('media', 'poster'):
            value = row.get(field) or ''
            # Only files copied into this archive may be referenced later.
            row[field] = value if _old_media(value, root) else ''
        if row.get('kind') in ('image', 'sticker'):
            row['media_missing'] = not bool(row.get('media'))
        content = row.get('content') or {}
        content.pop('file_path', None)
        content.pop('records', None)
        if 'media' in content:
            content['media'] = row.get('media', '')
        row['content'] = content
    payload = {'schema': 'wechat-exporter-merge-v1', 'account_id': account_id,
               'username': username, 'count': len(safe_messages), 'messages': safe_messages}
    with path.open('w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return str(path)


def _load_archive(folder, username, account_id, allow_unverified_account=False):
    root = Path(folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('请选择单个会话的归档文件夹')
    sidecar = root / SIDECAR
    legacy = root / '聊天记录.json'
    path = sidecar if sidecar.is_file() else legacy
    if not path.is_file():
        raise ValueError('旧归档缺少结构化消息文件（messages.json 或 聊天记录.json）；仅 HTML/TXT 无法安全合并')
    payload = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(payload, dict) or payload.get('username') != username:
        raise ValueError('旧归档与所选会话不一致')
    prior_account = payload.get('account_id')
    if prior_account and prior_account != account_id:
        raise ValueError('旧归档属于其他微信账号，拒绝合并')
    if not prior_account and not allow_unverified_account:
        raise ValueError('旧归档未记录账号标识，请确认它属于当前账号后再合并')
    rows = payload.get('messages')
    if not isinstance(rows, list) or payload.get('count') != len(rows):
        raise ValueError('旧归档的消息数据不完整或数量不符')
    manifest_path = root / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('username') != username or manifest.get('count') != len(rows):
            raise ValueError('旧归档清单与消息文件不一致')
    for m in rows:
        if not isinstance(m, dict) or m.get('kind') not in KINDS:
            raise ValueError('旧归档包含不支持的消息类型')
        required = ('local_id', 'ts', 'local_type', 'sender_wxid', 'time', 'sender', 'text')
        if any(k not in m for k in required) or not isinstance(m.get('content', {}), dict):
            raise ValueError('旧归档缺少消息身份字段，无法安全合并')
        if not isinstance(m['local_id'], int) or not isinstance(m['ts'], int) or not isinstance(m['local_type'], int):
            raise ValueError('旧归档消息身份字段无效')
    return root, rows, not bool(prior_account)


def _identity(m):
    """Conservative identity: same metadata and content, not timestamp alone."""
    kind = m.get('kind')
    c = m.get('content') or {}
    if kind == 'text':
        content_id = m.get('text', '')
    elif kind == 'image':
        content_id = m.get('image_md5') or ''
    else:
        content_id = c.get('sticker_md5') or c.get('md5') or c.get('cdnurl') or ''
    # Without media identity, do not claim two placeholders are the same message.
    if kind != 'text' and not content_id:
        return None
    return (m.get('ts'), m.get('sort_seq', 0), m.get('local_id'),
            m.get('sender_wxid', ''), m.get('local_type'), kind, content_id)


def _old_media(path, root):
    if not isinstance(path, str) or not path:
        return ''
    p = Path(path)
    if p.is_absolute() or p.drive:
        return ''
    try:
        candidate = (root / p).resolve(strict=True)
        candidate.relative_to(root)
        return str(candidate) if candidate.is_file() else ''
    except (OSError, ValueError):
        return ''


def _materialize(m, source_root, scratch, copies):
    """Copy media into staging so the new archive does not hard-link old files."""
    row = copy.deepcopy(m)
    path = row.get('media') or ''
    if source_root is not None:
        path = _old_media(path, source_root)
    elif path and not os.path.isfile(path):
        path = ''
    if path:
        src = str(Path(path).resolve())
        if src not in copies:
            dest = Path(scratch) / (str(len(copies)) + Path(src).suffix.lower())
            shutil.copy2(src, dest)
            copies[src] = str(dest)
        path = copies[src]
    row['media'] = path
    if row.get('kind') in ('image', 'sticker'):
        row['media_missing'] = not bool(path)
    row['poster'] = ''
    content = row.get('content') or {}
    # Do not carry legacy absolute paths or non-requested attachments into output.
    content.pop('file_path', None)
    content.pop('records', None)
    if 'media' in content:
        content['media'] = path
    row['content'] = content
    return row


class _MergedStore:
    def __init__(self, original, username, rows, title):
        self._original = original
        self._username = username
        self._rows = rows
        self._title = title
        self.my_wxid = original.my_wxid
        self.sticker_dir = original.sticker_dir

    def contacts(self):
        return {self._username: self._title}

    def messages(self, username, **_):
        if username != self._username:
            raise ValueError('合并会话不一致')
        return self._rows


def merge_chat_archive(store, username, archive_dir, out_dir, formats,
                       since=None, until=None, kinds=None,
                       allow_sticker_download=False, allow_unverified_account=False,
                       progress=None):
    """Merge exactly one chat into a new folder, leaving its previous export intact.

    Date/type filters apply only to newly read records. Existing archive records
    are preserved. Legacy JSON has no account provenance and requires explicit
    confirmation. Source database/WAL coverage cannot be guaranteed here.
    """
    from app.core.export import export_chats

    if not store.my_wxid:
        raise ValueError('当前账号标识不可用，无法核对归档')
    root, old_rows, unverified = _load_archive(
        archive_dir, username, store.my_wxid, allow_unverified_account)
    allowed_formats = {'html', 'txt', 'json', 'csv'}
    if not formats or set(formats) - allowed_formats:
        raise ValueError('请选择有效导出格式')
    selected = set(kinds or KINDS)
    if not selected or selected - KINDS:
        raise ValueError('消息类型无效')
    current = [m for m in store.messages(username, since=since, until=until)
               if m.get('kind') in selected]
    # Keep old records in full; append only exact, verifiable non-duplicates.
    rows = [(m, root) for m in old_rows]
    seen = {}
    for index, m in enumerate(old_rows):
        identity = _identity(m)
        if identity is not None:
            seen.setdefault(identity, index)
    added = duplicates = recovered = 0
    for m in current:
        ident = _identity(m)
        if ident is not None and ident in seen:
            duplicates += 1
            prior, prior_root = rows[seen[ident]]
            previous_media = (_old_media(prior.get('media'), prior_root)
                              if prior_root is not None else prior.get('media', ''))
            new_media = m.get('media') or ''
            if (not previous_media and new_media and os.path.isfile(new_media)):
                rows[seen[ident]] = (m, None)
                recovered += 1
            continue
        rows.append((m, None))
        if ident is not None:
            seen[ident] = len(rows) - 1
        added += 1
    rows.sort(key=lambda item: (item[0].get('ts', 0), item[0].get('sort_seq', 0), item[0].get('local_id', 0)))
    output = Path(out_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if output == root or root in output.parents:
        raise ValueError('新归档不能写入旧归档内部')
    if progress:
        progress(5, '正在复制合并所需媒体')
    with tempfile.TemporaryDirectory(prefix='.merge-', dir=output) as temp:
        scratch = Path(temp) / 'copies'
        scratch.mkdir()
        copies = {}
        materialized = [_materialize(m, src, scratch, copies) for m, src in rows]
        title = store.contacts().get(username, username)
        combined = _MergedStore(store, username, materialized, title)
        staging = Path(temp) / 'result'
        staging.mkdir()
        result = export_chats(combined, [username], list(formats), None, None,
                              str(staging), archive=True,
                              allow_sticker_download=allow_sticker_download,
                              progress=(lambda p, msg: progress(5 + int(p * .9), msg)) if progress else None)
        if result.get('errors') or not result.get('files'):
            raise RuntimeError('合并输出未完整生成；原归档未修改')
        built = Path(result['dir'])
        # Count the actually archived records after media copying or optional
        # sticker download, not the initial request or previous manifest.
        sidecars = list(built.rglob(SIDECAR))
        if len(sidecars) != 1:
            raise RuntimeError('合并归档缺少结构化消息文件；原归档未修改')
        archived_rows = json.loads(sidecars[0].read_text(encoding='utf-8'))['messages']
        missing_images = sum(m.get('kind') == 'image' and m.get('media_missing') is True for m in archived_rows)
        missing_stickers = sum(m.get('kind') == 'sticker' and m.get('media_missing') is True for m in archived_rows)
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        for n in range(1, 10000):
            final = output / (f'合并_{stamp}' + (f'_{n}' if n > 1 else ''))
            try:
                built.rename(final)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError('无法创建新的合并归档目录')
        files = [str(final / Path(p).relative_to(built)) for p in result['files']]
        return {'dir': str(final), 'files': files, 'errors': [],
                'old_count': len(old_rows), 'added': added, 'duplicates': duplicates,
                'recovered_media': recovered,
                'missing_images': missing_images, 'missing_stickers': missing_stickers,
                'account_unverified': unverified,
                'notice': '保留旧消息记录；缺失的媒体无法保留。仅跳过可识别的重复项；源库/WAL 可能不完整。'}
