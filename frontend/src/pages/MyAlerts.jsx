import { Empty, ErrorState, PageHead, Skel, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { ago } from '../lib/format'
import { kindOf } from './Alerts'

export default function MyAlerts() {
  const q = useData(() => api.get('/api/v1/my/alerts'), [])
  return <><PageHead title="My alerts">Warnings about your own spending limits.</PageHead>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <Skel h={160} /> : !q.data.items.length ? <Empty title="No alerts">You will see a warning here when your spend nears a limit.</Empty> :
      q.data.items.map((a) => { const [k, l] = kindOf(a); return <div key={a.id} className="meter-row" style={{ gridTemplateColumns: 'auto 1fr auto', alignItems: 'center', gap: 12 }}><Tag kind={k}>{l}</Tag><span>{a.message}</span><span className="muted small nowrap">{ago(a.created_at)}</span></div> })}</>
}
