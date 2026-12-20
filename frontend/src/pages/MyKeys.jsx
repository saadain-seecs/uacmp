import { useState } from 'react'
import Icon from '../components/Icon'
import { Confirm, CopyButton, Empty, ErrorState, Field, Modal, Notice, PageHead, TableSkeleton, Tag, useToast } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/hooks'
import { ago, dateLong } from '../lib/format'

const snippet = (key = 'uacmp_YOUR_KEY') => `curl ${location.origin}/v1/gateway/chat \\
  -H "Authorization: Bearer ${key}" \\
  -H "Content-Type: application/json" \\
  -d '{
    "provider": "openai",
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Say hello"}],
    "project_tag": "my-first-call"
  }'`

export default function MyKeys() {
  const toast = useToast(); const q = useData(() => api.get('/api/v1/my/gateway-keys'), [])
  const [dlg, setDlg] = useState(false); const [label, setLabel] = useState(''); const [made, setMade] = useState(null); const [del, setDel] = useState(null); const [busy, setBusy] = useState(false)
  const create = async (e) => { e.preventDefault(); setBusy(true); try { const k = await api.post('/api/v1/my/gateway-keys', { label }); setDlg(false); setLabel(''); setMade(k); q.reload() } catch (x) { toast(x.message, 'bad') } setBusy(false) }
  return <>
    <PageHead title="My API keys" actions={<button className="btn" onClick={() => setDlg(true)}><Icon name="plus" size={16} />Create key</button>}>Use a key to call OpenAI, Gemini or DeepSeek through UACMP. Every request is priced and counted against your limits.</PageHead>
    {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : !q.data ? <TableSkeleton cols={4} rows={3} /> : !q.data.items.length ? <Empty title="You have no keys yet" action={<button className="btn" onClick={() => setDlg(true)}>Create your first key</button>}>A key is shown once when you create it. Keep it somewhere safe.</Empty> :
      <div className="tablewrap"><table className="ledger"><thead><tr><th>Name</th><th>Key</th><th>Created</th><th>Last used</th><th>Status</th><th /></tr></thead><tbody>
        {q.data.items.map((k) => <tr key={k.id} style={k.status !== 'active' ? { opacity: .55 } : undefined}><td><b style={{ fontWeight: 600 }}>{k.label}</b></td><td className="mono">{k.prefix}…</td><td>{dateLong(k.created_at)}</td><td className="muted">{k.last_used_at ? ago(k.last_used_at) : 'Never'}</td>
          <td><Tag kind={k.status === 'active' ? 'ok' : ''}>{k.status === 'active' ? 'Active' : 'Revoked'}</Tag></td><td className="right">{k.status === 'active' && <button className="btn ghost sm" onClick={() => setDel(k)}>Revoke</button>}</td></tr>)}</tbody></table></div>}
    <section className="section"><div className="section-head"><h2>Make your first call</h2><CopyButton text={snippet()} label="Copy example" /></div>
      <pre className="code">{snippet()}</pre>
      <p className="muted small" style={{ marginTop: 10 }}>Add <code>"stream": true</code> for streamed replies. The response includes token counts and the cost of the call. UACMP never stores your prompts or the answers.</p></section>
    {dlg && <Modal title="Create an API key" description="Name it after where you will use it, such as “laptop” or “nightly job”." onClose={() => setDlg(false)}>
      <form onSubmit={create}><Field label="Key name"><input type="text" required maxLength={100} value={label} onChange={(e) => setLabel(e.target.value)} /></Field>
        <div className="form-actions"><button type="button" className="btn secondary" onClick={() => setDlg(false)}>Cancel</button><button className="btn" disabled={busy || !label.trim()}>Create key</button></div></form></Modal>}
    {made && <Modal wide title="Copy your new key now" onClose={() => setMade(null)}>
      <Notice kind="warn">This is the only time the full key is shown. If you lose it, revoke it and create another.</Notice>
      <div className="panel mono" style={{ margin: '14px 0', wordBreak: 'break-all', fontSize: 15 }}>{made.key}</div>
      <pre className="code">{snippet(made.key)}</pre>
      <div className="form-actions"><CopyButton text={made.key} label="Copy key" /><button className="btn" onClick={() => setMade(null)}>I have saved it</button></div></Modal>}
    {del && <Confirm danger title={`Revoke “${del.label}”?`} message="Anything using this key stops working immediately. This cannot be undone." confirmLabel="Revoke key" onConfirm={async () => { await api.del(`/api/v1/my/gateway-keys/${del.id}`); toast('Key revoked'); q.reload() }} onClose={() => setDel(null)} />}
  </>
}
