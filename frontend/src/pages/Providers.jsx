import { useState } from 'react'
import Icon from '../components/Icon'
import { Confirm, Empty, ErrorState, Field, Modal, Notice, PageHead, TableSkeleton, Tabs, Tag, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { dateLong, providerColor, providerName } from '../lib/format'

const PROV = ['openai', 'gemini', 'deepseek']
const fmtP = (v) => Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 })

function Keys() {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/provider-keys'), [])
  const [dlg, setDlg] = useState(null); const [conf, setConf] = useState(null); const [testing, setTesting] = useState(null)
  const byProv = Object.fromEntries((q.data?.items || []).map((k) => [k.provider, k]))
  const test = async (k) => { setTesting(k.id); try { const r = await api.post(`/api/v1/provider-keys/${k.id}/test`); toast(r.ok ? `${providerName(k.provider)}: connected` : `${providerName(k.provider)}: ${r.detail}`, r.ok ? 'ok' : 'bad'); q.reload() } catch (e) { toast(e.message, 'bad') } setTesting(null) }
  return (
    <>
      <Notice kind="info">Provider keys are encrypted before they are stored and are never shown again after you save them. Only the last four characters stay visible.</Notice>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={4} rows={3} /> :
        <div className="tablewrap" style={{ marginTop: 14 }}><table className="ledger"><thead><tr><th>Provider</th><th>Key</th><th>Status</th><th>Updated</th><th /></tr></thead><tbody>
          {PROV.map((p) => { const k = byProv[p]; return (
            <tr key={p}><td><span className="pdot"><i className="dot" style={{ background: providerColor(p) }} /><b style={{ fontWeight: 600 }}>{providerName(p)}</b></span></td>
              <td className="mono">{k ? k.masked_key : <span className="muted">No key stored</span>}</td>
              <td>{k ? <Tag kind={k.status === 'active' ? 'ok' : 'bad'}>{k.status === 'active' ? 'Working' : 'Rejected by provider'}</Tag> : <Tag>Not set up</Tag>}</td>
              <td className="muted small">{k ? dateLong(k.updated_at) : '—'}</td>
              <td className="right nowrap">{k ? <>
                <button className="btn ghost sm" disabled={testing === k.id} onClick={() => test(k)}>{testing === k.id ? 'Testing…' : 'Test connection'}</button>
                <button className="btn ghost sm" onClick={() => setDlg({ provider: p, id: k.id })}>Replace</button>
                <button className="btn ghost sm" onClick={() => setConf(k)}>Remove</button></> : <button className="btn sm" onClick={() => setDlg({ provider: p })}><Icon name="plus" size={15} />Add key</button>}</td></tr>) })}</tbody></table></div>}
      {dlg && <KeyDialog {...dlg} onClose={() => setDlg(null)} onSaved={() => { setDlg(null); q.reload() }} />}
      {conf && <Confirm danger title={`Remove the ${providerName(conf.provider)} key?`} message="Requests to this provider will fail until you add a new key. Past usage is kept." confirmLabel="Remove key" onConfirm={async () => { await api.del(`/api/v1/provider-keys/${conf.id}`); toast('Key removed'); q.reload() }} onClose={() => setConf(null)} />}
    </>)
}
function KeyDialog({ provider, id, onClose, onSaved }) {
  const toast = useToast(); const [key, setKey] = useState(''); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { id ? await api.put(`/api/v1/provider-keys/${id}`, { api_key: key }) : await api.post('/api/v1/provider-keys', { provider, api_key: key }); toast(`${providerName(provider)} key saved`); onSaved() } catch (x) { setErr(x.message); setBusy(false) } }
  return <Modal title={`${id ? 'Replace' : 'Add'} ${providerName(provider)} key`} description="Paste the key from the provider's console. It is encrypted on save." onClose={onClose}>
    <form onSubmit={save}>{err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
      <Field label="API key"><input type="password" autoComplete="off" required minLength={8} value={key} onChange={(e) => setKey(e.target.value)} /></Field>
      <p className="muted small" style={{ marginTop: 10 }}>For a demo without real keys, start the key with <code>mock-</code>: UACMP then answers with simulated replies and still records real usage and cost.</p>
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy || key.length < 8}>Save key</button></div></form></Modal>
}

