import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth'
import { api } from '../lib/api'
import { Field, Notice } from '../components/ui'

// A live, looping demonstration of the product's one job: a gateway request goes in, a cost comes out.
const SAMPLES = [
  { who: 'Daniyal', model: 'gemini-2.5-pro', prov: 'gemini', msg: 'Summarise the Q3 churn interview notes', i: 3120, o: 940, ip: 1.25, op: 10 },
  { who: 'Junaid', model: 'gpt-4o-mini', prov: 'openai', msg: 'Classify this support ticket by urgency', i: 412, o: 96, ip: 0.15, op: 0.6 },
  { who: 'Ayesha', model: 'gpt-4o', prov: 'openai', msg: 'Review this pull request for regressions', i: 8210, o: 1530, ip: 2.5, op: 10 },
  { who: 'Kiran', model: 'deepseek-chat', prov: 'deepseek', msg: 'Draft a reply to the refund request', i: 1370, o: 410, ip: 0.28, op: 0.42 },
]
function Ticket() {
  const [n, setN] = useState(0)
  const [phase, setPhase] = useState(0)
  const s = SAMPLES[n % SAMPLES.length]
  const cost = (s.i * s.ip + s.o * s.op) / 1e6
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setPhase(2); return }
    const t = [setTimeout(() => setPhase(1), 900), setTimeout(() => setPhase(2), 1900), setTimeout(() => { setPhase(0); setN((x) => x + 1) }, 6200)]
    return () => t.forEach(clearTimeout)
  }, [n])
  return (
    <div className="ticket" aria-label="Example gateway request and its computed cost">
      <div className="bar"><span>POST /v1/gateway/chat</span><span>{phase >= 1 ? '200 OK' : 'sending…'}</span></div>
      <pre><span className="c"># {s.who}'s request</span>{'\n'}{'{'} <span className="k">"provider"</span>: <span className="s">"{s.prov}"</span>,{'\n'}  <span className="k">"model"</span>: <span className="s">"{s.model}"</span>,{'\n'}  <span className="k">"messages"</span>: [{'{'} <span className="k">"role"</span>: <span className="s">"user"</span>,{'\n'}    <span className="k">"content"</span>: <span className="s">"{s.msg}"</span> {'}'}] {'}'}</pre>
      <div className="result" style={{ opacity: phase >= 1 ? 1 : .25, transition: 'opacity .3s' }}>
        <div><small>Input tokens</small><b>{phase >= 1 ? s.i.toLocaleString('en-US') : '—'}</b></div>
        <div><small>Output tokens</small><b>{phase >= 1 ? s.o.toLocaleString('en-US') : '—'}</b></div>
        <div><small>Price per million</small><b>{s.ip} / {s.op}</b></div>
        <div><small>Cost recorded</small><b className="cost">{phase >= 2 ? `$${cost.toFixed(6)}` : '—'}</b></div>
      </div>
    </div>
  )
}

export default function Login() {
  const { signIn } = useAuth()
  const saved = (() => { try { return localStorage.getItem('uacmp.email') || '' } catch { return '' } })()
  const [email, setEmail] = useState(saved); const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState(''); const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError('')
    try { const me = await signIn(email, password, remember)
      try { remember ? localStorage.setItem('uacmp.email', email.trim()) : localStorage.removeItem('uacmp.email') } catch { /* ignore */ }
      nav(me.role === 'member' ? '/me' : '/', { replace: true }) }
    catch (err) { setError(err.message); setBusy(false) }
  }
  useEffect(() => { document.title = 'Sign in · UACMP' }, [])
  const demo = (e) => { setEmail(e); setPassword('Refactr#2026') }
  return (
    <div className="login">
      <section className="login-demo" aria-label="About UACMP">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#fff', font: '600 18px var(--display)' }}>
          <svg width="26" height="26" viewBox="0 0 32 32" fill="none"><rect width="32" height="32" rx="6" fill="#123a3a" /><path d="M7 22V10m6 12V14m6 8V8m6 14v-5" stroke="#F2B705" strokeWidth="3" strokeLinecap="round" /></svg>UACMP
        </div>
        <div>
          <h1>Every AI request, priced the moment it happens.</h1>
          <p className="lead">One gateway for OpenAI, Gemini and DeepSeek. See who spent what, set limits that hold, and get warned before the invoice does.</p>
        </div>
        <Ticket />
      </section>
      <section className="login-form">
        <form onSubmit={submit} noValidate>
          <div><h2>Sign in</h2><p className="muted" style={{ marginTop: 6 }}>Use the account your administrator created for you.</p></div>
          {error && <Notice kind="bad">{error}</Notice>}
          <Field label="Work email"><input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus={!saved} /></Field>
          <Field label="Password"><input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} autoFocus={!!saved} /></Field>
          <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Keep me signed in on this device</label>
          <button className="btn" disabled={busy || !email || !password}>{busy ? 'Signing in…' : 'Sign in'}</button>
          <Link to="/forgot-password" className="small">Forgot your password?</Link>
          <div className="demo-logins">
            <b>Demo workspace</b> · password <code>Refactr#2026</code><br />
            <button type="button" onClick={() => demo('admin@refactr.net')}>Administrator</button>{' · '}
            <button type="button" onClick={() => demo('omar@refactr.net')}>Viewer</button>{' · '}
            <button type="button" onClick={() => demo('daniyal@refactr.net')}>Member</button>
          </div>
        </form>
      </section>
    </div>
  )
}

export function Forgot() {
  const [email, setEmail] = useState(''); const [sent, setSent] = useState(false); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const submit = async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { await api.post('/api/v1/auth/password-reset/request', { email }); setSent(true) } catch (x) { setErr(x.message) } setBusy(false) }
  return (
    <div className="login-form" style={{ minHeight: '100vh' }}>
      <form onSubmit={submit} noValidate>
        <h2>Reset your password</h2>
        {sent ? <Notice kind="ok">If that email belongs to an account, a reset link is on its way. It works for 30 minutes.</Notice> : <>
          <p className="muted">Enter your work email and we will send a link.</p>
          {err && <Notice kind="bad">{err}</Notice>}
          <Field label="Work email"><input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus /></Field>
          <button className="btn" disabled={busy || !email}>Send reset link</button></>}
        <Link to="/" className="small">Back to sign in</Link>
      </form>
    </div>
  )
}

export function Reset() {
  const [sp] = useSearchParams(); const nav = useNavigate()
  const [pw, setPw] = useState(''); const [pw2, setPw2] = useState(''); const [err, setErr] = useState(''); const [done, setDone] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setErr('')
    if (pw !== pw2) return setErr('The two passwords do not match.')
    try { await api.post('/api/v1/auth/password-reset/confirm', { token: sp.get('token') || '', new_password: pw }); setDone(true); setTimeout(() => nav('/'), 1800) } catch (x) { setErr(x.message) }
  }
  return (
    <div className="login-form" style={{ minHeight: '100vh' }}>
      <form onSubmit={submit} noValidate>
        <h2>Choose a new password</h2>
        {done ? <Notice kind="ok">Password changed. Taking you to sign in…</Notice> : <>
          {err && <Notice kind="bad">{err}</Notice>}
          <Field label="New password" hint="At least 10 characters."><input type="password" autoComplete="new-password" required value={pw} onChange={(e) => setPw(e.target.value)} autoFocus /></Field>
          <Field label="Repeat new password"><input type="password" autoComplete="new-password" required value={pw2} onChange={(e) => setPw2(e.target.value)} /></Field>
          <button className="btn" disabled={pw.length < 10}>Save password</button></>}
      </form>
    </div>
  )
}
