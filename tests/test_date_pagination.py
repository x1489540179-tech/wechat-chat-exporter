"""Date paging must preserve messages and offline links without JavaScript."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from html.parser import HTMLParser

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.date_pagination import write_daily_html


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []
        self.images = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a' and 'href' in a:
            self.hrefs.append(a['href'])
        if tag == 'img' and 'src' in a:
            self.images.append(a['src'])


def msg(time, kind, text, media=''):
    return {'time': time, 'kind': kind, 'text': text, 'sender': '小明',
            'media': media, 'content': {}}


class DatePagingTests(unittest.TestCase):
    def test_multi_day_offline_navigation_and_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'images').mkdir()
            (root / 'images' / '一.png').write_bytes(b'fake')
            rows = [msg('2025-01-01 10:00:00', 'text', '第一天'),
                    msg('2025-01-01 10:01:00', 'image', '[图片]', 'original'),
                    msg('2025-01-02 12:00:00', 'sticker', '[表情]', 'emoji'),
                    msg('2025-01-03 12:00:00', 'image', '图片已过期'),
                    msg('日期无效', 'text', '未知日期内容')]
            path = root / 'index.html'
            pages = write_daily_html(path, '<测试>', rows,
                                     lambda p: 'images/%E4%B8%80.png' if p == 'original' else '')
            self.assertEqual(len(pages), 5)  # four day pages plus the date directory
            content = [Path(p).read_text(encoding='utf-8') for p in pages]
            self.assertIn('第一天', content[0])
            self.assertNotIn('未知日期内容', content[0])
            self.assertIn('[表情未下载]', content[1])
            self.assertIn('图片已过期', content[2])
            self.assertIn('未知日期内容', content[3])
            self.assertIn('日期目录', content[4])
            self.assertIn('&lt;测试&gt;', content[0])
            for page in pages:
                parser = Links()
                parser.feed(Path(page).read_text(encoding='utf-8'))
                for href in parser.hrefs:
                    if not href.startswith(('http:', 'https:', 'mailto:')):
                        self.assertTrue((root / unquote(href)).is_file(), href)
                for image in parser.images:
                    self.assertTrue((root / unquote(image)).is_file(), image)
            self.assertIn('aria-label="按日期翻页"', content[0])

    def test_empty_and_flat_export_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(write_daily_html(root / 'empty.html', '空', []), [str(root / 'empty.html')])
            rows = [msg('2025-01-01 10:00:00', 'text', 'A'), msg('2025-01-02 10:00:00', 'text', 'B')]
            first = write_daily_html(root / 'chat_a.html', 'A', rows)
            second = write_daily_html(root / 'chat_b.html', 'B', rows)
            self.assertTrue(set(first).isdisjoint(second))
            self.assertTrue(all(os.path.isfile(p) for p in first + second))


if __name__ == '__main__':
    unittest.main()
