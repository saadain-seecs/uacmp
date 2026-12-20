import { Area, AreaChart, Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { MODEL_SHADES, compact, dateShort, money, providerColor, providerName, sym } from '../lib/format'

const axis = { fontSize: 12.5, fill: '#62726f' }
const tick = (cur) => (v) => `${sym(cur).trim()}${compact(v)}`

function Tip({ active, payload, label, cur, names, total }) {
  if (!active || !payload?.length) return null
  const rows = payload.filter((p) => p.value != null && p.dataKey !== '_t')
  return (
    <div style={{ background: '#14211f', color: '#fff', padding: '9px 12px', borderRadius: 4, fontSize: 13.5, minWidth: 170, boxShadow: '0 6px 20px rgba(0,0,0,.25)' }}>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>{dateShort(label)}</div>
      {rows.map((p) => <div key={p.dataKey} style={{ display: 'flex', justifyContent: 'space-between', gap: 14 }}>
        <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}><i className="dot" style={{ background: p.color || p.stroke }} />{names?.[p.dataKey] ?? p.name ?? p.dataKey}</span>
        <b style={{ fontVariantNumeric: 'tabular-nums' }}>{money(p.value, cur)}</b></div>)}
      {total && rows.length > 1 && <div style={{ borderTop: '1px solid #3a4a47', marginTop: 5, paddingTop: 4, display: 'flex', justifyContent: 'space-between' }}><span>Total</span><b>{money(rows.reduce((a, r) => a + r.value, 0), cur)}</b></div>}
    </div>
  )
}

// Daily spend stacked by provider (or model). series: {name: number[]}
export function SpendArea({ ts, cur, by = 'provider', height = 260 }) {
  if (!ts) return null
  const keys = Object.keys(ts.series)
  const data = ts.days.map((d, i) => ({ d, ...Object.fromEntries(keys.map((k) => [k, ts.series[k][i]])) }))
  const color = (k, i) => (by === 'provider' ? providerColor(k) : MODEL_SHADES[i % MODEL_SHADES.length])
  const names = by === 'provider' ? Object.fromEntries(keys.map((k) => [k, providerName(k)])) : undefined
  return (
    <div>
      <div className="runway-legend" style={{ marginBottom: 8 }}>{keys.map((k, i) => <span key={k}><i style={{ borderColor: color(k, i) }} />{names?.[k] ?? k}</span>)}</div>
      <div role="img" aria-label="Daily spend over the selected period" style={{ height }}>
        <ResponsiveContainer>
          <AreaChart data={data} margin={{ top: 6, right: 6, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="#d3dbd9" strokeDasharray="2 4" />
            <XAxis dataKey="d" tick={axis} tickFormatter={dateShort} tickLine={false} axisLine={{ stroke: '#14211f' }} minTickGap={34} />
            <YAxis tick={axis} tickFormatter={tick(cur)} tickLine={false} axisLine={false} width={48} />
            <Tooltip content={<Tip cur={cur} names={names} total />} cursor={{ stroke: '#14211f', strokeWidth: 1 }} />
            {keys.map((k, i) => <Area key={k} type="monotone" dataKey={k} stackId="1" stroke={color(k, i)} fill={color(k, i)} fillOpacity={0.82} strokeWidth={1.2} isAnimationActive={false} />)}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

// The month "runway": daily bars, cumulative spend, projection to month end and the budget line.
export function Runway({ r, height = 300 }) {
  const cur = r.currency
  const todayIdx = r.days.length - 1
  const total = r.days_in_month
  const first = new Date(`${r.month_start}T00:00:00`)
  let cum = 0
  const data = Array.from({ length: total }, (_, i) => {
    const d = new Date(first); d.setDate(i + 1)
    const day = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    if (i <= todayIdx) { cum += Number(r.daily[i]); return { d: day, daily: Number(r.daily[i]), actual: cum, projected: i === todayIdx ? cum : null } }
    return { d: day, daily: null, actual: null, projected: Number(r.spent) + Number(r.pace_per_day) * (i - todayIdx) }
  })
  const budget = r.budget != null ? Number(r.budget) : null
  const max = Math.max(budget ?? 0, Number(r.projected), 1) * 1.08
  return (
    <div role="img" aria-label={`Month to date spend ${money(r.spent, cur)}, projected ${money(r.projected, cur)}${budget ? ` against a budget of ${money(budget, cur)}` : ''}`} style={{ height }}>
      <ResponsiveContainer>
        <ComposedChart data={data} margin={{ top: 14, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="#d3dbd9" strokeDasharray="2 4" />
          <XAxis dataKey="d" tick={axis} tickFormatter={(v) => String(Number(v.slice(8)))} tickLine={false} axisLine={{ stroke: '#14211f' }} interval={2} />
          <YAxis yAxisId="c" domain={[0, max]} tick={axis} tickFormatter={tick(cur)} tickLine={false} axisLine={false} width={48} />
          <YAxis yAxisId="d" orientation="right" hide domain={[0, Math.max(...r.daily.map(Number), 1) * 4.2]} />
          <Tooltip content={<Tip cur={cur} names={{ daily: 'That day', actual: 'Spent so far', projected: 'Projected' }} />} cursor={{ stroke: '#14211f' }} />
          <Bar yAxisId="d" dataKey="daily" fill="#0f5c5c" fillOpacity={0.45} barSize={9} isAnimationActive={false} />
          {budget != null && <ReferenceLine yAxisId="c" y={budget} stroke="#c58a00" strokeWidth={2} label={{ value: `Budget ${money(budget, cur)}`, position: 'insideBottomLeft', fill: '#8a6200', fontSize: 13, fontWeight: 600, dy: 16, dx: 6 }} />}
          <Line yAxisId="c" dataKey="projected" stroke={r.projected_over_budget ? '#b3342a' : '#0f5c5c'} strokeWidth={2.4} strokeDasharray="6 5" dot={false} isAnimationActive={false} />
          <Line yAxisId="c" dataKey="actual" stroke="#0a3f3f" strokeWidth={3} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