function PriceDialog({ model, onClose, onSaved }) {
  const toast = useToast(); const cur = model.price
  const [f, setF] = useState({ input_price: cur?.input_price ?? '', output_price: cur?.output_price ?? '', unit_tokens: cur?.unit_tokens ?? 1000000, effective_from: '' }); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { await api.post(`/api/v1/models/${model.id}/prices`, { input_price: String(f.input_price), output_price: String(f.output_price), unit_tokens: Number(f.unit_tokens), effective_from: f.effective_from ? new Date(f.effective_from).toISOString() : null }); toast('Price saved'); onSaved() } catch (x) { setErr(x.message); setBusy(false) } }
  return <Modal title={`Price for ${model.model_name}`} description="The new price applies to requests from its start time onward. Requests already recorded keep the price they were charged at." onClose={onClose} wide>
    <form onSubmit={save}>{err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
      <div className="form-grid">
        <Field label="Input price"><input type="number" step="any" min="0" required value={f.input_price} onChange={(e) => setF({ ...f, input_price: e.target.value })} /></Field>
        <Field label="Output price"><input type="number" step="any" min="0" required value={f.output_price} onChange={(e) => setF({ ...f, output_price: e.target.value })} /></Field>
        <Field label="Per how many tokens"><input type="number" min="1" required value={f.unit_tokens} onChange={(e) => setF({ ...f, unit_tokens: e.target.value })} /></Field>
        <Field label="Starts at" hint="Leave empty to start now."><input type="datetime-local" value={f.effective_from} onChange={(e) => setF({ ...f, effective_from: e.target.value })} /></Field></div>
      {model.price_history.length > 0 && <div style={{ marginTop: 18 }}><div className="label" style={{ marginBottom: 6 }}>Price history</div>
        <table className="ledger"><thead><tr><th>From</th><th className="num">Input</th><th className="num">Output</th><th className="num">Per tokens</th></tr></thead><tbody>{model.price_history.map((p) => <tr key={p.id}><td>{dateLong(p.effective_from)}</td><td className="num">{fmtP(p.input_price)}</td><td className="num">{fmtP(p.output_price)}</td><td className="num">{Number(p.unit_tokens).toLocaleString('en-US')}</td></tr>)}</tbody></table></div>}
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy}>Save price</button></div></form></Modal>
}
function AddModel({ onClose, onSaved }) {
  const toast = useToast(); const [f, setF] = useState({ provider: 'openai', model_name: '', input_price: '', output_price: '', unit_tokens: 1000000 }); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { await api.post('/api/v1/models', { ...f, input_price: String(f.input_price), output_price: String(f.output_price), unit_tokens: Number(f.unit_tokens) }); toast('Model added. Enable it when you are ready.'); onSaved() } catch (x) { setErr(x.message); setBusy(false) } }
  return <Modal title="Add a model" description="Use the exact model name the provider's API expects." onClose={onClose} wide>
    <form onSubmit={save}>{err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
      <div className="form-grid"><Field label="Provider"><select value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })}>{PROV.map((p) => <option key={p} value={p}>{providerName(p)}</option>)}</select></Field>
        <Field label="Model name"><input type="text" required value={f.model_name} onChange={(e) => setF({ ...f, model_name: e.target.value })} placeholder="e.g. gpt-4o-mini" /></Field>
        <Field label="Input price"><input type="number" step="any" min="0" required value={f.input_price} onChange={(e) => setF({ ...f, input_price: e.target.value })} /></Field>
        <Field label="Output price"><input type="number" step="any" min="0" required value={f.output_price} onChange={(e) => setF({ ...f, output_price: e.target.value })} /></Field>
        <Field label="Per how many tokens"><input type="number" min="1" required value={f.unit_tokens} onChange={(e) => setF({ ...f, unit_tokens: e.target.value })} /></Field></div>
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy}>Add model</button></div></form></Modal>
}
function Recalc({ models, onClose, onDone }) {
  const toast = useToast(); const today = new Date().toISOString().slice(0, 10)
  const [f, setF] = useState({ model_id: models[0]?.id, from: today, to: today }); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  return <Modal title="Recalculate past costs" description="Re-prices completed requests in a date range using the prices now on file, then rebuilds totals. Use this after correcting a backdated price. It is recorded in the audit log." onClose={onClose}>
    <form onSubmit={async (e) => { e.preventDefault(); setBusy(true); setErr(''); try { const r = await api.post('/api/v1/models/recalculate', { model_id: Number(f.model_id), from: f.from, to: f.to }); toast(`${r.records_changed} requests re-priced`); onDone() } catch (x) { setErr(x.message); setBusy(false) } }}>
      {err && <div style={{ marginBottom: 12 }}><Notice kind="bad">{err}</Notice></div>}
      <div className="form-grid"><Field label="Model"><select value={f.model_id} onChange={(e) => setF({ ...f, model_id: e.target.value })}>{models.map((m) => <option key={m.id} value={m.id}>{m.model_name}</option>)}</select></Field>
        <Field label="From"><input type="date" required value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} /></Field><Field label="To"><input type="date" required value={f.to} min={f.from} onChange={(e) => setF({ ...f, to: e.target.value })} /></Field></div>
      <div className="form-actions"><button type="button" className="btn secondary" onClick={onClose}>Cancel</button><button className="btn" disabled={busy}>Recalculate</button></div></form></Modal>
}

