# -*- coding: utf-8 -*-
"""Synthetic regression: filtering happens before pagination, preparation and export."""
import hashlib
import os
import sqlite3
import sys
import tempfile
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.export import ChatStore, collect_media_ids, export_chats
from app.core import stickers, prepare


def test_filtered_export():
    user = 'wxid_one'
    table = 'Msg_' + hashlib.md5(user.encode()).hexdigest()
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'message'))
        db = sqlite3.connect(os.path.join(td, 'message', 'message_0.db'))
        db.execute('create table Name2Id(rowid integer primary key, user_name text)')
        db.execute('insert into Name2Id values(1, ?)', (user,))
        db.execute(f'create table "{table}" (local_id integer primary key, local_type integer, sort_seq integer, real_sender_id integer, create_time integer, message_content text, packed_info_data blob)')
        rows = [(1, 1, '文字'), (2, 3, '<msg/>'), (3, 47, '<msg><emoji md5="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"/></msg>'), (4, 34, '语音不应出现'), (5, 43, '视频不应出现'), (6, 49, '<msg><appmsg><type>5</type><title>链接不应出现</title></appmsg></msg>'), (7, 49, '<msg><appmsg><type>8</type></appmsg></msg>'), (8, 1, '最后文字')]
        for i, typ, body in rows:
            db.execute(f'insert into "{table}" values (?, ?, ?, 1, ?, ?, NULL)', (i, typ, i, 1700000000 + i, body))
        db.commit(); db.close()
        store = ChatStore(td)
        assert [x['kind'] for x in store.messages(user)] == ['text', 'image', 'sticker', 'sticker', 'text']
        assert [x['kind'] for x in store.messages(user, limit=2)] == ['sticker', 'text']
        ids = collect_media_ids(store, [user])
        assert not ids['voices'] and not ids['videos'] and not ids['links']
        with mock.patch.object(stickers, 'download_many', return_value={'total': 0, 'ok': 0, 'skipped': 0, 'failed': 0, 'files': []}):
            result = export_chats(store, [user], ['html', 'txt'], None, None, os.path.join(td, 'out'))
        assert not result.get('errors'), result
        rendered = []
        for root, dirs, files in os.walk(os.path.join(td, 'out')):
            for name in files:
                if name.endswith(('.html', '.txt')):
                    content = open(os.path.join(root, name), encoding='utf-8').read()
                    rendered.append(content)
                    assert '语音不应出现' not in content and '视频不应出现' not in content and '链接不应出现' not in content
        assert any('最后文字' in content for content in rendered)
        with mock.patch.object(stickers, 'download_many', side_effect=AssertionError('unexpected network')):
            result = export_chats(store, [user], ['json'], None, None,
                                  os.path.join(td, 'text_only'), kinds=['text'])
        assert not result.get('errors'), result
        import json
        with open(result['files'][0], encoding='utf-8') as f:
            exported = json.load(f)
        assert [m['kind'] for m in exported['messages']] == ['text', 'text']
        with mock.patch.object(stickers, 'download_many') as download:
            export_chats(store, [user], ['json'], None, None,
                         os.path.join(td, 'offline'), kinds=['sticker'],
                         allow_sticker_download=False)
            download.assert_not_called()


def test_redirect_blocked():
    with tempfile.TemporaryDirectory() as td:
        with mock.patch.object(stickers.urllib.request, 'build_opener') as build:
            build.return_value.open.side_effect = OSError('redirect')
            assert not stickers.download_one('a'*32, 'https://wxapp.tc.qq.com/a', td)
            handler = build.call_args.args[0]()
            assert handler.redirect_request(None, None, 302, '', {}, 'https://example.com') is None


def test_prepare_options():
    class Store:
        images_dir = 'unused'
        sticker_dir = 'unused'
        def messages(self, _username):
            return [
                {'kind': 'image', 'image_md5': 'a' * 32},
                {'kind': 'sticker', 'content': {'md5': 'b' * 32, 'cdnurl': 'https://wxapp.tc.qq.com/a'}},
            ]
    with mock.patch.object(prepare, 'prepare_images') as images, \
         mock.patch.object(prepare, 'prepare_wxam'), \
         mock.patch.object(stickers, 'download_many') as download:
        prepare.prepare_selected_media(Store(), ['a'], '', '', [], '', kinds=['text'])
        images.assert_not_called()
        download.assert_not_called()
        prepare.prepare_selected_media(Store(), ['a'], '', '', [], '',
                                       kinds=['sticker'], allow_sticker_download=False)
        download.assert_not_called()
        prepare.prepare_selected_media(Store(), ['a'], '', '', [], '',
                                       kinds=['sticker'], allow_sticker_download=True)
        download.assert_called_once()


def test_api_network_opt_in():
    from fastapi.testclient import TestClient
    from app.api.routes import create_app
    client = TestClient(create_app(token='test'), base_url='http://127.0.0.1',
                        headers={'X-Auth-Token': 'test'})
    with mock.patch.object(stickers, 'find_cached', return_value=''), \
         mock.patch.object(stickers, 'download_one', return_value='') as download:
        args = {'account': 'wxid_1234', 'url': 'https://wxapp.tc.qq.com/a'}
        assert client.get('/api/sticker', params=args).status_code == 404
        download.assert_not_called()
        assert client.get('/api/sticker', params={**args, 'allow_download': 'true'}).status_code == 404
        download.assert_called_once()
    assert client.post('/api/export', json={'account': 'x', 'targets': ['x'],
                                            'kinds': []}).status_code == 400
    assert client.post('/api/prepare', json={'account': 'x', 'targets': ['x'],
                                             'kinds': ['voice']}).status_code == 400

if __name__ == '__main__':
    test_filtered_export()
    test_redirect_blocked()
    test_prepare_options()
    test_api_network_opt_in()
    print('filtered export and redirect tests OK')
