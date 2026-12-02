"""Integration checks with synthetic folders and stubbed account discovery."""
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from app.api import routes


def main():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / 'program'
        source = Path(td) / 'source'
        for p in (base / 'data' / 'demo', base / 'media' / 'demo', base / 'exports', source):
            p.mkdir(parents=True, exist_ok=True)
        key = base / 'data' / 'demo' / 'keys.json'
        key.write_text('{"keys": {}}', encoding='utf-8')
        original = source / 'source.db'
        original.write_bytes(b'original')
        cfg = {'data_dir': str(base / 'data'), 'media_dir': str(base / 'media'),
               'wechat_root': str(source), 'export_dir': str(base / 'exports')}
        acc = {'folder': 'demo', 'db_dir': str(source), 'base_dir': str(source), 'username': 'demo'}
        with mock.patch.object(routes, 'CONFIG_BASE_DIR', base), \
             mock.patch.object(routes, 'get_account', return_value=acc), \
             mock.patch.object(routes.discovery, 'detect_wechat_version', return_value='4.2.test'):
            app = routes.create_app(token='test')
            app.state.cfg.update(cfg)
            client = TestClient(app, base_url='http://127.0.0.1', headers={'X-Auth-Token': 'test'})
            report = client.get('/api/diagnostics', params={'account': 'demo'})
            assert report.status_code == 200, report.text
            assert report.json()['wechat_version'] == '4.2.test'
            body = {'account': 'demo', 'kinds': ['keys']}
            plan = client.post('/api/privacy/preview', json=body)
            assert plan.status_code == 200, plan.text
            assert plan.json()['groups']['keys']['count'] == 1
            assert client.post('/api/privacy/clean', json={**body, 'fingerprint': 'invalid'}).status_code == 400
            assert key.exists()
            app.state.mgr._active['fake'] = 'running'
            assert client.post('/api/privacy/clean', json={**body, 'fingerprint': plan.json()['fingerprint']}).status_code == 409
            del app.state.mgr._active['fake']
            result = client.post('/api/privacy/clean', json={**body, 'fingerprint': plan.json()['fingerprint']})
            assert result.status_code == 200, result.text
            assert not key.exists() and original.read_bytes() == b'original'
            assert client.post('/api/search', json={'account': 'demo', 'targets': [], 'keyword': 'x'}).status_code == 400
    print('diagnostics and privacy API integration OK')


if __name__ == '__main__':
    main()
