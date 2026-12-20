import { useState } from 'react'
import { useAuth } from '../auth'
import { Field, Notice, PageHead, useToast } from '../components/ui'
import { api } from '../lib/api'
import { ROLE } from '../lib/format'

export default function Profile() {
  const { user, refresh } = useAuth(); const toast = useToast()
  const [name, setName] = useState(user.name); const [cur, setCur] = useState(''); const [pw, setPw] = useState(''); const [pw2, setPw2] = useState(''); const [err, setErr] = useState('')
  const save = async (e) => {
    e.preventDefault(); setErr('')
    if (pw && pw !== pw2) return setErr('The two new passwords do not match.')
    try { await api.patch('/api/v1/auth/me', { name, ...(pw ? { current_password: cur, new_password: pw } : {}) }); await refresh(); setCur(''); setPw(''); setPw2(''); toast('Profile saved') } catch (x) { setErr(x.message) }
  }
  return <><PageHead title="Profile">Your account details and password.</PageHead>
    <form onSubmit={save} style={{ maxWidth: 560, display: 'grid', gap: 16 }}>
      {err && <Notice kind="bad">{err}</Notice>}
      <Field label="Full name"><input type="text" required value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <dl className="kv"><dt>Email</dt><dd>{user.email}</dd><dt>Role</dt><dd>{ROLE[user.role]}</dd><dt>Team</dt><dd>{user.team_name || 'None'}</dd><dt>Organisation</dt><dd>{user.organization.name} · {user.organization.currency} · {user.organization.timezone}</dd></dl>
      <section className="section" style={{ marginTop: 6 }}><div className="section-head"><h2>Change password</h2></div>
        <div style={{ display: 'grid', gap: 14 }}>
          <Field label="Current password"><input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} /></Field>
          <Field label="New password" hint="At least 10 characters."><input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Field label="Repeat new password"><input type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} /></Field></div></section>
      <div><button className="btn">Save changes</button></div></form></>
}
