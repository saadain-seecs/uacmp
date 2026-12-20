import { createContext, useContext, useMemo, useState } from 'react'
import { addDays, iso } from '../lib/format'

const Ctx = createContext(null)
export const usePeriod = () => useContext(Ctx)

const today = () => new Date()
const PRESETS = {
  '7d': { label: '7 days', range: () => [addDays(today(), -6), today()] },
  '30d': { label: '30 days', range: () => [addDays(today(), -29), today()] },
  mtd: { label: 'This month', range: () => [new Date(today().getFullYear(), today().getMonth(), 1), today()] },
  '90d': { label: '90 days', range: () => [addDays(today(), -89), today()] },
}

export function PeriodProvider({ children }) {
  const [preset, setPreset] = useState('30d')
  const [custom, setCustom] = useState(null)
  const value = useMemo(() => {
    const [s, e] = custom ? custom.map((x) => new Date(`${x}T00:00:00`)) : PRESETS[preset].range()
    return { preset: custom ? 'custom' : preset, start: iso(s), end: iso(e), days: Math.round((e - s) / 864e5) + 1,
      setPreset: (p) => { setCustom(null); setPreset(p) }, setCustom: (a, b) => a && b && a <= b && setCustom([a, b]) }
  }, [preset, custom])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function PeriodBar({ children }) {
  const p = usePeriod()
  return (
    <div className="periodbar">
      <div className="seg" role="group" aria-label="Period">
        {Object.entries(PRESETS).map(([k, v]) => <button key={k} aria-pressed={p.preset === k} onClick={() => p.setPreset(k)}>{v.label}</button>)}
      </div>
      <div className="daterange">
        <label className="sr" htmlFor="p-from">From</label><input id="p-from" type="date" value={p.start} max={p.end} onChange={(e) => p.setCustom(e.target.value, p.end)} />
        <span className="muted">to</span>
        <label className="sr" htmlFor="p-to">To</label><input id="p-to" type="date" value={p.end} min={p.start} onChange={(e) => p.setCustom(p.start, e.target.value)} />
      </div>
      <span className="grow" />
      {children}
    </div>
  )
}
