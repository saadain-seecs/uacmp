import { useState } from 'react'
import { Empty, ErrorState, Modal, PageHead, Pager, TableSkeleton } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { dateTime } from '../lib/format'

const LABEL = {
  'user.create': 'Created a user', 'user.update': 'Changed a user', 'user.deactivate': 'Deactivated a user', 'user.reactivate': 'Reactivated a user', 'user.password_reset': 'Reset a password', 'user.model_access': 'Changed model access',
  'team.create': 'Created a team', 'team.update': 'Renamed a team', 'provider_key.add': 'Added a provider key', 'provider_key.replace': 'Replaced a provider key', 'provider_key.delete': 'Removed a provider key',
  'model.create': 'Added a model', 'model.enable': 'Enabled a model', 'model.disable': 'Disabled a model', 'price.create': 'Set a price', 'price.recalculate': 'Recalculated past costs',
  'plan.create': 'Created a plan', 'plan.update': 'Changed a plan', 'plan.delete': 'Deleted a plan', 'plan.assign': 'Assigned a plan', 'credit.grant': 'Granted credit', 'limit.set': 'Set a spending limit', 'org.budget': 'Changed the monthly budget',
  'gateway_key.create': 'Created an API key', 'gateway_key.revoke': 'Revoked an API key', 'report_schedule.create': 'Scheduled a report', 'report_schedule.delete': 'Removed a report schedule',
}
const GROUPS = [['', 'All actions'], ['user', 'People'], ['provider_key', 'Provider keys'], ['model', 'Models'], ['price', 'Prices'], ['plan', 'Plans'], ['credit', 'Credits'], ['limit', 'Limits'], ['org', 'Budget'], ['gateway_key', 'API keys']]

export default function Audit() {
  const [page, setPage] = useState(1); const [action, setAction] = useState(''); const [open, setOpen] = useState(null)
  const q = useData(() => api.get('/api/v1/audit-log', { action, page, page_size: 25 }), [action, page])
  return (
    <>
      <PageHead title="Audit log">A permanent record of every administrative change. Entries cannot be edited or deleted, and secrets are never written to it.</PageHead>
      <div className="periodbar"><label className="sr" htmlFor="a-act">Action</label>
        <select id="a-act" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }} style={{ width: 200 }}>{GROUPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={4} /> : !q.data.items.length ? <Empty title="No entries">Nothing has been recorded for this filter.</Empty> : <>
        <div className="tablewrap"><table className="ledger"><thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th></tr></thead>
          <tbody>{q.data.items.map((r) => (
            <tr key={r.id} className="clickable" tabIndex={0} onClick={() => setOpen(r)} onKeyDown={(e) => e.key === 'Enter' && setOpen(r)}>
              <td className="nowrap">{dateTime(r.created_at)}</td><td>{r.actor_name}</td><td><b style={{ fontWeight: 600 }}>{LABEL[r.action] || r.action}</b><span className="sub mono">{r.action}</span></td>
              <td className="muted small">{r.details ? Object.entries(r.details).slice(0, 3).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v.join(' → ') : String(v)}`).join(' · ') : '—'}</td></tr>))}</tbody></table></div>
        <Pager page={page} size={25} total={q.data.total} onPage={setPage} /></>}
      {open && <Modal drawer title={LABEL[open.action] || open.action} onClose={() => setOpen(null)}>
        <dl className="kv" style={{ marginTop: 16 }}><dt>When</dt><dd>{dateTime(open.created_at)}</dd><dt>Who</dt><dd>{open.actor_name}</dd><dt>Action</dt><dd className="mono">{open.action}</dd><dt>Target</dt><dd>{open.target_type ? `${open.target_type} #${open.target_id}` : '—'}</dd></dl>
        <pre className="code" style={{ marginTop: 16 }}>{JSON.stringify(open.details ?? {}, null, 2)}</pre>
        <div className="form-actions"><button className="btn secondary" onClick={() => setOpen(null)}>Close</button></div></Modal>}
    </>
  )
}
