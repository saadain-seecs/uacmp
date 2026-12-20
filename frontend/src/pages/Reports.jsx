import { useState } from 'react'
import Icon from '../components/Icon'
import { Confirm, Empty, ErrorState, Field, Modal, Notice, PageHead, Skel, Tabs, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { compact, dateLong, iso, money, num, pct, providerName } from '../lib/format'
import { useAuth } from '../auth'

const KINDS = [['daily', 'Daily'], ['weekly', 'Weekly'], ['monthly', 'Monthly']]

function Table({ rows, label, cur }) {
  if (!rows.length) return <p className="muted">No usage in this period.</p>
  return <div className="tablewrap"><table className="ledger"><thead><tr><th>{label}</th><th className="num">Requests</th><th className="num">Input tokens</th><th className="num">Output tokens</th><th className="num">Share</th><th className="num">Cost</th></tr></thead>
    <tbody>{rows.map((r) => <tr key={r.name}><td>{r.name}</td><td className="num">{num(r.requests)}</td><td className="num">{num(r.input_tokens)}</td><td className="num">{num(r.output_tokens)}</td><td className="num">{pct(r.share, 1)}</td><td className="num"><b>{money(r.cost, cur)}</b></td></tr>)}</tbody></table></div>
}

function Schedules() {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/reports/schedules/list'), [])
  const [dlg, setDlg] = useState(false); const [email, setEmail] = useState(''); const [day, setDay] = useState(1); const [del, setDel] = useState(null)
  return <section className="section">
    <div className="section-head"><div><h2>Monthly report by email</h2><p>The previous month's report, as PDF and CSV, sent on the chosen day.</p></div><button className="btn secondary" onClick={() => setDlg(true)}><Icon name="plus" size={16} />Add recipients</button></div>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <Skel h={50} /> : !q.data.items.length ? <Empty title="Nothing scheduled">Add recipients to receive the monthly report automatically.</Empty> :
      <table className="ledger"><thead><tr><th>Recipients</th><th>Sent on day</th><th>Last sent</th><th /></tr></thead><tbody>{q.data.items.map((s) => <tr key={s.id}><td>{s.recipients.join(', ')}</td><td>{s.day_of_month}</td><td className="muted">{s.last_run_at ? dateLong(s.last_run_at) : 'Not yet'}</td><td className="right"><button className="btn ghost sm" onClick={() => setDel(s)}>Remove</button></td></tr>)}</tbody></table>}
    {dlg && <Modal title="Monthly report recipients" description="Separate several addresses with commas." onClose={() => setDlg(false)}>
      <form onSubmit={async (e) => { e.preventDefault(); try { await api.post('/api/v1/reports/schedules', { recipients: email.split(',').map((s) => s.trim()).filter(Boolean), day_of_month: Number(day) }); toast('Schedule saved'); setDlg(false); setEmail(''); q.reload() } catch (x) { toast(x.message, 'bad') } }}>
        <div className="form-grid"><Field label="Email addresses"><input type="text" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="finance@company.com" /></Field><Field label="Send on day of month"><input type="number" min="1" max="28" value={day} onChange={(e) => setDay(e.target.value)} /></Field></div>
        <div className="form-actions"><button type="button" className="btn secondary" onClick={() => setDlg(false)}>Cancel</button><button className="btn">Save schedule</button></div></form></Modal>}
    {del && <Confirm danger title="Remove this schedule?" message="These recipients stop receiving the monthly report." confirmLabel="Remove" onConfirm={async () => { await api.del(`/api/v1/reports/schedules/${del.id}`); toast('Schedule removed'); q.reload() }} onClose={() => setDel(null)} />}
  </section>
}

export default function Reports() {
  const { isAdmin } = useAuth(); const toast = useToast()
  const [kind, setKind] = useState('monthly'); const [ref, setRef] = useState(iso(new Date())); const [busy, setBusy] = useState('')
  const q = useData(() => api.get(`/api/v1/reports/${kind}`, { ref }), [kind, ref])
  const dl = async (fmt) => { setBusy(fmt); try { await api.download(`/api/v1/reports/${kind}`, { ref, format: fmt }, `uacmp-${kind}-${q.data?.start ?? ref}.${fmt}`) } catch (e) { toast(e.message, 'bad') } setBusy('') }
  const r = q.data; const cur = r?.currency || 'USD'
  return <>
    <PageHead title="Reports" actions={<><button className="btn secondary" disabled={!r || !!busy} onClick={() => dl('csv')}><Icon name="download" size={16} />{busy === 'csv' ? 'Preparing…' : 'CSV'}</button><button className="btn" disabled={!r || !!busy} onClick={() => dl('pdf')}><Icon name="download" size={16} />{busy === 'pdf' ? 'Preparing…' : 'PDF'}</button></>}>Cost by provider, model, person and team for a day, week or month, ready to share with finance.</PageHead>
    <div className="periodbar">
      <Tabs value={kind} onChange={setKind} tabs={KINDS} />
      <div style={{ marginLeft: 'auto', marginBottom: 22 }}><label className="sr" htmlFor="rref">Report date</label><input id="rref" type="date" value={ref} max={iso(new Date())} onChange={(e) => e.target.value && setRef(e.target.value)} style={{ width: 160 }} /></div>
    </div>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !r ? <Skel h={320} /> : <>
      <section className="section"><div className="section-head"><h2>{r.title}</h2><p>{dateLong(r.start)} to {dateLong(r.end)}</p></div>
        <div className="figures"><div className="figure"><div className="k">Total cost</div><div className="v">{money(r.summary.cost, cur)}</div></div><div className="figure"><div className="k">Requests</div><div className="v">{num(r.summary.requests)}</div></div><div className="figure"><div className="k">Input tokens</div><div className="v">{compact(r.summary.input_tokens)}</div><div className="d">{num(r.summary.input_tokens)} tokens</div></div><div className="figure"><div className="k">Output tokens</div><div className="v">{compact(r.summary.output_tokens)}</div><div className="d">{num(r.summary.output_tokens)} tokens</div></div></div></section>
      {[['By provider', r.by_provider.map((x) => ({ ...x, name: providerName(x.name) })), 'Provider'], ['By model', r.by_model, 'Model'], ['By person', r.by_user, 'Person'], ['By team', r.by_team, 'Team']].map(([t, rows, l]) => <section className="section" key={t}><div className="section-head"><h2>{t}</h2></div><Table rows={rows} label={l} cur={cur} /></section>)}
      <p className="muted small" style={{ marginTop: 24 }}>Costs are estimates calculated from token usage and the configured prices; they can differ slightly from provider invoices.</p></>}
    {isAdmin && <Schedules />}
  </>
}
