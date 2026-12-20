import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { SpendArea } from '../components/Charts'
import { PeriodBar, usePeriod } from '../components/Period'
import UsageTable from '../components/UsageTable'
import { Empty, ErrorState, Meter, Notice, PageHead, Skel, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { compact, dateLong, money, num, pct, providerColor } from '../lib/format'

const PERIOD = { day: 'today', week: 'this week', month: 'this month' }

export function LimitMeters({ st, cur }) {
  const rows = []
  if (st.plan?.allowance != null) {
    const total = Number(st.plan.allowance) + Number(st.plan.credits)
    rows.push({ key: 'plan', title: `${st.plan.name} plan allowance`, sub: Number(st.plan.credits) > 0 ? `includes ${money(st.plan.credits, cur)} in credits` : 'resets with each period', spent: Number(st.plan.spent), max: total, note: `${money(st.plan.remaining, cur)} left ${PERIOD[st.plan.period]}` })
  } else if (st.plan) rows.push({ key: 'plan', title: `${st.plan.name} plan`, sub: 'No spending allowance on this plan', spent: Number(st.plan.spent), max: 0 })
  st.limits.forEach((l) => rows.push({ key: l.period, title: `${l.period === 'day' ? 'Daily' : l.period === 'week' ? 'Weekly' : 'Monthly'} limit`, sub: l.action === 'block' ? 'Requests stop when it is reached' : 'You are warned, requests continue', spent: Number(l.spent), max: Number(l.amount), note: `${money(Math.max(0, Number(l.amount) - Number(l.spent)), cur)} left` }))
  if (st.org_budget) rows.push({ key: 'org', title: 'Organisation monthly budget', sub: st.org_budget.action === 'block' ? 'Shared by everyone; requests stop when it is reached' : 'Shared by everyone; you are warned', spent: Number(st.org_budget.spent), max: Number(st.org_budget.amount) })
  if (!rows.length) return <Empty title="No limits apply to you">Your administrator has not set a plan or limit for your account.</Empty>
  return rows.map((r) => (
    <div className="meter-row" key={r.key}>
      <div className="top"><span><b>{r.title}</b> <span className="muted small">· {r.sub}</span></span><span className="num"><b>{money(r.spent, cur)}</b>{r.max > 0 && <span className="muted"> of {money(r.max, cur)}</span>}</span></div>
      {r.max > 0 && <><Meter value={r.spent} max={r.max} /><div className="top small muted"><span>{pct((r.spent / r.max) * 100)} used</span><span>{r.note}</span></div></>}
      {r.max > 0 && r.spent >= r.max && <Notice kind="bad">This limit has been reached. {r.key === 'plan' ? 'Ask an administrator for credit or a larger plan.' : 'Requests that this limit controls will be refused until the period resets or an administrator raises it.'}</Notice>}
    </div>))
}

export default function MyUsage() {
  const { start, end } = usePeriod()
  const [page, setPage] = useState(1)
  useEffect(() => setPage(1), [start, end])
  const d = useData(() => api.get('/api/v1/my/dashboard', { start, end }), [start, end])
  const q = useData(() => api.get('/api/v1/my/usage', { start, end, page, page_size: 15 }), [start, end, page])
  const cur = d.data?.summary.currency || 'USD'
  const s = d.data?.summary
  return (
    <>
      <PageHead title="My usage" actions={<Link className="btn" to="/keys">Get an API key</Link>}>What you have spent, what is left under your limits, and the requests behind it.</PageHead>
      <PeriodBar />
      <section className="section" aria-labelledby="lim-h">
        <div className="section-head"><h2 id="lim-h">Your limits</h2></div>
        {d.error ? <ErrorState error={d.error} onRetry={d.reload} /> : !d.data ? <Skel h={110} /> : <LimitMeters st={d.data.status} cur={cur} />}
      </section>
      <section className="section">
        {!s ? <Skel h={90} /> : <div className="figures">
          <div className="figure"><div className="k">Spend</div><div className="v">{money(s.cost, cur)}</div><div className="d">{s.change_percent == null ? 'First period on record' : `${s.change_percent >= 0 ? '▲' : '▼'} ${pct(Math.abs(s.change_percent), 1)} vs the period before`}</div></div>
          <div className="figure"><div className="k">Requests</div><div className="v">{compact(s.requests)}</div><div className="d">{num(s.requests)} completed</div></div>
          <div className="figure"><div className="k">Average per request</div><div className="v">{money(s.avg_cost_per_request, cur, { decimals: s.avg_cost_per_request < 0.01 ? 6 : 4 })}</div><div className="d">{compact(s.input_tokens)} in · {compact(s.output_tokens)} out</div></div>
        </div>}
      </section>
      <section className="section">
        <div className="section-head"><h2>Spend by model</h2></div>
        {!d.data ? <Skel h={240} /> : Object.keys(d.data.timeseries.series).length ? <SpendArea ts={d.data.timeseries} cur={cur} by="model" height={230} /> : <Empty title="No usage yet" action={<Link className="btn" to="/playground">Try the playground</Link>}>Make a request with your API key or in the playground and it appears here.</Empty>}
      </section>
      <section className="section">
        <div className="section-head"><h2>My requests</h2></div>
        <UsageTable q={q} page={page} size={15} onPage={setPage} cur={cur} showUser={false} />
      </section>
    </>
  )
}
