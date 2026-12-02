"""Exercise cleanup boundaries using disposable synthetic files only."""
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core import privacy


def run():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / 'program'
        data, media = base / 'data' / 'demo', base / 'media' / 'demo'
        source, exports = Path(td) / 'wechat', base / 'exports'
        for directory in (data / 'message', media / 'images', source, exports):
            directory.mkdir(parents=True, exist_ok=True)
        cfg = {'data_dir': str(base / 'data'), 'media_dir': str(base / 'media'),
               'wechat_root': str(source), 'export_dir': str(exports)}
        files = [data / 'keys.json', data / 'message' / 'message_0.db',
                 media / 'images' / 'cached.jpg']
        for file in files:
            file.write_bytes(b'fake')
        marker = data / 'prepared.json'
        marker.write_text('{"targets": []}')
        other = data / 'keep.txt'
        other.write_text('do not delete')
        original = source / 'source.db'
        original.write_bytes(b'original')
        saved = exports / 'saved.html'
        saved.write_bytes(b'export')
        plan = privacy.preview(cfg, base, 'demo')
        assert [plan['groups'][k]['count'] for k in privacy.KINDS] == [1, 1, 1]
        assert plan['groups']['metadata']['files'] == [str(marker)]
        changed = data / 'message' / 'another.db'
        changed.write_bytes(b'new')
        try:
            privacy.clean(cfg, base, 'demo', privacy.KINDS, plan['fingerprint'])
            raise AssertionError('changed plan accepted')
        except ValueError:
            pass
        assert all(p.exists() for p in files)
        changed.unlink()
        for bad in ('../demo', 'C:evil', 'demo/../other', ''):
            try:
                privacy.preview(cfg, base, bad)
                raise AssertionError('invalid folder accepted')
            except ValueError:
                pass
        for key, overlap in [('wechat_root', str(data)), ('export_dir', str(media))]:
            other_cfg = dict(cfg, **{key: overlap})
            try:
                privacy.preview(other_cfg, base, 'demo')
                raise AssertionError('protected path overlap accepted')
            except ValueError:
                pass
        with mock.patch.object(privacy, '_linked', side_effect=lambda p: Path(p) == media / 'images'):
            try:
                privacy.preview(cfg, base, 'demo')
                raise AssertionError('linked path accepted')
            except ValueError:
                pass
        plan = privacy.preview(cfg, base, 'demo')
        result = privacy.clean(cfg, base, 'demo', privacy.KINDS, plan['fingerprint'])
        assert result['removed'] == 4 and not marker.exists()
        assert not any(p.exists() for p in files)
        assert other.exists() and original.exists() and saved.exists()
        for kind in privacy.KINDS:
            marker.write_text('{"targets": []}')
            one = privacy.preview(cfg, base, 'demo', [kind])
            assert one['groups']['metadata']['count'] == 1
            privacy.clean(cfg, base, 'demo', [kind], one['fingerprint'])
            assert not marker.exists(), kind
    print('privacy cleanup boundaries OK')


if __name__ == '__main__':
    run()
