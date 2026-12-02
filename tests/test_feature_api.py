"""API contract checks with stubbed accounts and no real chat data."""
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.api import routes


def main():
    account = {'folder': 'fake', 'db_dir': 'fake', 'base_dir': 'fake', 'username': 'fake'}
    with mock.patch.object(routes, 'get_account', return_value=account), \
         mock.patch.object(routes, 'make_store', return_value=object()), \
         mock.patch.object(routes.session_selection, 'list_sessions', return_value={'sessions': [], 'warnings': []}) as listing, \
         mock.patch.object(routes.merge, 'merge_chat_archive', return_value={'dir': 'fake', 'files': ['fake'], 'errors': []}) as combine, \
         mock.patch.object(routes.os.path, 'isdir', return_value=True):
        app = routes.create_app(token='test')
        client = TestClient(app, base_url='http://127.0.0.1', headers={'X-Auth-Token': 'test'})
        assert client.post('/api/sessions/refresh', json={'account':'fake','session_type':'bad'}).status_code == 400
        public_session = client.post('/api/sessions/refresh', json={'account':'fake','session_type':'public'})
        assert public_session.status_code == 200
        for _ in range(100):
            result = client.get('/api/jobs/' + public_session.json()['job']).json()
            if result['status'] != 'running': break
            time.sleep(.01)
        assert result['status'] == 'done', result
        assert listing.call_args.args[1] == 'public'
        session = client.post('/api/sessions/refresh', json={'account':'fake','session_type':'group'}).json()['job']
        for _ in range(100):
            result = client.get('/api/jobs/' + session).json()
            if result['status'] != 'running': break
            time.sleep(.01)
        assert result['status'] == 'done', result
        assert listing.call_args.args[1] == 'group'
        assert client.post('/api/merge', json={'account':'fake','targets':['a','b'],'archive_dir':'fake'}).status_code == 400
        job = client.post('/api/merge', json={'account':'fake','targets':['a'],'archive_dir':'fake','formats':['html'],'allow_unverified_account': True}).json()['job']
        for _ in range(100):
            result = client.get('/api/jobs/' + job).json()
            if result['status'] != 'running': break
            time.sleep(.01)
        assert result['status'] == 'done', result
        assert combine.call_args.kwargs['allow_unverified_account'] is True
    print('session and merge API integration OK')


if __name__ == '__main__':
    main()
