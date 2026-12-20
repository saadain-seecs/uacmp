import { useCallback, useEffect, useRef, useState } from 'react'

// Load data with a stable loading/error/reload contract. `deps` re-runs the request.
export function useData(fn, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true })
  const seq = useRef(0)
  const run = useCallback(() => {
    const id = ++seq.current
    set((s) => ({ ...s, loading: true, error: null }))
    Promise.resolve().then(fn).then(
      (data) => id === seq.current && set({ data, error: null, loading: false }),
      (error) => id === seq.current && set((s) => ({ data: s.data, error, loading: false })),
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { run() }, [run])
  return { ...state, reload: run }
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}
