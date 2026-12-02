# -*- coding: utf-8 -*-
"""Diagnostics report is conservative and never includes secret key material."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.diagnostics import build_report


class DiagnosticsTests(unittest.TestCase):
    def test_unknown_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'source' / 'message').mkdir(parents=True)
            (p / 'data').mkdir()
            (p / 'source' / 'message' / 'message_0.db').write_bytes(b'db')
            (p / 'source' / 'message' / 'message_0.db-wal').write_bytes(b'wal')
            report = build_report(p / 'source', p / 'data', ['message/message_0.db'])
            self.assertIsNone(report['wechat_version'])
            self.assertEqual(report['wal']['nonempty_count'], 1)
            self.assertEqual(report['databases']['key_state'], 'missing')
            self.assertIsNone(report['databases']['missing_keys'])
            self.assertIsNone(report['databases']['last_failed'])
            self.assertEqual(report['databases']['missing_copy'], ['message/message_0.db'])
            self.assertIsNone(report['media']['archive']['missing_recorded'])
            self.assertFalse(report['media']['preparation_checked'])

    def test_failure_and_archive_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'source' / 'message').mkdir(parents=True)
            (p / 'data' / 'message').mkdir(parents=True)
            (p / 'out' / 'Chat').mkdir(parents=True)
            (p / 'source' / 'message' / 'message_0.db').write_bytes(b'source')
            (p / 'data' / 'message' / 'message_0.db').write_bytes(b'old')
            (p / 'data' / 'keys.json').write_text(json.dumps({'keys': {'message/message_0.db': {'enc_key': 'SECRET'}}}))
            (p / 'out' / 'manifest.json').write_text(json.dumps({'chats': [{'folder': 'Chat'}]}))
            (p / 'out' / 'Chat' / 'manifest.json').write_text(json.dumps({'missing_media': ['a', 'b']}))
            report = build_report(p / 'source', p / 'data', ['message/message_0.db'],
                                  wechat_version='4.2.0.53',
                                  core_result={'failed_dbs': ['message/message_0.db']},
                                  prepare_result={'images': {'failed': 3}},
                                  export_result={'dir': str(p / 'out'), 'errors': []})
            self.assertEqual(report['databases']['last_failed'], ['message/message_0.db'])
            self.assertEqual(report['databases']['possibly_stale_copy'], ['message/message_0.db'])
            self.assertEqual(report['media']['preparation_errors'][0]['failed'], 3)
            self.assertEqual(report['media']['archive']['missing_recorded'], 2)
            self.assertNotIn('SECRET', json.dumps(report))

    def test_incomplete_or_escaping_manifest_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'manifest.json').write_text(json.dumps({'chats': [{'folder': '../outside'}]}))
            report = build_report(p, p, [], export_result={'dir': str(p)})
            self.assertFalse(report['media']['archive']['available'])
            self.assertIsNone(report['media']['archive']['missing_recorded'])


if __name__ == '__main__':
    unittest.main()