function Models() {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/models'), [])
  const [price, setPrice] = useState(null); const [add, setAdd] = useState(false); const [recalc, setRecalc] = useState(false)
  const toggle = async (m) => { try { await api.patch(`/api/v1/models/${m.id}`, { enabled: !m.enabled }); toast(`${m.model_name} ${m.enabled ? 'disabled' : 'enabled'}`); q.reload() } catch (e) { toast(e.message, 'bad') } }
  return (
    <>
      <div className="actions" style={{ marginBottom: 14 }}><button className="btn" onClick={() => setAdd(true)}><Icon name="plus" size={16} />Add model</button><button className="btn secondary" onClick={() => setRecalc(true)} disabled={!q.data?.items.length}><Icon name="refresh" size={16} />Recalculate past costs</button></div>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={5} /> : !q.data.items.length ? <Empty title="No models yet">Add a model to start pricing requests.</Empty> :
        <div className="tablewrap"><table className="ledger"><thead><tr><th>Model</th><th className="num">Input price</th><th className="num">Output price</th><th>Per</th><th>Available</th><th /></tr></thead><tbody>
          {q.data.items.map((m) => <tr key={m.id}>
            <td><span className="pdot"><i className="dot" style={{ background: providerColor(m.provider) }} /><b style={{ fontWeight: 600 }}>{m.model_name}</b></span><span className="sub">{providerName(m.provider)}{!m.has_key && ' · no provider key yet'}</span></td>
            <td className="num">{m.price ? fmtP(m.price.input_price) : '—'}</td><td className="num">{m.price ? fmtP(m.price.output_price) : '—'}</td><td className="muted small">{m.price ? `${Number(m.price.unit_tokens).toLocaleString('en-US')} tokens` : ''}</td>
            <td><label className="checkrow"><input type="checkbox" role="switch" checked={m.enabled} onChange={() => toggle(m)} aria-label={`${m.model_name} available`} /><span>{m.enabled ? 'On' : 'Off'}</span></label></td>
            <td className="right"><button className="btn ghost sm" onClick={() => setPrice(m)}>Set price</button></td></tr>)}</tbody></table></div>}
      <p className="muted small" style={{ marginTop: 14 }}>Prices are per the number of tokens shown, in the organisation currency. The seeded prices are samples; check your provider's current price list before relying on any cost.</p>
      {price && <PriceDialog model={price} onClose={() => setPrice(null)} onSaved={() => { setPrice(null); q.reload() }} />}
      {add && <AddModel onClose={() => setAdd(false)} onSaved={() => { setAdd(false); q.reload() }} />}
      {recalc && <Recalc models={q.data.items} onClose={() => setRecalc(false)} onDone={() => setRecalc(false)} />}
    </>)
}

export default function Providers() {
  const [tab, setTab] = useState('keys')
  return <><PageHead title="Providers and prices">Connect the AI providers, choose which models people can use, and keep prices current.</PageHead>
    <Tabs value={tab} onChange={setTab} tabs={[['keys', 'Provider keys'], ['models', 'Models and prices']]} />{tab === 'keys' ? <Keys /> : <Models />}</>
}
