"""Synthetic tests for preserving, matching and safely merging exported records."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core import merge


def message(i, text, *, kind='text', media='', md5=''):
    return {'local_id': i, 'ts': 1700000000 + i, 'time': f'2023-11-14 22:13:{i:02}',
            'sort_seq': i, 'local_type': 1 if kind == 'text' else 3,
            'type': kind, 'kind': kind, 'sender': '甲', 'sender_wxid': 'wxid_sender',
            'text': text, 'media': media, 'poster': '', 'image_md5': md5,
            'content': {'kind': kind, 'text': text}}


class Store:
    my_wxid = 'wxid_account'
    sticker_dir = ''
    def __init__(self, rows): self.rows = rows
    def contacts(self): return {'wxid_friend': '好友'}
    def messages(self, username, **kwargs):
        assert username == 'wxid_friend'
        return self.rows


def run():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        old = base / 'original'
        old.mkdir()
        (old / 'images').mkdir()
        (old / 'images' / 'sample.png').write_bytes(b'fake-png')
        outside = base / 'outside.png'
        outside.write_bytes(b'private')
        original = [message(1, '先前文字'),
                    message(2, '[图片]', kind='image', media='images/sample.png', md5='a'*32)]
        (old / 'manifest.json').write_text(json.dumps({'username': 'wxid_friend', 'count': 2}), encoding='utf-8')
        merge.write_merge_sidecar(old, 'wxid_friend', 'wxid_account', original)
        snapshot = {str(p.relative_to(old)): p.read_bytes() for p in old.rglob('*') if p.is_file()}
        current = [message(1, '先前文字'), message(3, '新增消息')]
        result = merge.merge_chat_archive(Store(current), 'wxid_friend', old, base / 'out', ['html', 'json'])
        assert result['added'] == 1 and result['duplicates'] == 1
        assert {str(p.relative_to(old)): p.read_bytes() for p in old.rglob('*') if p.is_file()} == snapshot
        merged = next(Path(result['dir']).rglob('聊天记录.json'))
        data = json.loads(merged.read_text(encoding='utf-8'))
        assert [m['text'] for m in data['messages']] == ['先前文字', '[图片]', '新增消息']
        assert (merged.parent / data['messages'][1]['media']).read_bytes() == b'fake-png'
        assert (old / 'images' / 'sample.png').read_bytes() == b'fake-png'
        with mock.patch('app.core.export.export_chats', side_effect=RuntimeError('synthetic failure')):
            try:
                merge.merge_chat_archive(Store(current), 'wxid_friend', old, base / 'out', ['html'])
                raise AssertionError('failed export accepted')
            except RuntimeError: pass
        assert {str(p.relative_to(old)): p.read_bytes() for p in old.rglob('*') if p.is_file()} == snapshot
        try:
            merge.merge_chat_archive(Store([]), 'different', old, base / 'out', ['html'])
            raise AssertionError('different conversation accepted')
        except ValueError: pass
        bad = Store([]); bad.my_wxid = 'wxid_other'
        try:
            merge.merge_chat_archive(bad, 'wxid_friend', old, base / 'out', ['html'])
            raise AssertionError('different account accepted')
        except ValueError: pass
        assert merge._old_media('../outside.png', old.resolve()) == ''
        assert merge._old_media(str(outside.resolve()), old.resolve()) == ''
        safe = base / 'safe'; safe.mkdir()
        merge.write_merge_sidecar(safe, 'wxid_friend', 'wxid_account',
                                  [message(4, '[图片]', kind='image', media=str(outside), md5='b'*32)])
        assert json.loads((safe / 'messages.json').read_text(encoding='utf-8'))['messages'][0]['media'] == ''
        missing = base / 'missing'; missing.mkdir()
        original_missing = message(5, '[图片]', kind='image', md5='c'*32)
        merge.write_merge_sidecar(missing, 'wxid_friend', 'wxid_account', [original_missing])
        new_media = base / 'new.png'; new_media.write_bytes(b'new-media')
        same_now_available = message(5, '[图片]', kind='image', media=str(new_media), md5='c'*32)
        recovered = merge.merge_chat_archive(Store([same_now_available]), 'wxid_friend', missing, base / 'out', ['json'])
        assert recovered['duplicates'] == 1 and recovered['recovered_media'] == 1
        recovered_json = next(Path(recovered['dir']).rglob('聊天记录.json'))
        recovered_path = json.loads(recovered_json.read_text(encoding='utf-8'))['messages'][0]['media']
        assert (recovered_json.parent / recovered_path).read_bytes() == b'new-media'
        missing_dir = base / 'lost'
        missing_dir.mkdir()
        (missing_dir / 'images').mkdir()
        (missing_dir / 'images' / 'lost.png').write_bytes(b'was-present')
        lost_image = message(6, '[图片]', kind='image', media='images/lost.png', md5='d'*32)
        lost_sticker = message(7, '[表情]', kind='sticker')
        lost_sticker['local_type'] = 47
        lost_sticker['content'] = {'kind': 'sticker', 'md5': 'e'*32}
        merge.write_merge_sidecar(missing_dir, 'wxid_friend', 'wxid_account', [lost_image, lost_sticker])
        (missing_dir / 'images' / 'lost.png').unlink()
        lost_result = merge.merge_chat_archive(Store([]), 'wxid_friend', missing_dir, base / 'out', ['html', 'txt'])
        assert lost_result['missing_images'] == 1 and lost_result['missing_stickers'] == 1
        lost_html = next(Path(lost_result['dir']).rglob('index.html')).read_text(encoding='utf-8')
        assert '[图片文件缺失]' in lost_html and '[表情未下载]' in lost_html
        lost_text = next(Path(lost_result['dir']).rglob('聊天记录.txt')).read_text(encoding='utf-8')
        assert lost_text.count('[媒体文件缺失]') == 2
        saved = json.loads(next(Path(lost_result['dir']).rglob('messages.json')).read_text(encoding='utf-8'))
        assert all(m['media_missing'] for m in saved['messages'])
        assert saved['messages'][0]['text'] == '[图片]'  # identity is not altered
        sticker_old = base / 'sticker-old'; sticker_old.mkdir()
        sticker = message(8, '[表情]', kind='sticker')
        sticker['local_type'] = 47
        sticker['content'] = {'kind':'sticker', 'md5':'f'*32, 'cdnurl':'https://qpic.cn/example'}
        merge.write_merge_sidecar(sticker_old, 'wxid_friend', 'wxid_account', [sticker])
        cached_dir = base / 'sticker-cache'; cached_dir.mkdir()
        sticker_store = Store([]); sticker_store.sticker_dir = str(cached_dir)
        def fake_download(*args, **kwargs):
            (cached_dir / ('f'*32 + '.png')).write_bytes(b'fake-sticker')
            return {'ok': 1}
        with mock.patch('app.core.stickers.download_many', side_effect=fake_download):
            restored = merge.merge_chat_archive(sticker_store, 'wxid_friend', sticker_old, base / 'out', ['txt'], allow_sticker_download=True)
        assert restored['missing_stickers'] == 0
        text = next(Path(restored['dir']).rglob('聊天记录.txt')).read_text(encoding='utf-8')
        assert '[媒体文件缺失]' not in text
        legacy = base / 'legacy'; legacy.mkdir()
        (legacy / '聊天记录.json').write_text(json.dumps({'username': 'wxid_friend', 'count': 1,
                                                         'messages': [original[0]]}), encoding='utf-8')
        try:
            merge.merge_chat_archive(Store([]), 'wxid_friend', legacy, base / 'out', ['html'])
            raise AssertionError('unverified legacy account accepted')
        except ValueError: pass
        r = merge.merge_chat_archive(Store([]), 'wxid_friend', legacy, base / 'out', ['html'], allow_unverified_account=True)
        assert r['account_unverified'] and r['old_count'] == 1
        html_only = base / 'html_only'; html_only.mkdir()
        (html_only / 'index.html').write_text('<p>old</p>', encoding='utf-8')
        try:
            merge.merge_chat_archive(Store([]), 'wxid_friend', html_only, base / 'out', ['html'])
            raise AssertionError('html-only archive accepted')
        except ValueError: pass
    print('merge archive safety tests OK')


if __name__ == '__main__':
    run()
