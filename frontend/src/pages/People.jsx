import { useState } from 'react'
import Icon from '../components/Icon'
import { Confirm, CopyButton, Empty, ErrorState, Field, Modal, Notice, PageHead, TableSkeleton, Tabs, Tag, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData, useDebounced } from '../lib/hooks'
import { ROLE, ago, money, providerName } from '../lib/format'
import { useAuth } from '../auth'

function Secret({ title, secret, note, onClose }) {
  return <Modal title={title} onClose={onClose}>
    <Notice kind="warn">{note}</Notice>
    <div className="panel mono" style={{ margin: '14px 0', fontSize: 16, wordBreak: 'break-all' }}>{secret}</div>
    <div className="form-actions"><CopyButton text={secret} /><button className="btn" onClick={onClose}>Done</button></div></Modal>
}

function UserForm({ user, teams, models, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState({ name: user?.name ?? '', email: user?.email ?? '', role: user?.role ?? 'member', team_id: user?.team_id ?? '' })
  const access = useData(() => (user ? api.get(`/api/v1/users/${user.id}/model-access`) : Promise.resolve({ denied_model_ids: [] })), [user?.id])
  const [denied, setDenied] = useState(null)
  const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const d = denied ?? access.data?.denied_model_ids ?? []
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    try {
      let res
      if (user) {
        res = await api.patch(`/api/v1/users/${user.id}`, { name: f.name, role: f.role, team_id: f.team_id ? Number(f.team_id) : null, clear_team: !f.team_id })
        if (denied) await api.put(`/api/v1/users/${user.id}/model-access`, { denied_model_ids: denied })
        toast('Changes saved')
      } else { res = await api.post('/api/v1/users', { name: f.name, email: f.email, role: f.role, team_id: f.team_id ? Number(f.team_id) : null }); toast('Person added') }
      onSaved(res)
    } catch (x) { setErr(x.message); setBusy(false) }
  }
  return (
    <Modal title={user ? `Edit ${user.name}` : 'Add a person'} onClose={onClose} wide>
      <form onSubmit={save}>
        {err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
        <div className="form-grid">
          <Field label="Full name"><input type="text" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Work email"><input type="email" required disabled={!!user} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Role" hint="Viewers can see organisation dashboards but change nothing."><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Team"><select value={f.team_id} onChange={(e) => setF({ ...f, team_id: e.target.value })}><option value="">No team</option>{teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
        </div>
        {user && <fieldset style={{ border: 0, padding: 0, margin: '20px 0 0' }}><legend className="label" style={{ marginBottom: 4 }}>Models this person can use</legend>
          <p className="muted small" style={{ marginBottom: 8 }}>Untick a model to block it for this person only. A plan can also limit models.</p>
          <div className="form-grid">{models.filter((m) => m.enabled).map((m) => <label key={m.id} className="checkrow"><input type="checkbox" checked={!d.includes(m.id)} onChange={(e) => setDenied(e.target.checked ? d.filter((x) => x !== m.id) : [...d, m.id])} />{m.model_name} <span className="muted small">{providerName(m.provider)}</span></label>)}</div></fieldset>}
        {!user && <p className="muted small" style={{ marginTop: 14 }}>A temporary password is shown once after you add them. They can change it on their profile.</p>}
        <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy}>{user ? 'Save changes' : 'Add person'}</button></div>
      </form>
    </Modal>)
}

function Teams({ teams, reload }) {
  const toast = useToast(); const [name, setName] = useState(''); const [edit, setEdit] = useState(null)
  const add = async (e) => { e.preventDefault(); try { await api.post('/api/v1/teams', { name }); setName(''); toast('Team created'); reload() } catch (x) { toast(x.message, 'bad') } }
  return (
    <div>
      <form onSubmit={add} className="actions" style={{ marginBottom: 14 }}><label className="sr" htmlFor="tn">New team name</label><input id="tn" type="text" placeholder="New team name" value={name} onChange={(e) => setName(e.target.value)} style={{ maxWidth: 280 }} /><button className="btn" disabled={!name.trim()}><Icon name="plus" size={16} />Create team</button></form>
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Team</th><th className="num">People</th><th /></tr></thead>
        <tbody>{teams.map((t) => <tr key={t.id}><td>{edit?.id === t.id ? <input type="text" autoFocus value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} onKeyDown={async (e) => { if (e.key === 'Escape') setEdit(null); if (e.key === 'Enter') { try { await api.patch(`/api/v1/teams/${t.id}`, { name: edit.name }); setEdit(null); toast('Team renamed'); reload() } catch (x) { toast(x.message, 'bad') } } }} /> : t.name}</td><td className="num">{t.member_count}</td><td className="right">{edit?.id !== t.id && <button className="btn ghost sm" onClick={() => setEdit({ id: t.id, name: t.name })}>Rename</button>}</td></tr>)}</tbody></table></div>
    </div>)
}

