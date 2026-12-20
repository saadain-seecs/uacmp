import { useState } from 'react'
import Icon from '../components/Icon'
import { Confirm, Empty, ErrorState, Field, Meter, Modal, Notice, PageHead, TableSkeleton, Tabs, Tag, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { dateLong, money, providerName } from '../lib/format'

const PER = { day: 'day', week: 'week', month: 'month' }

function PlanDialog({ plan, models, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState({ name: plan?.name ?? '', allowance: plan?.allowance ?? '', period: plan?.period ?? 'month', rate: plan?.rate_limit_per_min ?? '', ids: plan?.model_ids ?? [] })
  const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    const body = { name: f.name, allowance: f.allowance === '' ? null : String(f.allowance), period: f.period, rate_limit_per_min: f.rate === '' ? null : Number(f.rate), model_ids: f.ids }
    try { plan ? await api.put(`/api/v1/plans/${plan.id}`, body) : await api.post('/api/v1/plans', body); toast('Plan saved'); onSaved() } catch (x) { setErr(x.message); setBusy(false) }
  }
  const all = f.ids.length === 0
  return <Modal title={plan ? `Edit ${plan.name}` : 'New plan'} description="A plan bundles a spending allowance, a request rate and the models it covers. Assign it to people or whole teams." onClose={onClose} wide>
    <form onSubmit={save}>{err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
      <div className="form-grid">
        <Field label="Plan name"><input type="text" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Spending allowance" hint="Leave empty for no allowance."><input type="number" min="0" step="any" value={f.allowance} onChange={(e) => setF({ ...f, allowance: e.target.value })} /></Field>
        <Field label="Allowance resets every"><select value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })}><option value="day">Day</option><option value="week">Week (Monday)</option><option value="month">Month</option></select></Field>
        <Field label="Requests per minute" hint="Empty uses the organisation default."><input type="number" min="1" value={f.rate} onChange={(e) => setF({ ...f, rate: e.target.value })} /></Field></div>
      <fieldset style={{ border: 0, padding: 0, margin: '18px 0 0' }}><legend className="label" style={{ marginBottom: 6 }}>Models in this plan</legend>
        <label className="checkrow" style={{ marginBottom: 8 }}><input type="checkbox" checked={all} onChange={(e) => setF({ ...f, ids: e.target.checked ? [] : models.map((m) => m.id) })} />All enabled models</label>
        {!all && <div className="form-grid">{models.map((m) => <label key={m.id} className="checkrow"><input type="checkbox" checked={f.ids.includes(m.id)} onChange={(e) => setF({ ...f, ids: e.target.checked ? [...f.ids, m.id] : f.ids.filter((x) => x !== m.id) })} />{m.model_name} <span className="muted small">{providerName(m.provider)}</span></label>)}</div>}</fieldset>
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy}>Save plan</button></div></form></Modal>
}

