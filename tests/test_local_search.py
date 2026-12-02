# -*- coding: utf-8 -*-
import hashlib
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.export import ChatStore
from app.core.search import search_text


def make_db(path, users):
    db = sqlite3.connect(path)
    db.execute('create table Name2Id(rowid integer primary key, user_name text)')
    db.execute("insert into Name2Id values(1, 'sender')")
    for user, rows in users.items():
        table = 'Msg_' + hashlib.md5(user.encode()).hexdigest()
        db.execute(f'create table "{table}" (local_id integer, local_type integer, '
                   'sort_seq integer, real_sender_id integer, create_time integer, '
                   'message_content text, packed_info_data blob)')
        db.executemany(f'insert into "{table}" values(?, ?, ?, 1, ?, ?, NULL)', rows)
    db.commit()
    db.close()


class SearchTests(unittest.TestCase):
    def test_selected_conversations_shards_dedup_and_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'message').mkdir()
            first = [(1, 1, 1, 100, 'Alpha original'),
                     (2, 1, 2, 200, 'alpha middle'),
                     (4, 34, 4, 400, 'alpha voice')]
            second = [(2, 1, 2, 200, 'alpha middle'),
                      (3, 1, 3, 300, 'ALPHA newest')]
            make_db(root / 'message' / 'message_0.db',
                    {'person': first, 'other': [(9, 1, 9, 900, 'alpha private')]})
            make_db(root / 'message' / 'message_1.db', {'person': second})
            report = search_text(ChatStore(tmp), ['person'], 'ALpha', limit=2)
            self.assertTrue(report['truncated'])
            self.assertEqual([x['local_id'] for x in report['results']], [3, 2])
            self.assertEqual([x['username'] for x in report['results']], ['person', 'person'])
            self.assertEqual(report['results'][0]['ts'], 300)
            self.assertEqual(report['results'][0]['sort_seq'], 3)
            self.assertEqual(report['errors'], [])
            all_results = search_text(ChatStore(tmp), ['person'], 'alpha', limit=10)
            self.assertFalse(all_results['truncated'])
            self.assertEqual(len(all_results['results']), 3)

    def test_validation_and_corrupt_database_are_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'message').mkdir()
            (root / 'message' / 'message_0.db').write_bytes(b'not sqlite')
            store = ChatStore(tmp)
            with self.assertRaises(ValueError):
                search_text(store, ['person'], ' ')
            with self.assertRaises(ValueError):
                search_text(store, [], 'test')
            with self.assertRaises(ValueError):
                search_text(store, ['person'], 'test', 201)
            result = search_text(store, ['person'], 'test')
            self.assertEqual(result['results'], [])
            self.assertTrue(result['errors'])


if __name__ == '__main__':
    unittest.main()
