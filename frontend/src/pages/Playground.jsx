import { useEffect, useRef, useState } from 'react'
import Icon from '../components/Icon'
import { Empty, Notice, PageHead, Skel } from '../components/ui'
import { api, getToken } from '../lib/api'
import { useData } from '../lib/hooks'
import { moneyExact, num, providerName } from '../lib/format'

export default function Playground() {
  const models = useData(() => api.get('/api/v1/playground/models'), [])
  const [sel, setSel] = useState(''); const [system, setSystem] = useState(''); const [prompt, setPrompt] = useState('Explain in three sentences why a token-based cost model matters for an AI platform team.')
  const [stream, setStream] = useState(true); const [out, setOut] = useState(''); const [busy, setBusy] = useState(false); const [err, setErr] = useState(null); const [meta, setMeta] = useState(null)
  const abort = useRef(null)
  useEffect(() => { if (!sel && models.data?.items.length) { const m = models.data.items[0]; setSel(`${m.provider}|${m.model}`) } }, [models.data, sel])
  const cur = models.data?.items.find((m) => `${m.provider}|${m.model}` === sel)

  const run = async (e) => {
    e.preventDefault(); if (busy) return
    const [provider, model] = sel.split('|')
    const messages = [...(system.trim() ? [{ role: 'system', content: system.trim() }] : []), { role: 'user', content: prompt }]
    setBusy(true); setErr(null); setOut(''); setMeta(null)
    const ctl = new AbortController(); abort.current = ctl
    try {
      const res = await fetch('/api/v1/playground/chat', { method: 'POST', signal: ctl.signal, headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getToken()}` }, body: JSON.stringify({ provider, model, messages, stream, project_tag: 'playground' }) })
      if (!res.ok) { const j = await res.json().catch(() => ({})); throw Object.assign(new Error(j.error?.message || 'The request failed.'), { code: j.error?.code }) }
      if (!stream) { const j = await res.json(); setOut(j.content); setMeta(j); return }
      const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = ''
      for (;;) {
        const { done, value } = await reader.read(); if (done) break
        buf += dec.decode(value, { stream: true }); const parts = buf.split('\n\n'); buf = parts.pop()
        for (const p of parts) {
          const d = p.replace(/^data: /, ''); if (!d || d === '[DONE]') continue
          const j = JSON.parse(d)
          if (j.delta) setOut((o) => o + j.delta); else if (j.error) throw Object.assign(new Error(j.error.message), { code: j.error.code }); else setMeta(j)
        }
      }
    } catch (x) { if (x.name !== 'AbortError') setErr(x) } finally { setBusy(false) }
  }
  return <>
    <PageHead title="Playground">Send a real request through the same pipeline as your API key, and see exactly what it costs. Your prompt and the answer are not stored.</PageHead>
    {models.data && !models.data.items.length ? <Empty title="No models available to you">Ask an administrator to add a provider key and enable a model for you.</Empty> :
      <div className="cols-2-1">
        <form onSubmit={run} style={{ display: 'grid', gap: 14, alignContent: 'start' }}>
          <div className="form-grid">
            <div className="field"><label htmlFor="pm">Model</label>{!models.data ? <Skel h={38} /> : <select id="pm" value={sel} onChange={(e) => setSel(e.target.value)}>{models.data.items.map((m) => <option key={m.provider + m.model} value={`${m.provider}|${m.model}`}>{m.model} · {providerName(m.provider)}</option>)}</select>}
              {cur?.price && <span className="hint">{cur.price.input} in / {cur.price.output} out per {Number(cur.price.unit_tokens).toLocaleString('en-US')} tokens</span>}</div>
            <div className="field"><label htmlFor="ps2">Reply</label><label className="checkrow" style={{ minHeight: 38 }}><input id="ps2" type="checkbox" checked={stream} onChange={(e) => setStream(e.target.checked)} />Stream as it is written</label></div></div>
          <div className="field"><label htmlFor="psys">Instructions (optional)</label><input id="psys" type="text" value={system} onChange={(e) => setSystem(e.target.value)} placeholder="e.g. Answer as briefly as possible" /></div>
          <div className="field"><label htmlFor="pp">Your message</label><textarea id="pp" required rows={6} value={prompt} onChange={(e) => setPrompt(e.target.value)} /></div>
          <div className="actions"><button className="btn" disabled={busy || !sel || !prompt.trim()}><Icon name="send" size={16} />{busy ? 'Sending…' : 'Send request'}</button>{busy && <button type="button" className="btn secondary" onClick={() => abort.current?.abort()}>Stop</button>}</div>
        </form>
        <aside aria-live="polite">
          <div className="section" style={{ marginTop: 0 }}><div className="section-head"><h2>What it cost</h2></div>
            {err ? <Notice kind="bad"><b>{err.code ? err.code.replace(/_/g, ' ') : 'Request failed'}.</b> {err.message}</Notice> : meta ? <dl className="kv" style={{ gridTemplateColumns: '120px 1fr' }}>
              <dt>Cost</dt><dd><b style={{ font: '600 22px var(--display)' }}>{moneyExact(meta.cost.amount, meta.cost.currency)}</b><span className="muted small" style={{ display: 'block' }}>estimated from tokens</span></dd>
              <dt>Input tokens</dt><dd className="num" style={{ textAlign: 'left' }}>{num(meta.usage.input_tokens)}</dd><dt>Output tokens</dt><dd className="num" style={{ textAlign: 'left' }}>{num(meta.usage.output_tokens)}</dd><dt>Request ID</dt><dd className="mono small">{meta.request_id}</dd></dl>
              : <p className="muted">Send a request to see its token counts and cost here.</p>}</div></aside>
        <section style={{ gridColumn: '1 / -1' }}><div className="section" style={{ marginTop: 0 }}><div className="section-head"><h2>Reply</h2></div>
          <div className="panel" style={{ minHeight: 120, whiteSpace: 'pre-wrap' }}>{out || (busy ? <span className="muted">Waiting for the provider…</span> : <span className="muted">The reply appears here.</span>)}</div></div></section>
      </div>}
  </>
}