function Assign({ plans, users, teams, assigns, onClose, onSaved }) {
  const toast = useToast(); const [kind, setKind] = useState('team'); const [target, setTarget] = useState(''); const [plan, setPlan] = useState(plans[0]?.id || '')
  const list = kind === 'team' ? teams : users
  const cur = assigns.find((a) => (kind === 'team' ? a.team_id : a.user_id) === Number(target))
  return <Modal title="Assign a plan" description="A plan assigned to a person overrides the plan of their team." onClose={onClose}>
    <form onSubmit={async (e) => { e.preventDefault(); try { await api.put('/api/v1/plan-assignments', { plan_id: plan === 'none' ? null : Number(plan), [kind === 'team' ? 'team_id' : 'user_id']: Number(target) }); toast('Plan assigned'); onSaved() } catch (x) { toast(x.message, 'bad') } }}>
      <div className="form-grid">
        <Field label="Assign to"><select value={kind} onChange={(e) => { setKind(e.target.value); setTarget('') }}><option value="team">A team</option><option value="user">A person</option></select></Field>
        <Field label={kind === 'team' ? 'Team' : 'Person'}><select required value={target} onChange={(e) => setTarget(e.target.value)}><option value="">Choose…</option>{list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
        <Field label="Plan" hint={cur ? `Currently: ${plans.find((p) => p.id === cur.plan_id)?.name}` : undefined}><select value={plan} onChange={(e) => setPlan(e.target.value)}>{plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}<option value="none">No plan (remove assignment)</option></select></Field></div>
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={!target}>Assign plan</button></div></form></Modal>
}

function PlansTab({ cur }) {
  const toast = useToast()
  const plans = useData(() => api.get('/api/v1/plans'), []); const models = useData(() => api.get('/api/v1/models'), [])
  const users = useData(() => api.get('/api/v1/users'), []); const teams = useData(() => api.get('/api/v1/teams'), []); const asg = useData(() => api.get('/api/v1/plan-assignments'), [])
  const [dlg, setDlg] = useState(null); const [assign, setAssign] = useState(false); const [del, setDel] = useState(null)
  const ready = plans.data && models.data && users.data && teams.data && asg.data
  const reload = () => { plans.reload(); asg.reload() }
  return <>
    <div className="actions" style={{ marginBottom: 14 }}><button className="btn" onClick={() => setDlg({})}><Icon name="plus" size={16} />New plan</button><button className="btn secondary" disabled={!ready || !plans.data.items.length} onClick={() => setAssign(true)}>Assign a plan</button></div>
    {plans.error ? <ErrorState error={plans.error} onRetry={plans.reload} /> : !plans.data ? <TableSkeleton cols={5} rows={3} /> : !plans.data.items.length ? <Empty title="No plans yet" action={<button className="btn" onClick={() => setDlg({})}>Create the first plan</button>}>Plans set an allowance, a request rate and the models people can use.</Empty> :
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Plan</th><th className="num">Allowance</th><th className="num">Requests per min</th><th>Models</th><th className="num">Assigned to</th><th /></tr></thead><tbody>
        {plans.data.items.map((p) => <tr key={p.id}><td><b style={{ fontWeight: 600 }}>{p.name}</b></td>
          <td className="num">{p.allowance != null ? <>{money(p.allowance, cur)}<span className="sub">per {PER[p.period]}</span></> : <span className="muted">No allowance</span>}</td>
          <td className="num">{p.rate_limit_per_min ?? <span className="muted">Default</span>}</td>
          <td>{p.model_ids.length ? `${p.model_ids.length} selected` : 'All enabled models'}</td>
          <td className="num">{p.team_count} {p.team_count === 1 ? 'team' : 'teams'} · {p.user_count} {p.user_count === 1 ? 'person' : 'people'}</td>
          <td className="right nowrap"><button className="btn ghost sm" onClick={() => setDlg(p)}>Edit</button><button className="btn ghost sm" onClick={() => setDel(p)}>Delete</button></td></tr>)}</tbody></table></div>}
    {ready && asg.data.items.length > 0 && <section className="section"><div className="section-head"><h2>Who has which plan</h2></div>
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Assigned to</th><th>Kind</th><th>Plan</th></tr></thead><tbody>
        {asg.data.items.map((a) => { const t = a.team_id ? teams.data.items.find((x) => x.id === a.team_id) : users.data.items.find((x) => x.id === a.user_id); return <tr key={a.id}><td>{t?.name ?? '—'}</td><td>{a.team_id ? 'Team' : 'Person'}</td><td>{plans.data.items.find((p) => p.id === a.plan_id)?.name}</td></tr> })}</tbody></table></div></section>}
    {dlg && models.data && <PlanDialog plan={dlg.id ? dlg : null} models={models.data.items.filter((m) => m.enabled)} onClose={() => setDlg(null)} onSaved={() => { setDlg(null); reload() }} />}
    {assign && ready && <Assign plans={plans.data.items} users={users.data.items.filter((u) => u.status === 'active')} teams={teams.data.items} assigns={asg.data.items} onClose={() => setAssign(false)} onSaved={() => { setAssign(false); reload() }} />}
    {del && <Confirm danger title={`Delete ${del.name}?`} message="Plans that are still assigned cannot be deleted. Unassign them first." confirmLabel="Delete plan" onConfirm={async () => { await api.del(`/api/v1/plans/${del.id}`); toast('Plan deleted'); reload() }} onClose={() => setDel(null)} />}
  </>
}

function CreditsTab({ cur }) {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/credits'), []); const users = useData(() => api.get('/api/v1/users'), [])
  const [dlg, setDlg] = useState(false); const [f, setF] = useState({ user_id: '', amount: '', reason: '', days: 30 }); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { await api.post('/api/v1/credits', { user_id: Number(f.user_id), amount: String(f.amount), reason: f.reason || null, expires_at: new Date(Date.now() + f.days * 864e5).toISOString() }); toast('Credit granted'); setDlg(false); setF({ user_id: '', amount: '', reason: '', days: 30 }); q.reload() } catch (x) { setErr(x.message) } setBusy(false) }
  return <>
    <div className="actions" style={{ marginBottom: 14 }}><button className="btn" onClick={() => setDlg(true)}><Icon name="plus" size={16} />Grant credit</button></div>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={5} rows={3} /> : !q.data.items.length ? <Empty title="No credit granted">Credit tops up a person's plan allowance until it expires.</Empty> :
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Person</th><th className="num">Amount</th><th>Reason</th><th>Granted by</th><th>Expires</th><th>Status</th></tr></thead><tbody>
        {q.data.items.map((g) => <tr key={g.id}><td>{g.user_name}</td><td className="num">{money(g.amount, cur)}</td><td>{g.reason || <span className="muted">—</span>}</td><td>{g.granted_by}</td><td className="nowrap">{dateLong(g.expires_at)}</td><td><Tag kind={g.active ? 'ok' : ''}>{g.active ? 'Active' : 'Expired'}</Tag></td></tr>)}</tbody></table></div>}
    {dlg && <Modal title="Grant credit" description="Credit adds to the person's plan allowance until it expires." onClose={() => setDlg(false)}>
      <form onSubmit={save}>{err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
        <div className="form-grid"><Field label="Person"><select required value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })}><option value="">Choose…</option>{users.data?.items.filter((u) => u.status === 'active').map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select></Field>
          <Field label="Amount"><input type="number" required min="0.01" step="any" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
          <Field label="Valid for"><select value={f.days} onChange={(e) => setF({ ...f, days: Number(e.target.value) })}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></Field></div>
        <div style={{ marginTop: 14 }}><Field label="Reason (optional)"><input type="text" maxLength={300} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field></div>
        <div className="form-actions"><button type="button" className="btn secondary" onClick={() => setDlg(false)}>Cancel</button><button className="btn" disabled={busy}>Grant credit</button></div></form></Modal>}
  </>
}

