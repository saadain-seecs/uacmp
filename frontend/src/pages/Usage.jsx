import { useEffect, useState } from 'react'
import { PeriodBar, usePeriod } from '../components/Period'
import UsageTable from '../components/UsageTable'
import { PageHead } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { providerName } from '../lib/format'

export default function Usage() {
  const { start, end } = usePeriod()
  const [f, setF] = useState({ user_id: '', provider: '', model_id: '', status: '', project_tag: '' })
  const [page, setPage] = useState(1)
  const size = 25
  const set = (k) => (e) => { setF((s) => ({ ...s, [k]: e.target.value })); setPage(1) }
  useEffect(() => setPage(1), [start, end])
  const users = useData(() => api.get('/api/v1/dashboard/by-user', { start, end }), [start, end])
  const models = useData(() => api.get('/api/v1/models'), [])
  const sum = useData(() => api.get('/api/v1/dashboard/summary', { start, end }), [start, end])
  const q = useData(() => api.get('/api/v1/usage', { start, end, ...f, page, page_size: size }), [start, end, f, page])
  const clear = Object.values(f).some(Boolean)
  return (
    <>
      <PageHead title="Usage explorer">Every request that went through the gateway or the playground, newest first. Select a row for details.</PageHead>
      <PeriodBar>
        <div className="filters">
          <label className="sr" htmlFor="f-user">Person</label>
          <select id="f-user" value={f.user_id} onChange={set('user_id')} style={{ width: 170 }}><option value="">Everyone</option>{users.data?.items.map((u) => <option key={u.user_id} value={u.user_id}>{u.name}</option>)}</select>
          <label className="sr" htmlFor="f-prov">Provider</label>
          <select id="f-prov" value={f.provider} onChange={set('provider')} style={{ width: 140 }}><option value="">All providers</option>{['openai', 'gemini', 'deepseek'].map((p) => <option key={p} value={p}>{providerName(p)}</option>)}</select>
          <label className="sr" htmlFor="f-model">Model</label>
          <select id="f-model" value={f.model_id} onChange={set('model_id')} style={{ width: 170 }}><option value="">All models</option>{models.data?.items.filter((m) => !f.provider || m.provider === f.provider).map((m) => <option key={m.id} value={m.id}>{m.model_name}</option>)}</select>
          <label className="sr" htmlFor="f-status">Status</label>
          <select id="f-status" value={f.status} onChange={set('status')} style={{ width: 150 }}><option value="">Any status</option><option value="success">Completed</option><option value="refused">Refused</option><option value="provider_error">Provider error</option><option value="timeout">Timed out</option></select>
          <label className="sr" htmlFor="f-tag">Project tag</label>
          <input id="f-tag" type="search" placeholder="Project tag" value={f.project_tag} onChange={set('project_tag')} style={{ width: 140 }} />
          {clear && <button className="btn ghost sm" onClick={() => { setF({ user_id: '', provider: '', model_id: '', status: '', project_tag: '' }); setPage(1) }}>Clear filters</button>}
        </div>
      </PeriodBar>
      <UsageTable q={q} page={page} size={size} onPage={setPage} cur={sum.data?.currency || 'USD'} />
    </>
  )
}
