import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Icon from './Icon'

/* ---- toasts ---- */
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((message, kind = 'ok') => {
    const id = Math.random()
    setItems((s) => [...s, { id, message, kind }])
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), kind === 'bad' ? 7000 : 3800)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">{items.map((t) => <div key={t.id} className={`toast ${t.kind === 'bad' ? 'bad' : ''}`}>{t.message}</div>)}</div>
    </ToastCtx.Provider>
  )
}

/* ---- dialog with focus trap ---- */
export function Modal({ title, description, onClose, children, wide, drawer }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const prev = document.activeElement
    const el = ref.current
    const focusables = () => el.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select,textarea,[tabindex]:not([tabindex="-1"])')
    ;(focusables()[0] || el).focus()
    const onKey = (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); onClose() }
      if (e.key === 'Tab') {
        const f = [...focusables()]; if (!f.length) return
        const first = f[0], last = f[f.length - 1]
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
      }
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = ''; prev?.focus?.() }
  }, [onClose])
  return createPortal(
    <div className={`scrim ${drawer ? 'drawer-scrim' : ''}`} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} className={drawer ? 'drawer' : `dialog ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}>
        <h2 id={titleId} style={drawer ? { font: '600 22px var(--display)', letterSpacing: '-.01em' } : undefined}>{title}</h2>
        {description && <p className="muted" style={{ margin: '4px 0 16px' }}>{description}</p>}
        {children}
      </div>
    </div>, document.body)
}

export function Confirm({ title, message, confirmLabel = 'Confirm', danger, onConfirm, onClose }) {
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  return (
    <Modal title={title} description={message} onClose={onClose}>
      <div className="form-actions" style={{ marginTop: 6 }}>
        <button className="btn secondary" onClick={onClose}>Cancel</button>
        <button className={`btn ${danger ? 'danger' : ''}`} disabled={busy} onClick={async () => {
          setBusy(true)
          try { await onConfirm(); onClose() } catch (e) { toast(e.message, 'bad'); setBusy(false) }
        }}>{confirmLabel}</button>
      </div>
    </Modal>
  )
}

/* ---- small building blocks ---- */
export function Field({ label, hint, error, children, htmlFor }) {
  const id = useId()
  const child = children && children.type && typeof children.type === 'string' ? { ...children, props: { ...children.props, id: htmlFor || id } } : children
  return (
    <div className="field">
      <label htmlFor={htmlFor || id}>{label}</label>
      {child}
      {hint && !error && <span className="hint">{hint}</span>}
      {error && <span className="err" role="alert">{error}</span>}
    </div>
  )
}
export const Notice = ({ kind = 'info', children, icon }) => (
  <div className={`notice ${kind}`} role={kind === 'bad' ? 'alert' : undefined}><Icon name={icon || (kind === 'ok' ? 'check' : kind === 'info' ? 'info' : 'alert')} />
    <div>{children}</div></div>
)
export const Tag = ({ kind = '', children }) => <span className={`tag ${kind}`}>{children}</span>
export const Empty = ({ title, children, action }) => <div className="empty"><b>{title}</b><div>{children}</div>{action && <div style={{ marginTop: 14 }}>{action}</div>}</div>
export const Skel = ({ w = '100%', h = 14, style }) => <span className="skel" style={{ width: w, height: h, ...style }} />
export function TableSkeleton({ rows = 6, cols = 5 }) {
  return <div aria-busy="true" aria-label="Loading">{Array.from({ length: rows }, (_, i) => (
    <div key={i} style={{ display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 16, padding: '13px 0', borderBottom: '1px solid var(--rule-soft)' }}>
      {Array.from({ length: cols }, (_, j) => <Skel key={j} w={`${55 + ((i * 7 + j * 13) % 40)}%`} />)}</div>))}</div>
}
export function ErrorState({ error, onRetry }) {
  return <Notice kind="bad"><b>Could not load this.</b> {error?.message} {onRetry && <button className="btn sm secondary" style={{ marginLeft: 8 }} onClick={onRetry}>Try again</button>}</Notice>
}
export function Tabs({ tabs, value, onChange }) {
  return <div className="tabs" role="tablist">{tabs.map(([k, label]) => <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}>{label}</button>)}</div>
}
export function Meter({ value, max = 100, tone }) {
  const p = Math.max(0, Math.min(100, (value / max) * 100))
  const t = tone || (value / max >= 1 ? 'bad' : value / max >= 0.8 ? 'warn' : '')
  return <div className={`meter ${t}`} role="meter" aria-valuenow={Math.round(p)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${p}%` }} /></div>
}
export function PageHead({ title, children, actions }) {
  useEffect(() => { document.title = `${title} · UACMP` }, [title])
  return <header className="page-head"><div><h1>{title}</h1>{children && <p>{children}</p>}</div>{actions && <div className="actions">{actions}</div>}</header>
}
export function Pager({ page, size, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="pager"><span>{total === 0 ? 'No results' : `${(page - 1) * size + 1}–${Math.min(total, page * size)} of ${total.toLocaleString('en-US')}`}</span>
      <span className="actions"><button className="btn sm secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <button className="btn sm secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button></span></div>
  )
}
export function CopyButton({ text, label = 'Copy' }) {
  const [done, setDone] = useState(false)
  return <button className="btn sm secondary" onClick={async () => { try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1800) } catch { /* ignore */ } }}>
    <Icon name={done ? 'check' : 'copy'} size={15} />{done ? 'Copied' : label}</button>
}
