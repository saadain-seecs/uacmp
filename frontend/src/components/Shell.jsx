import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { api } from '../lib/api'
import { ROLE } from '../lib/format'
import Icon from './Icon'
import { PeriodProvider } from './Period'

const Mark = () => <svg width="18" height="18" viewBox="0 0 32 32" fill="none"><path d="M7 22V10m6 12V14m6 8V8m6 14v-5" stroke="#F2B705" strokeWidth="3.4" strokeLinecap="round" /></svg>

export default function Shell() {
  const { user, signOut, isAdmin, isViewer } = useAuth()
  const [open, setOpen] = useState(false)
  const [unread, setUnread] = useState(0)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  useEffect(() => {
    const load = () => (isAdmin ? api.get('/api/v1/alerts', { unread: true, page_size: 1 }).then((r) => setUnread(r.unread))
      : !isViewer ? api.get('/api/v1/my/alerts/count').then((r) => setUnread(r.unseen)) : null)?.catch(() => {})
    load(); const t = setInterval(load, 60000); return () => clearInterval(t)
  }, [isAdmin, isViewer, loc.pathname])

  const L = ({ to, icon, children, badge }) => (
    <NavLink to={to} end={to === '/'}><Icon name={icon} /><span>{children}</span>{badge > 0 && <span className="badge-dot" aria-label={`${badge} unread`}>{badge}</span>}</NavLink>)
  return (
    <div className="shell">
      <aside className={`rail ${open ? 'open' : ''}`} aria-label="Primary">
        <a className="brand" href="/"><span className="brand-mark"><Mark /></span><span><b>UACMP</b><small>AI spend ledger</small></span></a>
        <nav className="nav">
          {isAdmin || isViewer ? (<>
            <div className="nav-group">Organisation</div>
            <L to="/" icon="overview">Overview</L>
            <L to="/usage" icon="usage">Usage explorer</L>
            <L to="/reports" icon="report">Reports</L>
            {isAdmin && <>
              <L to="/alerts" icon="bell" badge={unread}>Alerts</L>
              <div className="nav-group">Administration</div>
              <L to="/people" icon="people">People and teams</L>
              <L to="/providers" icon="key">Providers and prices</L>
              <L to="/plans" icon="plans">Plans, credits, limits</L>
              <L to="/audit" icon="audit">Audit log</L>
            </>}
          </>) : null}
          <div className="nav-group">{isAdmin || isViewer ? 'Me' : 'My workspace'}</div>
          {!isViewer && <L to="/me" icon="user">My usage</L>}
          {!isViewer && <L to="/keys" icon="key">My API keys</L>}
          {!isViewer && <L to="/playground" icon="play">Playground</L>}
          {!isAdmin && !isViewer && <L to="/my-alerts" icon="bell" badge={unread}>My alerts</L>}
          <L to="/profile" icon="user">Profile</L>
        </nav>
        <div className="who"><div><b>{user.name}</b><span>{ROLE[user.role]} · {user.organization.name}</span></div><button onClick={signOut}>Sign out</button></div>
      </aside>
      <div className="main">
        <div className="mobilebar"><button aria-label="Open menu" onClick={() => setOpen(true)}><Icon name="menu" /></button><b style={{ fontFamily: 'var(--display)' }}>UACMP</b></div>
        <PeriodProvider><Outlet /></PeriodProvider>
      </div>
      {open && <div style={{ position: 'fixed', inset: 0, zIndex: 40 }} onClick={() => setOpen(false)} />}
    </div>
  )
}