export default function People() {
  const { user: me } = useAuth(); const toast = useToast()
  const [tab, setTab] = useState('people'); const [qs, setQs] = useState(''); const [role, setRole] = useState(''); const [status, setStatus] = useState('')
  const dq = useDebounced(qs)
  const users = useData(() => api.get('/api/v1/users', { q: dq, role, status }), [dq, role, status])
  const teams = useData(() => api.get('/api/v1/teams'), [])
  const models = useData(() => api.get('/api/v1/models'), [])
  const [form, setForm] = useState(null); const [confirm, setConfirm] = useState(null); const [secret, setSecret] = useState(null)
  const after = (res) => { setForm(null); users.reload(); teams.reload(); if (res?.temporary_password) setSecret({ title: 'Temporary password', secret: res.temporary_password, note: `Share this with ${res.name} securely. It is shown only once.` }) }
  const cur = 'USD'
  return (
    <>
      <PageHead title="People and teams" actions={<button className="btn" onClick={() => setForm({})}><Icon name="plus" size={16} />Add person</button>}>Everyone with an account, their role and team, and what they have spent this month.</PageHead>
      <Tabs value={tab} onChange={setTab} tabs={[['people', 'People'], ['teams', 'Teams']]} />
      {tab === 'teams' ? (teams.data ? <Teams teams={teams.data.items} reload={teams.reload} /> : <TableSkeleton cols={3} />) : <>
        <div className="filters" style={{ marginBottom: 16 }}>
          <label className="sr" htmlFor="ps">Search</label><input id="ps" type="search" placeholder="Search name or email" value={qs} onChange={(e) => setQs(e.target.value)} style={{ width: 240 }} />
          <label className="sr" htmlFor="pr">Role</label><select id="pr" value={role} onChange={(e) => setRole(e.target.value)} style={{ width: 150 }}><option value="">All roles</option>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <label className="sr" htmlFor="pst">Status</label><select id="pst" value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 150 }}><option value="">Any status</option><option value="active">Active</option><option value="deactivated">Deactivated</option></select>
        </div>
        {users.error ? <ErrorState error={users.error} onRetry={users.reload} /> : !users.data ? <TableSkeleton cols={6} /> : !users.data.items.length ? <Empty title="No one matches">Change the search or filters.</Empty> :
          <div className="tablewrap"><table className="ledger"><thead><tr><th>Person</th><th>Role</th><th>Team</th><th>Plan</th><th className="num">This month</th><th>Last sign-in</th><th /></tr></thead>
            <tbody>{users.data.items.map((u) => (
              <tr key={u.id} style={u.status !== 'active' ? { opacity: .6 } : undefined}>
                <td><b style={{ fontWeight: 600 }}>{u.name}</b>{u.status !== 'active' && <> <Tag kind="bad">Deactivated</Tag></>}{u.locked && <> <Tag kind="warn">Locked</Tag></>}<span className="sub">{u.email}</span></td>
                <td>{ROLE[u.role]}</td><td>{u.team_name || <span className="muted">None</span>}</td><td>{u.plan_name || <span className="muted">None</span>}</td>
                <td className="num">{money(u.month_spend, cur)}</td><td className="muted small nowrap">{u.last_login_at ? ago(u.last_login_at) : 'Never'}</td>
                <td className="right nowrap"><button className="btn ghost sm" onClick={() => setForm(u)}>Edit</button>
                  <button className="btn ghost sm" onClick={() => setConfirm({ title: `Reset password for ${u.name}?`, message: 'Their current password stops working. You will see a temporary password once.', label: 'Reset password', run: async () => { const r = await api.post(`/api/v1/users/${u.id}/reset-password`); setSecret({ title: 'Temporary password', secret: r.temporary_password, note: `Share this with ${u.name} securely. It is shown only once.` }) } })}>Reset password</button>
                  {u.id !== me.id && (u.status === 'active' ? <button className="btn ghost sm" onClick={() => setConfirm({ danger: true, title: `Deactivate ${u.name}?`, message: 'They are signed out and their API keys stop working at once. Their usage history is kept.', label: 'Deactivate', run: async () => { await api.post(`/api/v1/users/${u.id}/deactivate`); toast('Deactivated'); users.reload() } })}>Deactivate</button>
                    : <button className="btn ghost sm" onClick={async () => { await api.post(`/api/v1/users/${u.id}/reactivate`); toast('Reactivated'); users.reload() }}>Reactivate</button>)}</td></tr>))}</tbody></table></div>}
      </>}
      {form && teams.data && models.data && <UserForm user={form.id ? form : null} teams={teams.data.items} models={models.data.items} onClose={() => setForm(null)} onSaved={after} />}
      {confirm && <Confirm title={confirm.title} message={confirm.message} danger={confirm.danger} confirmLabel={confirm.label} onConfirm={confirm.run} onClose={() => setConfirm(null)} />}
      {secret && <Secret {...secret} onClose={() => setSecret(null)} />}
    </>)
}
