"""Gallery checks with synthetic records, no user data and no network."""
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.gallery import list_gallery
from app.core.export import ChatStore
import hashlib
import sqlite3


def run():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        db_dir, images, stickers = root / 'data' / 'message', root / 'images', root / 'stickers'
        for p in (db_dir, images, stickers):
            p.mkdir(parents=True)
        username = 'wxid_demo'
        table = 'Msg_' + hashlib.md5(username.encode()).hexdigest()
        db = sqlite3.connect(db_dir / 'message_0.db')
        db.execute('create table Name2Id(rowid integer primary key, user_name text)')
        db.execute('insert into Name2Id values(1, ?)', (username,))
        db.execute(f'create table "{table}" (local_id integer, local_type integer, sort_seq integer, real_sender_id integer, create_time integer, message_content text, packed_info_data blob)')
        rows = [(1, 1, 1, 1, 100, '文字', None),
                (2, 3, 2, 1, 101, '<msg md5="' + 'a'*32 + '"/>', None),
                (3, 47, 3, 1, 102, '<msg><emoji md5="' + 'b'*32 + '"/></msg>', None),
                (4, 3, 4, 1, 103, '<msg md5="' + 'c'*32 + '"/>', None)]
        db.executemany(f'insert into "{table}" values(?,?,?,?,?,?,?)', rows)
        db.commit(); db.close()
        (images / ('a'*32 + '_t.jpg')).write_bytes(b'fake-image')
        (stickers / ('b'*32 + '.gif')).write_bytes(b'fake-gif')
        store = ChatStore(str(root / 'data'), str(images), sticker_dir=str(stickers))
        with mock.patch('urllib.request.urlopen', side_effect=AssertionError('network forbidden')):
            first = list_gallery(store, username, offset=0, limit=2)
            second = list_gallery(store, username, offset=first['next_offset'], limit=2)
        assert first['total'] == 3 and first['has_more']
        assert first['items'][0]['missing'] and not first['items'][0]['media']
        assert first['items'][1]['kind'] == 'sticker' and not first['items'][1]['missing']
        assert len(second['items']) == 1 and second['items'][0]['thumbnail']
        assert not second['has_more']
        assert list_gallery(store, username, kinds=['image'])['total'] == 2
        for kw in ({'limit': 101}, {'offset': -1}, {'kinds': []}, {'kinds': ['text']}):
            try:
                list_gallery(store, username, **kw)
                raise AssertionError('invalid argument accepted')
            except ValueError:
                pass
        # Even if a malformed store claims a file outside the cache, it is hidden.
        class FakeStore:
            images_dir = str(images)
            sticker_dir = str(stickers)
            def messages(self, _username):
                return [{'kind': 'image', 'media': str(root / 'outside.jpg')}]
        (root / 'outside.jpg').write_bytes(b'private')
        item = list_gallery(FakeStore(), username)['items'][0]
        assert item['missing'] and not item['media']
    print('gallery synthetic tests OK')


if __name__ == '__main__':
    run()
