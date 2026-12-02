const TOKEN = new URLSearchParams(window.location.search).get('token') || ''

function authHeaders(): Record<string, string> {
  return TOKEN ? { 'X-Auth-Token': TOKEN } : {}
}

/** 媒体文件直链（img/video/audio 无法带请求头，令牌走查询参数） */
export function fileUrl(path: string) {
  const base = '/api/file?path=' + encodeURIComponent(path)
  return TOKEN ? base + '&token=' + encodeURIComponent(TOKEN) : base
}

/** 表情直链：未缓存时后端会按消息 CDN 地址下载并缓存 */
export function stickerUrl(account: string, md5: string, url = '', allowDownload = false) {
  let base =
    '/api/sticker?account=' +
    encodeURIComponent(account) +
    '&md5=' +
    encodeURIComponent(md5 || '') +
    '&url=' +
    encodeURIComponent(url || '')
  if (allowDownload) base += '&allow_download=true'
  if (TOKEN) base += '&token=' + encodeURIComponent(TOKEN)
  return base
}

async function request(path: string, options: RequestInit = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    ...options,
  })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const body = await res.json()
      msg = body.detail || JSON.stringify(body)
    } catch {
      /* ignore */
    }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  bootstrap: () => request('/api/bootstrap'),
  setConfig: (body: any) => request('/api/config', { method: 'POST', body: JSON.stringify(body) }),
  pickFolder: (purpose: 'wechat' | 'archive' = 'wechat') =>
    request('/api/pick-folder', { method: 'POST', body: JSON.stringify({ purpose }) }),
  locateWechat: () => request('/api/locate-wechat', { method: 'POST' }),
  startKeys: (account: string) =>
    request('/api/keys', { method: 'POST', body: JSON.stringify({ account }) }),
  startCore: (account: string, coreOnly = false) =>
    request('/api/core', { method: 'POST', body: JSON.stringify({ account, core_only: coreOnly }) }),
  prepare: (account: string, targets: string[], kinds: string[], allowStickerDownload: boolean, workers?: number) =>
    request('/api/prepare', {
      method: 'POST',
      body: JSON.stringify({ account, targets, workers, kinds, allow_sticker_download: allowStickerDownload }),
    }),
  startDecrypt: (account: string) =>
    request('/api/decrypt', { method: 'POST', body: JSON.stringify({ account }) }),
  startMedia: (
    account: string,
    images = true,
    hevc = true,
    voices = true,
    videos = true,
    workers?: number,
  ) =>
    request('/api/media', {
      method: 'POST',
      body: JSON.stringify({ account, images, hevc, voices, videos, workers }),
    }),
  sessions: (account: string) =>
    request('/api/sessions?account=' + encodeURIComponent(account)),
  refreshSessions: (account: string, sessionType: 'all' | 'group' | 'single' | 'public' = 'all') =>
    request('/api/sessions/refresh', {
      method: 'POST',
      body: JSON.stringify({ account, session_type: sessionType }),
    }),
  chat: (
    account: string,
    username: string,
    limit = 100,
    before?: number,
    beforeId?: number,
    beforeSort?: number,
  ) =>
    request(
      `/api/chat?account=${encodeURIComponent(account)}&username=${encodeURIComponent(
        username,
      )}&limit=${limit}` +
        (before !== undefined ? `&before=${before}` : '') +
        (beforeId !== undefined ? `&before_id=${beforeId}` : '') +
        (beforeSort !== undefined ? `&before_sort=${beforeSort}` : ''),
    ),
  diagnostics: (account: string) =>
    request('/api/diagnostics?account=' + encodeURIComponent(account)),
  privacyPreview: (account: string, kinds: string[]) =>
    request('/api/privacy/preview', { method: 'POST', body: JSON.stringify({ account, kinds }) }),
  privacyClean: (account: string, kinds: string[], fingerprint: string) =>
    request('/api/privacy/clean', { method: 'POST', body: JSON.stringify({ account, kinds, fingerprint }) }),
  searchText: (account: string, targets: string[], keyword: string, limit = 100) =>
    request('/api/search', { method: 'POST', body: JSON.stringify({ account, targets, keyword, limit }) }),
  gallery: (account: string, username: string, offset = 0, limit = 60) =>
    request('/api/gallery?account=' + encodeURIComponent(account) +
      '&username=' + encodeURIComponent(username) + '&offset=' + offset + '&limit=' + limit),
  startExport: (body: any) =>
    request('/api/export', { method: 'POST', body: JSON.stringify(body) }),
  startMerge: (body: any) =>
    request('/api/merge', { method: 'POST', body: JSON.stringify(body) }),
  job: (id: string) => request('/api/jobs/' + id),
  cancelJob: (id: string) =>
    request('/api/jobs/' + id + '/cancel', { method: 'POST' }),
  openFolder: (path: string) =>
    request('/api/open-folder', { method: 'POST', body: JSON.stringify({ path }) }),
  openPath: (path: string) =>
    request('/api/open-path', { method: 'POST', body: JSON.stringify({ path }) }),
  openUrl: (url: string) =>
    request('/api/open-url', { method: 'POST', body: JSON.stringify({ url }) }),
}

export async function waitJob(
  id: string,
  onTick?: (job: any) => void,
  interval = 500,
): Promise<any> {
  // eslint-disable-next-line no-constant-condition
  while (true) {
    const job = await api.job(id)
    onTick?.(job)
    if (job.status === 'done' || job.status === 'cancelled') return job
    if (job.status === 'error') throw new Error(job.error || '任务失败')
    await new Promise((r) => setTimeout(r, interval))
  }
}
