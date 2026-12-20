// Thin fetch wrapper: bearer token, uniform errors ({code, message, requestId}), 401 -> sign out.
const KEY = 'uacmp.token'
let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }
// 'Keep me signed in' stores the token in localStorage (survives closing the browser); otherwise sessionStorage (ends with the tab).
export const getToken = () => { try { return localStorage.getItem(KEY) || sessionStorage.getItem(KEY) } catch { return null } }
export const setToken = (t, remember = true) => {
  try {
    localStorage.removeItem(KEY); sessionStorage.removeItem(KEY)
    if (t) (remember ? localStorage : sessionStorage).setItem(KEY, t)
  } catch { /* private mode */ }
}

export class ApiError extends Error {
  constructor(status, code, message, requestId) { super(message); this.status = status; this.code = code; this.requestId = requestId }
}

const qs = (params) => {
  const p = new URLSearchParams()
  Object.entries(params || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function request(method, path, { params, body, raw } = {}) {
  const headers = { Accept: 'application/json' }
  const t = getToken()
  if (t) headers.Authorization = `Bearer ${t}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let res
  try {
    res = await fetch(`${path}${qs(params)}`, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  } catch {
    throw new ApiError(0, 'network', 'Cannot reach the server. Check your connection and try again.')
  }
  if (res.status === 204) return null
  if (raw && res.ok) return res
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('json') ? await res.json() : null
  if (!res.ok) {
    const e = data?.error || {}
    if (res.status === 401 && e.code === 'token_expired') onUnauthorized()
    throw new ApiError(res.status, e.code || 'error', e.message || 'Something went wrong. Try again.', e.request_id)
  }
  return data
}

export const api = {
  get: (path, params) => request('GET', path, { params }),
  post: (path, body) => request('POST', path, { body: body ?? {} }),
  put: (path, body) => request('PUT', path, { body }),
  patch: (path, body) => request('PATCH', path, { body }),
  del: (path) => request('DELETE', path),
  async download(path, params, filename) {
    const res = await request('GET', path, { params, raw: true })
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = Object.assign(document.createElement('a'), { href: url, download: filename })
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url)
  },
}
