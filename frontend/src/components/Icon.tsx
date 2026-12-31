const PATHS = {
  plus: ['M12 5v14M5 12h14'],
  camera: ['M4 8h3l2-3h6l2 3h3v11H4z', 'M12 17a4 4 0 100-8 4 4 0 000 8z'],
  image: ['M4 5h16v14H4z', 'M4 16l5-5 4 4 3-3 4 4', 'M9 9.5h.01'],
  check: ['M5 12.5l4.5 4.5L19 7.5'],
  x: ['M6 6l12 12M18 6L6 18'],
  lock: ['M6 11h12v9H6z', 'M8.5 11V8a3.5 3.5 0 017 0v3'],
  mail: ['M3 6h18v12H3z', 'M3 7l9 6.5L21 7'],
  send: ['M21 3L10 14', 'M21 3l-7 18-4-7-7-4z'],
  trash: ['M4 7h16', 'M9 7V4h6v3', 'M6 7l1 13h10l1-13', 'M10 11v6M14 11v6'],
  edit: ['M4 20l4-1L19 8l-3-3L5 16z', 'M14 7l3 3'],
  download: ['M12 4v11', 'M7 11l5 5 5-5', 'M5 20h14'],
  refresh: ['M20 11a8 8 0 10-2.3 5.7', 'M20 4v7h-7'],
  chevL: ['M15 5l-7 7 7 7'],
  chevR: ['M9 5l7 7-7 7'],
  chevDown: ['M5 9l7 7 7-7'],
  clipboard: ['M9 4h6v3H9z', 'M7 5H5v16h14V5h-2'],
  sliders: ['M4 7h10M18 7h2M4 17h2M10 17h10', 'M14 5v4M6 15v4'],
  truck: ['M3 7h11v9H3z', 'M14 10h4l3 3v3h-7z', 'M7 19a2 2 0 100-4 2 2 0 000 4z', 'M17 19a2 2 0 100-4 2 2 0 000 4z'],
  alert: ['M12 4l9 16H3z', 'M12 10v4M12 17.5v.1'],
  sparkle: ['M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z'],
  building: ['M5 21V5l7-2v18', 'M12 9h7v12', 'M8 9h.01M8 13h.01M8 17h.01M15 13h.01M15 17h.01'],
  copy: ['M8 8h11v12H8z', 'M5 16V4h11'],
  logout: ['M10 4H5v16h5', 'M14 8l4 4-4 4', 'M18 12H9'],
  info: ['M12 11v6M12 7.5v.1', 'M12 3a9 9 0 100 18 9 9 0 000-18z'],
} as const

export type IconName = keyof typeof PATHS

export function Icon({ name, className = 'size-5' }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${className}`}
      aria-hidden="true"
    >
      {PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  )
}

export function Spinner({ className = 'size-5' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`animate-spin ${className}`} fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" opacity=".25" />
      <path d="M21 12a9 9 0 00-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}
