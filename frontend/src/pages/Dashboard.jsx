import { Link } from 'react-router-dom'
import { PeriodBar, usePeriod } from '../components/Period'
import { Runway, SpendArea } from '../components/Charts'
import { Empty, ErrorState, Notice, PageHead, Skel, Tag } from '../components/ui'
import Icon from '../components/Icon'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { ago, compact, dateLong, dateShort, money, num, pct, providerColor, providerName } from '../lib/format'
import { useAuth } from '../auth'
import { useState } from 'react'

function Figures({ s }) {
  const cur = s.currency
  const up = s.change_percent != null && s.change_percent > 0.5
  const down = s.change_percent != null && s.change_percent < -0.5
  return (
    <div className="figures">
      <div className="figure"><div className="k">Spend</div><div className="v">{money(s.cost, cur)}</div>
        <div className="d">{s.change_percent == null ? 'No earlier period to compare' : <><span className={up ? 'delta-up' : down ? 'delta-down' : ''}>{up ? '▲' : down ? '▼' : '■'} {pct(Math.abs(s.change_percent), 1)}</span> vs the {s.range.days} days before</>}</div></div>
      <div className="figure"><div className="k">Requests</div><div className="v">{compact(s.requests)}</div><div className="d">{num(s.requests)} successful calls</div></div>
      <div className="figure"><div className="k">Average cost per request</div><div className="v">{money(s.avg_cost_per_request, cur, { decimals: s.avg_cost_per_request < 0.01 ? 6 : s.avg_cost_per_request < 1 ? 4 : 2 })}</div><div className="d">{compact(s.input_tokens)} in · {compact(s.output_tokens)} out tokens</div></div>
      <div className="figure"><div className="k">People using AI</div><div className="v">{s.active_users}</div><div className="d">in this period</div></div>
    </div>
  )
}

function Share({ rows, cur, color, label, to }) {
  if (!rows?.length) return <Empty title="No usage in this period">Send a request through the gateway and it will show up here.</Empty>
  const max = Math.max(...rows.map((r) => Number(r.cost)))
  return (
    <div className="tablewrap"><table className="ledger">
      <thead><tr><th>{label}</th><th className="num">Requests</th><th>Share of spend</th><th className="num">Cost</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.name + (r.provider || '')}>
          <td><span className="pdot">{color && <i className="dot" style={{ background: color(r) }} />}{r.name}</span>{r.provider && <span className="sub">{providerName(r.provider)}</span>}</td>
          <td className="num">{num(r.requests)}</td>
          <td><div className="cell-bar"><div className="track"><i style={{ width: `${(Number(r.cost) / max) * 100}%`, background: color ? color(r) : undefined }} /></div><span className="num small" style={{ width: 44 }}>{pct(r.share)}</span></div></td>
          <td className="num"><b>{money(r.cost, cur)}</b></td></tr>))}</tbody></table></div>
  )
}

