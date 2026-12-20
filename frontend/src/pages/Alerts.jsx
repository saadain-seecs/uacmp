import { useState } from 'react'
import UsageTable from '../components/UsageTable'
import { Empty, ErrorState, Modal, PageHead, Pager, TableSkeleton, Tag, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { ago, dateTime } from '../lib/format'

export const kindOf = (a) => (a.kind === 'anomaly' ? ['bad', 'Unusual spend'] : a.threshold >= 100 ? ['bad', `${a.threshold}% reached`] : ['warn', `${a.threshold}% reached`])
const EMAIL = { sent: 'Email sent', failed: 'Email failed', not_configured: 'Email not set up' }

function Records({ alert, onClose }) {
  const q = useData(() => api.get(`/api/v1/alerts/${alert.id}/records`), [alert.id])
  return <Modal wide title="Requests behind this alert" description={alert.message} onClose={onClose}>
    <UsageTable q={q} page={1} size={25} onPage={() => {}} cur="USD" />
    <div className="form-actions"><button className="btn secondary" onClick={onClose}>Close</button></div></Modal>
}

export default function Alerts() {
  const toast = useToast(); const [page, setPage] = useState(1); const [unread, setUnread] = useState(false); const [kind, setKind] = useState(''); const [open, setOpen] = useState(null)
  const q = useData(() => api.get('/api/v1/alerts', { unread, kind, page, page_size: 20 }), [unread, kind, page])
  const mark = async (a) => { try { await api.post(`/api/v1/alerts/${a.id}/read`); q.reload() } catch (e) { toast(e.message, 'bad') } }
  return <>
    <PageHead title="Alerts" actions={<button className="btn secondary" disabled={!q.data?.unread} onClick={async () => { await api.post('/api/v1/alerts/read-all'); toast('All alerts marked as read'); q.reload() }}>Mark all as read</button>}>Warnings when spend reaches a threshold or jumps well above normal. Each threshold fires once per period.</PageHead>
    <div className="periodbar">
      <div className="seg" role="group" aria-label="Show"><button aria-pressed={!unread} onClick={() => { setUnread(false); setPage(1) }}>All</button><button aria-pressed={unread} onClick={() => { setUnread(true); setPage(1) }}>Unread{q.data?.unread ? ` (${q.data.unread})` : ''}</button></div>
      <label className="sr" htmlFor="ak">Kind</label><select id="ak" value={kind} onChange={(e) => { setKind(e.target.value); setPage(1) }} style={{ width: 170 }}><option value="">All kinds</option><option value="threshold">Thresholds</option><option value="anomaly">Unusual spend</option></select></div>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={4} /> : !q.data.items.length ? <Empty title={unread ? 'You are all caught up' : 'No alerts yet'}>Alerts appear here when someone nears a limit or the budget.</Empty> : <>
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Alert</th><th>Message</th><th>When</th><th /></tr></thead><tbody>
        {q.data.items.map((a) => { const [k, l] = kindOf(a); return <tr key={a.id} style={a.read ? { opacity: .7 } : undefined}>
          <td className="nowrap"><Tag kind={k}>{l}</Tag></td><td>{!a.read && <i className="dot" style={{ background: 'var(--amber)', marginRight: 8 }} aria-label="Unread" />}{a.message}<span className="sub">{EMAIL[a.email_status]}</span></td>
          <td className="nowrap muted small" title={dateTime(a.created_at)}>{ago(a.created_at)}</td>
          <td className="right nowrap"><button className="btn ghost sm" onClick={() => setOpen(a)}>View requests</button>{!a.read && <button className="btn ghost sm" onClick={() => mark(a)}>Mark as read</button>}</td></tr> })}</tbody></table></div>
      <Pager page={page} size={20} total={q.data.total} onPage={setPage} /></>}
    {open && <Records alert={open} onClose={() => setOpen(null)} />}
  </>
}