function LimitsTab({ cur }) {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/limits'), []); const users = useData(() => api.get('/api/v1/users'), [])
  const [dlg, setDlg] = useState(null); const [del, setDel] = useState(null)
  const [f, setF] = useState({ user_id: '', period: 'month', amount: '', action: 'block' }); const [err, setErr] = useState('')
  const open = (l) => { setErr(''); setF(l ? { user_id: l.user_id, period: l.period, amount: l.amount, action: l.action } : { user_id: '', period: 'month', amount: '', action: 'block' }); setDlg(l || {}) }
  const spend = Object.fromEntries((users.data?.items || []).map((u) => [u.id, u.month_spend]))
  return <>
    <div className="actions" style={{ marginBottom: 14 }}><button className="btn" onClick={() => open(null)}><Icon name="plus" size={16} />Set a limit</button></div>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={5} rows={3} /> : !q.data.items.length ? <Empty title="No personal limits set">A limit stops requests or just warns when a person's spend in a day, week or month reaches an amount.</Empty> :
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Person</th><th>Period</th><th className="num">Limit</th><th>When reached</th><th /></tr></thead><tbody>
        {q.data.items.map((l) => <tr key={l.id}><td>{l.user_name}</td><td>Per {PER[l.period]}</td><td className="num">{money(l.amount, cur)}</td><td><Tag kind={l.action === 'block' ? 'bad' : 'warn'}>{l.action === 'block' ? 'Stop requests' : 'Warn only'}</Tag></td>
          <td className="right nowrap"><button className="btn ghost sm" onClick={() => open(l)}>Edit</button><button className="btn ghost sm" onClick={() => setDel(l)}>Remove</button></td></tr>)}</tbody></table></div>}
    {dlg && <Modal title={dlg.id ? 'Edit limit' : 'Set a limit'} description="Limits are soft: the request that crosses the limit still completes, and the next one is refused. Alerts go out at the thresholds set under Budget." onClose={() => setDlg(null)}>
      <form onSubmit={async (e) => { e.preventDefault(); try { await api.put('/api/v1/limits', { user_id: Number(f.user_id), period: f.period, amount: String(f.amount), action: f.action }); toast('Limit saved'); setDlg(null); q.reload() } catch (x) { setErr(x.message) } }}>
        {err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
        <div className="form-grid"><Field label="Person"><select required disabled={!!dlg.id} value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })}><option value="">Choose…</option>{users.data?.items.filter((u) => u.status === 'active').map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select></Field>
          <Field label="Per"><select disabled={!!dlg.id} value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })}><option value="day">Day</option><option value="week">Week (Monday)</option><option value="month">Month</option></select></Field>
          <Field label="Limit amount" hint={f.user_id && spend[f.user_id] != null ? `They have spent ${money(spend[f.user_id], cur)} this month.` : undefined}><input type="number" required min="0.01" step="any" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
          <Field label="When it is reached"><select value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })}><option value="block">Stop requests</option><option value="notify">Warn only</option></select></Field></div>
        <div className="form-actions"><button type="button" className="btn secondary" onClick={() => setDlg(null)}>Cancel</button><button className="btn">Save limit</button></div></form></Modal>}
    {del && <Confirm title="Remove this limit?" message={`${del.user_name} will no longer have a ${PER[del.period]}ly limit.`} confirmLabel="Remove limit" danger onConfirm={async () => { await api.put('/api/v1/limits', { user_id: del.user_id, period: del.period, amount: null }); toast('Limit removed'); q.reload() }} onClose={() => setDel(null)} />}
  </>
}

