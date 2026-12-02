"""轻量读取会话列表，避免逐个消息表计算数量。"""
import os


def list_sessions(store, session_type='all', progress=None):
    """按会话类别读取列表；消息数量未知，不视为零。

    以微信会话标识区分群聊、gh_ 公众号和其余非群会话。
    只读 SessionTable 和联系人库，不读取或扫描消息分库。
    """
    if session_type not in ('all', 'group', 'single', 'public'):
        raise ValueError('会话类型无效')
    if not os.path.isfile(store.session_db):
        raise FileNotFoundError('未找到已解密的会话索引，请先建立会话索引')
    if progress:
        progress(10, '正在读取会话索引和联系人…')
    items = store.sessions()
    for item in items:
        item['session_type'] = ('group' if item['is_group'] else
                                'public' if item['username'].startswith('gh_') else 'single')
    if session_type != 'all':
        items = [item for item in items if item['session_type'] == session_type]
    for item in items:
        item['count'] = None
    warnings = []
    if not os.path.isfile(store.contact_db):
        warnings.append('联系人数据库副本不可用，部分会话将显示原始标识。')
    if progress:
        progress(100, f'已读取 {len(items)} 个会话（不预先统计消息数）')
    return {'sessions': items, 'warnings': warnings}
