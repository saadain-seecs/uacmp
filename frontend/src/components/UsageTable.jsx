import { useState } from 'react'
import { Empty, ErrorState, Modal, Pager, Tag, TableSkeleton } from './ui'
import { dateTime, moneyExact, money, num, providerColor, providerName } from '../lib/format'

export const STATUS = {
  success: ['ok', 'Completed'], refused: ['warn', 'Refused'], provider_error: ['bad', 'Provider error'], timeout: ['bad', 'Timed out'],
}
export const ERR_TEXT = {
  spending_limit_reached: 'A spending limit had been reached', credit_exhausted: 'Plan allowance and credits were used up', rate_limit_exceeded: 'Too many requests in a minute',
  model_disabled: 'The model is not enabled for this person', user_deactivated: 'The account was deactivated', provider_error: 'The provider returned an error', provider_timeout: 'The provider did not answer in time',
}

export default function UsageTable({ q, page, size, onPage, cur, showUser = true }) {
  const [open, setOpen] = useState(null)
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />
  if (!q.data) return <TableSkeleton cols={showUser ? 7 : 6} />
  const { items, total } = q.data
  if (!items.length) return <Empty title="No requests match">Try a wider date range or clear a filter.</Empty>
  return (
    <>
      <div className="tablewrap"><table className="ledger">
        <thead><tr><th>When</th>{showUser && <th>Person</th>}<th>Model</th><th>Status</th><th className="num">Input</th><th className="num">Output</th><th className="num">Cost</th></tr></thead>
        <tbody>{items.map((r) => {
          const [kind, label] = STATUS[r.status] || ['', r.status]
          return (
            <tr key={r.id} className="clickable" tabIndex={0} onClick={() => setOpen(r)} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setOpen(r))} aria-label={`Request ${r.request_id}`}>
              <td className="nowrap">{dateTime(r.requested_at)}{r.source === 'playground' && <span className="sub">Playground</span>}</td>
              {showUser && <td>{r.user_name}</td>}
              <td><span className="pdot"><i className="dot" style={{ background: providerColor(r.provider) }} />{r.model || '—'}</span>{r.project_tag && <span className="sub">{r.project_tag}</span>}</td>
              <td><Tag kind={kind}>{label}</Tag></td>
              <td className="num">{r.input_tokens != null ? num(r.input_tokens) : '—'}</td><td className="num">{r.output_tokens != null ? num(r.output_tokens) : '—'}</td>
              <td className="num">{r.status === 'success' ? money(r.cost, cur, { decimals: Number(r.cost) < 0.01 ? 6 : Number(r.cost) < 1 ? 4 : 2 }) : '—'}</td></tr>)
        })}</tbody></table></div>
      <Pager page={page} size={size} total={total} onPage={onPage} />
      {open && (
        <Modal drawer title="Request details" onClose={() => setOpen(null)}>
          <dl className="kv" style={{ marginTop: 16 }}>
            <dt>Request ID</dt><dd className="mono">{open.request_id}</dd>
            <dt>Time</dt><dd>{dateTime(open.requested_at)}</dd>
            <dt>Person</dt><dd>{open.user_name}</dd>
            <dt>Model</dt><dd>{open.model ? `${open.model} (${providerName(open.provider)})` : '—'}</dd>
            <dt>Status</dt><dd>{(STATUS[open.status] || [0, open.status])[1]}{open.error_code && ` · ${ERR_TEXT[open.error_code] || open.error_code}`}</dd>
            <dt>Tokens</dt><dd>{open.input_tokens != null ? `${num(open.input_tokens)} in · ${num(open.output_tokens)} out` : '—'}{open.is_estimated && ' (estimated by UACMP; the provider did not report usage)'}</dd>
            <dt>Cost</dt><dd>{open.status === 'success' ? moneyExact(open.cost, cur) : 'Not charged'}</dd>
            <dt>Latency</dt><dd>{open.latency_ms != null ? `${num(open.latency_ms)} ms` : '—'}</dd>
            <dt>Project tag</dt><dd>{open.project_tag || '—'}</dd>
            <dt>Source</dt><dd>{open.source === 'playground' ? 'Playground' : 'Gateway key'}</dd>
          </dl>
          <p className="muted small" style={{ marginTop: 18 }}>The prompt and the answer are never stored. UACMP keeps counts, cost and timing only.</p>
          <div className="form-actions"><button className="btn secondary" onClick={() => setOpen(null)}>Close</button></div>
        </Modal>
      )}
    </>
  )
}
