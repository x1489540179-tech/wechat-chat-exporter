"""会话类型筛选与轻量读取：仅使用临时合成数据库。"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.export import ChatStore
from app.core.session_selection import list_sessions


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / 'session').mkdir()
        (root / 'contact').mkdir()
        session = sqlite3.connect(root / 'session' / 'session.db')
        session.execute('create table SessionTable (username text, last_timestamp integer, summary text)')
        session.executemany('insert into SessionTable values (?, ?, ?)', [
            ('alice', 100, 'hello'), ('room@chatroom', 200, 'group'),
            ('gh_news', 150, 'public account'), ('work@openim', 300, 'excluded')])
        session.commit()
        session.close()
        contact = sqlite3.connect(root / 'contact' / 'contact.db')
        contact.execute('create table contact (username text, remark text, nick_name text)')
        contact.execute('insert into contact values (?, ?, ?)', ('alice', 'A', 'Alice'))
        contact.commit()
        contact.close()
        store = ChatStore(str(root))
        events = []
        with patch.object(store, 'table_counts', side_effect=AssertionError('message count scan')):
            all_items = list_sessions(store, 'all', lambda p, m: events.append((p, m)))
            group_items = list_sessions(store, 'group')['sessions']
            single_items = list_sessions(store, 'single')['sessions']
            public_items = list_sessions(store, 'public')['sessions']
        assert [x['username'] for x in all_items['sessions']] == ['room@chatroom', 'gh_news', 'alice']
        assert [x['username'] for x in group_items] == ['room@chatroom']
        assert [x['username'] for x in single_items] == ['alice']
        assert [x['username'] for x in public_items] == ['gh_news']
        assert all(x['count'] is None for x in all_items['sessions'])
        assert events[0][0] == 10 and events[-1][0] == 100
        assert not all_items['warnings']
        try:
            list_sessions(store, 'bad')
            raise AssertionError('invalid type accepted')
        except ValueError:
            pass
        os.remove(store.contact_db)
        assert list_sessions(store)['warnings']
        os.remove(store.session_db)
        try:
            list_sessions(store)
            raise AssertionError('missing session database accepted')
        except FileNotFoundError:
            pass
    print('轻量会话读取及分类测试通过')


if __name__ == '__main__':
    main()
