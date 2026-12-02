# -*- coding: utf-8 -*-
"""Generate self-contained HTML pages grouped by the local date of each message.

Pages are siblings of the requested main HTML file. This is intentional: the
existing renderer's relative media paths continue to resolve on every page.
No JavaScript, network connection, or mutation of the original records is needed.
"""
from collections import defaultdict
from datetime import datetime
import html
from pathlib import Path
from urllib.parse import quote


def _day(message):
    # Match the displayed local date: do not interpret timestamps in another
    # timezone or derive a date from an invalid display string.
    value = str(message.get('time') or '')[:10]
    try:
        return value if datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d') == value else ''
    except ValueError:
        return ''


def _link(name):
    return html.escape(quote(name, safe=''), quote=True)


def write_daily_html(path, title, msgs, uri_fn=None):
    """Render one offline page per message date and return their paths.

    The first page has exactly ``path``; other pages share its directory and
    include its filename stem so parallel flat exports never share page names.
    Records with missing/invalid dates remain visible in a separate final page.
    """
    # Import lazily so the original renderer can call this module safely.
    from app.core.export import write_html

    output = Path(path)
    days = defaultdict(list)
    for msg in msgs:
        days[_day(msg)].append(msg)
    if not days:
        write_html(str(output), title, [], uri_fn)
        return [str(output)]

    ordered = sorted((key for key in days if key)) + ([''] if '' in days else [])
    paths = [output if i == 0 else output.with_name(
        f'{output.stem}_date_{key or "unknown"}{output.suffix}')
        for i, key in enumerate(ordered)]
    labels = [key or '日期未知' for key in ordered]
    links = [f'<li><a href="{_link(p.name)}">{html.escape(label)}（{len(days[key])} 条）</a></li>'
             for key, label, p in zip(ordered, labels, paths)]
    directory = ''.join(links)
    total = len(msgs)
    directory_path = output.with_name(f'{output.stem}_dates{output.suffix}')
    # Write the date directory once, avoiding quadratic duplication for chats
    # spanning many years. It remains usable when scripts are disabled.
    directory_path.write_text(
        '<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">'
        f'<title>{html.escape(title)} · 日期目录</title>'
        '<style>body{font-family:"Microsoft YaHei",sans-serif;background:#f2f3f5;'
        'color:#203b35;padding:20px}main{max-width:900px;margin:auto;background:#fff;'
        'border-radius:10px;padding:24px}li{margin:9px 0}a{color:#126b47}'
        'a:focus-visible{outline:3px solid #2a9d67;outline-offset:3px}</style></head>'
        f'<body><main><h1>{html.escape(title)} · 日期目录</h1>'
        f'<p>共 {total} 条消息，{len(ordered)} 个日期分组。</p>'
        f'<ul>{directory}</ul></main></body></html>', encoding='utf-8')

    for i, (key, page) in enumerate(zip(ordered, paths)):
        write_html(str(page), title, days[key], uri_fn)
        previous = (f'<a rel="prev" href="{_link(paths[i-1].name)}">← 上一日期</a>'
                    if i else '<span aria-disabled="true">← 上一日期</span>')
        following = (f'<a rel="next" href="{_link(paths[i+1].name)}">下一日期 →</a>'
                     if i + 1 < len(paths) else '<span aria-disabled="true">下一日期 →</span>')
        nav = (f'<nav aria-label="按日期翻页" class="date-nav">{previous}'
               f'<strong>{html.escape(labels[i])} · {i + 1}/{len(paths)}</strong>{following}'
               f'<span>本页 {len(days[key])} 条 · 共 {total} 条</span>'
               f'<a href="{_link(directory_path.name)}">选择日期</a></nav>')
        style = ('<style>.date-nav{max-width:900px;margin:0 auto 20px;padding:12px;'
                 'display:flex;align-items:center;gap:14px;flex-wrap:wrap;background:#fff;'
                 'border-radius:10px;color:#285c45}.date-nav a{color:#126b47;text-decoration:underline}'
                 '.date-nav [aria-disabled=true]{color:#777}.date-nav details{margin-left:auto}'
                 '.date-nav ul{max-height:240px;overflow:auto;padding-left:22px}'
                 '.date-nav li{margin:7px 0}.date-nav :focus-visible{outline:3px solid #2a9d67;'
                 'outline-offset:3px}</style>')
        rendered = page.read_text(encoding='utf-8')
        if '</h2>' not in rendered or '</head>' not in rendered:
            raise ValueError('无法为导出的 HTML 添加日期导航')
        rendered = rendered.replace('</head>', style + '</head>', 1)
        rendered = rendered.replace('</h2>', '</h2>' + nav, 1)
        page.write_text(rendered, encoding='utf-8')
    return [str(p) for p in paths] + [str(directory_path)]