export default function Dashboard() {
  const { start, end } = usePeriod()
  const { isAdmin } = useAuth()
  const [by, setBy] = useState('provider')
  const p = { start, end }
  const sum = useData(() => api.get('/api/v1/dashboard/summary', p), [start, end])
  const run = useData(() => api.get('/api/v1/dashboard/projection'), [])
  const ts = useData(() => api.get('/api/v1/dashboard/timeseries', { ...p, group: by }), [start, end, by])
  const models = useData(() => api.get('/api/v1/dashboard/by-model', p), [start, end])
  const users = useData(() => api.get('/api/v1/dashboard/by-user', p), [start, end])
  const teams = useData(() => api.get('/api/v1/dashboard/by-team', p), [start, end])
  const provs = useData(() => api.get('/api/v1/dashboard/by-provider', p), [start, end])
  const alerts = useData(() => (isAdmin ? api.get('/api/v1/alerts', { page_size: 4 }) : Promise.resolve(null)), [isAdmin])
  const cur = sum.data?.currency || run.data?.currency || 'USD'
  const r = run.data

  return (
    <>
      <PageHead title="Overview" actions={isAdmin && <Link className="btn secondary" to="/reports"><Icon name="download" size={16} />Reports</Link>}>
        What your organisation is spending on AI, who is spending it, and where the month is heading.
      </PageHead>
      <PeriodBar />

      <section className="section" aria-labelledby="runway-h">
        <div className="runway-head">
          <div>
            <h2 id="runway-h" className="sr">Month runway</h2>
            {!r ? <Skel w={420} h={64} /> : <p className="sentence">
              At this pace the month closes at <em>{money(r.projected, cur)}</em>
              {r.budget != null && <>, {r.projected_over_budget ? <>over the {money(r.budget, cur)} budget</> : <>{pct((Number(r.projected) / Number(r.budget)) * 100)} of the {money(r.budget, cur)} budget</>}</>}.</p>}
            {r && <p className="muted" style={{ marginTop: 8 }}>{money(r.spent, cur)} spent so far this month · {money(r.pace_per_day, cur)} a day over the last week{r.budget_exhausted_on && r.projected_over_budget ? ` · the budget runs out around ${dateLong(r.budget_exhausted_on)}` : ''}</p>}
          </div>
          <div className="runway-legend"><span><i style={{ borderColor: '#0a3f3f' }} />Spent so far</span><span><i className="dash" style={{ borderColor: r?.projected_over_budget ? '#b3342a' : '#0f5c5c' }} />Projected</span><span><i className="bar" />Each day</span>{r?.budget != null && <span><i style={{ borderColor: '#c58a00' }} />Budget</span>}</div>
        </div>
        {run.error ? <ErrorState error={run.error} onRetry={run.reload} /> : !r ? <Skel h={300} /> : <Runway r={r} />}
        {r?.projected_over_budget && <div style={{ marginTop: 12 }}><Notice kind="warn"><b>Projected to exceed the monthly budget.</b> Costs are estimates; check the top spenders below, or {isAdmin ? <Link to="/plans">adjust limits</Link> : 'ask an administrator to adjust limits'}.</Notice></div>}
      </section>

      <section className="section" aria-label="Key figures">
        {sum.error ? <ErrorState error={sum.error} onRetry={sum.reload} /> : !sum.data ? <Skel h={96} /> : <Figures s={sum.data} />}
      </section>

      <section className="section">
        <div className="section-head"><h2>Spend over time</h2>
          <div className="seg" role="group" aria-label="Group by"><button aria-pressed={by === 'provider'} onClick={() => setBy('provider')}>By provider</button><button aria-pressed={by === 'model'} onClick={() => setBy('model')}>By model</button></div></div>
        {ts.error ? <ErrorState error={ts.error} onRetry={ts.reload} /> : !ts.data ? <Skel h={260} /> : Object.keys(ts.data.series).length ? <SpendArea ts={ts.data} cur={cur} by={by} /> : <Empty title="Nothing to chart yet">There is no usage in this period.</Empty>}
      </section>

      <div className="cols" style={{ marginTop: 34 }}>
        <section className="section" style={{ marginTop: 0 }}>
          <div className="section-head"><h2>By model</h2></div>
          {models.error ? <ErrorState error={models.error} onRetry={models.reload} /> : !models.data ? <Skel h={180} /> : <Share rows={models.data.items} cur={cur} label="Model" color={(r) => providerColor(r.provider)} />}
        </section>
        <section className="section" style={{ marginTop: 0 }}>
          <div className="section-head"><h2>By person</h2><Link className="small" to="/usage">Open usage explorer</Link></div>
          {users.error ? <ErrorState error={users.error} onRetry={users.reload} /> : !users.data ? <Skel h={180} /> : <Share rows={users.data.items.slice(0, 8)} cur={cur} label="Person" />}
        </section>
      </div>

      <div className="cols" style={{ marginTop: 34 }}>
        <section className="section" style={{ marginTop: 0 }}>
          <div className="section-head"><h2>By team</h2></div>
          {!teams.data ? <Skel h={120} /> : <Share rows={teams.data.items} cur={cur} label="Team" />}
        </section>
        <section className="section" style={{ marginTop: 0 }}>
          <div className="section-head"><h2>By provider</h2></div>
          {!provs.data ? <Skel h={120} /> : <Share rows={provs.data.items.map((x) => ({ ...x, provider: undefined, name: providerName(x.name), key: x.name }))} cur={cur} label="Provider" color={(r) => providerColor(Object.keys({ openai: 1, gemini: 1, deepseek: 1 }).find((k) => providerName(k) === r.name))} />}
        </section>
      </div>

      {isAdmin && alerts.data?.items?.length > 0 && (
        <section className="section">
          <div className="section-head"><h2>Latest alerts</h2><Link className="small" to="/alerts">All alerts</Link></div>
          {alerts.data.items.map((a) => (
            <div key={a.id} className="meter-row" style={{ gridTemplateColumns: 'auto 1fr auto', alignItems: 'center', gap: 12 }}>
              <Tag kind={a.kind === 'anomaly' ? 'bad' : a.threshold >= 100 ? 'bad' : 'warn'}>{a.kind === 'anomaly' ? 'Unusual spend' : `${a.threshold}% reached`}</Tag><span>{a.message}</span><span className="muted small nowrap">{ago(a.created_at)}</span></div>))}
        </section>
      )}
      <p className="muted small" style={{ marginTop: 30 }}>Costs are estimates calculated from token counts and the prices set under Providers and prices. They can differ slightly from provider invoices.</p>
    </>
  )
}
