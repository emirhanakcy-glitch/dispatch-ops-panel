import { formatPlate } from '../lib/format'

const SIZES = {
  sm: { text: 'text-lg', band: 'text-[9px] px-1' },
  md: { text: 'text-2xl', band: 'text-[10px] px-1.5' },
  lg: { text: 'text-3xl min-[360px]:text-4xl', band: 'text-xs px-2' },
} as const

/** Türk plakası görünümü: sol mavi TR bandı, beyaz zemin, siyah dar harfler. Uygulamanın tek "imza" öğesi. */
export function PlateBadge({ plate, size = 'md' }: { plate: string | null | undefined; size?: keyof typeof SIZES }) {
  const s = SIZES[size]
  const text = plate ? formatPlate(plate) : ''
  if (!text) {
    return (
      <span className="inline-flex items-center rounded-[7px] border-2 border-dashed border-ink-soft px-3 py-1 text-sm font-bold text-ink-soft">
        Plaka yok
      </span>
    )
  }
  return (
    <span
      className="inline-flex max-w-full min-w-0 items-stretch overflow-hidden rounded-[7px] border-2 border-ink bg-white"
      role="img"
      aria-label={`Plaka ${text}`}
    >
      <span className={`flex shrink-0 items-center bg-sign font-black leading-none text-white ${s.band}`}>TR</span>
      <span className={`min-w-0 truncate px-2.5 py-0.5 font-plate font-extrabold leading-tight tracking-[0.08em] text-ink tabular-nums ${s.text}`}>
        {text}
      </span>
    </span>
  )
}
