# -*- coding: utf-8 -*-
"""按所选会话准备媒体数据（五步流程的第 4 步）"""
from app.core import links, stickers
from app.core.export import collect_media_ids
from app.core.media import (default_workers, prepare_images, prepare_voices,
                            prepare_video_playback, prepare_wxam)


def _sub_progress(progress, start, end):
    """把子阶段进度映射到 [start, end]。

    子阶段回调有两种约定：媒体函数用 0-1 的比例，视频转码用 0-100 的百分比；
    这里统一归一化，避免进度条长时间停在阶段起点。
    """
    def cb(p, m=''):
        if not progress:
            return
        frac = p if p <= 1 else p / 100
        frac = max(0.0, min(1.0, frac))
        progress(int(start + (end - start) * frac), m)
    return cb


def prepare_selected_media(store, targets, attach_dir, wxid, codes, ffmpeg,
                           workers=None, progress=None, kinds=None,
                           allow_sticker_download=False):
    """只处理 targets 中实际引用的图片 / 语音 / 视频。

    返回各类媒体的统计结果，单个阶段失败不会中断其它阶段。
    """
    workers = workers or default_workers()
    progress = progress or (lambda p, m='': None)
    stats = {}

    progress(0, '正在解析所选会话...')
    ids = collect_media_ids(store, targets, _sub_progress(progress, 0, 15), kinds=kinds)
    stats['selected'] = {
        'images': len(ids['images']),
        'voices': len(ids['voices']),
        'videos': len(ids['videos']),
        'stickers': len(ids.get('stickers') or {}),
        'links': len(ids.get('links') or {}),
    }

    if ids['images']:
        try:
            stats['images'] = prepare_images(
                attach_dir, store.images_dir, wxid, codes, workers=workers,
                only_md5s=ids['images'], progress=_sub_progress(progress, 25, 48))
        except Exception as e:  # noqa: BLE001
            stats['images'] = {'error': str(e)}
        try:
            stats['wxam'] = prepare_wxam(
                store.images_dir, workers=workers, only_md5s=ids['images'],
                progress=_sub_progress(progress, 48, 60), ffmpeg=ffmpeg)
        except Exception as e:  # noqa: BLE001
            stats['wxam'] = {'error': str(e)}
    else:
        stats['images'] = {'total': 0, 'ok': 0, 'skipped': 0, 'failed': 0}
        stats['wxam'] = {'total': 0, 'ok': 0, 'skipped': 0, 'failed': 0}
        progress(48, '所选会话没有图片')

    # 表情：本地缓存是加密格式，按消息里的腾讯 CDN 地址下载并缓存
    sticker_tasks = (ids.get('stickers') or {}).items()
    if sticker_tasks and allow_sticker_download:
        progress(60, '正在下载表情...')
        try:
            stats['stickers'] = stickers.download_many(
                [(md5, url) for md5, url in sticker_tasks],
                store.sticker_dir, workers=workers,
                progress=lambda done, total: progress(
                    60 + int(done / max(total, 1) * 10),
                    f'表情 {done}/{total}'))
        except Exception as e:  # noqa: BLE001
            stats['stickers'] = {'error': str(e)}
    else:
        stats['stickers'] = {'total': 0, 'ok': 0, 'skipped': 0, 'failed': 0}
    progress(70, '表情处理完成')

    progress(100, '所选图片和表情处理完成')
    return stats