function BudgetTab() {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/org/budget'), [])
  const [f, setF] = useState(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const b = q.data; const v = f ?? (b && { budget: b.monthly_budget ?? '', action: b.budget_action, th: b.alert_thresholds.join(', '), mult: b.anomaly_multiplier, rate: b.default_rate_limit })
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />
  if (!b) return <TableSkeleton cols={2} rows={4} />
  const set = (k, x) => setF({ ...v, [k]: x })
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    const th = String(v.th).split(',').map((s) => Number(s.trim())).filter((n) => n > 0)
    try { await api.put('/api/v1/org/budget', { monthly_budget: v.budget === '' ? null : String(v.budget), budget_action: v.action, alert_thresholds: th, anomaly_multiplier: String(v.mult), default_rate_limit: Number(v.rate) }); toast('Budget saved'); setF(null); q.reload() } catch (x) { setErr(x.message) } setBusy(false)
  }
  return <form onSubmit={save} style={{ maxWidth: 640 }}>
    {err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
    <div className="form-grid">
      <Field label={`Monthly organisation budget (${b.currency})`} hint="Leave empty for no budget."><input type="number" min="0" step="any" value={v.budget} onChange={(e) => set('budget', e.target.value)} /></Field>
      <Field label="When the budget is reached"><select value={v.action} onChange={(e) => set('action', e.target.value)}><option value="notify">Warn only</option><option value="block">Stop all requests</option></select></Field>
      <Field label="Alert at these percentages" hint="Separate with commas. Each fires once per period."><input type="text" value={v.th} onChange={(e) => set('th', e.target.value)} /></Field>
      <Field label="Unusual spend multiplier" hint="Alert when a person's daily spend is this many times their weekly average."><input type="number" min="1.1" step="0.1" value={v.mult} onChange={(e) => set('mult', e.target.value)} /></Field>
      <Field label="Default requests per minute" hint="Used when a person's plan sets no rate."><input type="number" min="1" value={v.rate} onChange={(e) => set('rate', e.target.value)} /></Field></div>
    <p className="muted small" style={{ marginTop: 12 }}>Time zone for daily, weekly and monthly periods: {b.timezone}. Weeks start on Monday.</p>
    <div className="form-actions" style={{ justifyContent: 'flex-start' }}><button className="btn" disabled={busy}>Save budget</button></div></form>
}

export default function Plans() {
  const [tab, setTab] = useState('plans'); const org = useData(() => api.get('/api/v1/org/budget'), [])
  const cur = org.data?.currency || 'USD'
  return <><PageHead title="Plans, credits and limits">Decide how much each person or team may spend, on which models, and what happens at the limit.</PageHead>
    <Tabs value={tab} onChange={setTab} tabs={[['plans', 'Plans'], ['credits', 'Credits'], ['limits', 'Spending limits'], ['budget', 'Budget and alerts']]} />
    {tab === 'plans' && <PlansTab cur={cur} />}{tab === 'credits' && <CreditsTab cur={cur} />}{tab === 'limits' && <LimitsTab cur={cur} />}{tab === 'budget' && <BudgetTab />}</>
}
