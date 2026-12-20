const CUR = { USD: '$', PKR: 'Rs ', EUR: '€', GBP: '£' }
export const sym = (c) => CUR[c] ?? `${c} `

export function money(v, cur = 'USD', { decimals } = {}) {
  const n = Number(v ?? 0)
  const d = decimals ?? (Math.abs(n) >= 100 ? 0 : Math.abs(n) >= 1 ? 2 : Math.abs(n) === 0 ? 2 : n < 0.01 ? 6 : 4)
  return `${n < 0 ? '−' : ''}${sym(cur)}${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}`
}
export const moneyExact = (v, cur) => `${sym(cur)}${Number(v).toLocaleString('en-US', { minimumFractionDigits: 6, maximumFractionDigits: 8 })}`
export const num = (v) => Number(v ?? 0).toLocaleString('en-US')
export function compact(v) {
  const n = Number(v ?? 0)
  if (n >= 1e9) return `${(n / 1e9).toFixed(n >= 1e10 ? 0 : 1)}B`
  if (n >= 1e6) return `${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)}M`
  if (n >= 1e3) return `${(n / 1e3).toFixed(n >= 1e4 ? 0 : 1)}K`
  return String(Math.round(n))
}
export const pct = (v, d = 0) => `${Number(v ?? 0).toFixed(d)}%`
const fmt = (o) => new Intl.DateTimeFormat('en-GB', o)
export const dateShort = (s) => fmt({ day: 'numeric', month: 'short' }).format(new Date(s.length === 10 ? `${s}T00:00:00` : s))
export const dateLong = (s) => fmt({ day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(s.length === 10 ? `${s}T00:00:00` : s))
export const dateTime = (s) => fmt({ day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(s))
export function ago(s) {
  const m = Math.round((Date.now() - new Date(s).getTime()) / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.round(h / 24)
  return d < 30 ? `${d} d ago` : dateLong(s)
}
export const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
export const PROVIDERS = { openai: { name: 'OpenAI', color: '#0F5C5C' }, gemini: { name: 'Gemini', color: '#4C6EF5' }, deepseek: { name: 'DeepSeek', color: '#E08A1E' } }
export const providerName = (p) => PROVIDERS[p]?.name ?? p
export const providerColor = (p) => PROVIDERS[p]?.color ?? '#6B7B78'
export const MODEL_SHADES = ['#0F5C5C', '#4C6EF5', '#E08A1E', '#7A4FB5', '#2E8B6E', '#B5483A', '#3C8DAD', '#8A8F3C']
export const ROLE = { administrator: 'Administrator', member: 'Member', viewer: 'Viewer' }
