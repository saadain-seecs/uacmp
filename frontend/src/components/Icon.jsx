const P = {
  overview: 'M4 19V9m5 10V5m5 14v-7m5 7V8',
  usage: 'M4 6h16M4 12h16M4 18h10',
  people: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zm-6 9a6 6 0 0112 0M17 11a3 3 0 100-6m1.5 6.2A5.5 5.5 0 0121 20',
  key: 'M14.5 9.5a4 4 0 11-1.2 2.9L4 21v-3h3v-3h3l2.8-2.8',
  plans: 'M4 7h16v4H4zM4 13h10v4H4z',
  report: 'M7 3h8l4 4v14H7zM14 3v5h5M10 13h6M10 17h6',
  bell: 'M6 16V11a6 6 0 1112 0v5l1.5 2h-15zM10 20a2 2 0 004 0',
  audit: 'M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6zM9 12l2 2 4-4',
  play: 'M8 5l11 7-11 7z',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0',
  plus: 'M12 5v14M5 12h14',
  download: 'M12 4v11m-4-4l4 4 4-4M5 20h14',
  x: 'M6 6l12 12M18 6L6 18',
  check: 'M5 12.5l4.5 4.5L19 7',
  alert: 'M12 4l9 16H3zM12 10v4m0 3v.1',
  info: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v5m0-8v.1',
  menu: 'M4 7h16M4 12h16M4 17h16',
  copy: 'M9 9h10v11H9zM5 15V4h10',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zm10 3a3 3 0 100-6 3 3 0 000 6z',
  trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13',
  refresh: 'M20 11a8 8 0 10-2.3 5.7M20 5v6h-6',
  send: 'M4 12l16-8-6 17-3-7z',
}
export default function Icon({ name, size = 18, ...rest }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...rest}>
      <path d={P[name] || P.info} />
    </svg>
  )
}
