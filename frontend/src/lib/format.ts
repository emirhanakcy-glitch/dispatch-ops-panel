const TZ = 'Europe/Istanbul'

// ---------------------------------------------------------------- plaka
const TR_FOLD: Record<string, string> = {
  ç: 'C', Ç: 'C', ğ: 'G', Ğ: 'G', ı: 'I', İ: 'I', ö: 'O', Ö: 'O', ş: 'S', Ş: 'S', ü: 'U', Ü: 'U',
}
const PLATE_RE = /^(0[1-9]|[1-7]\d|8[01])\s*[-.]?\s*([A-Z]{1,3})\s*[-.]?\s*(\d{2,4})$/
const DIGITS_BY_LETTERS: Record<number, [number, number]> = { 1: [3, 4], 2: [3, 4], 3: [2, 3] }

export function foldUpper(s: string): string {
  return s.replace(/[çÇğĞıİöÖşŞüÜ]/g, (c) => TR_FOLD[c]).toUpperCase()
}

/** '34abc123' -> '34 ABC 123'. Geçersizse sadece büyük harfe çevirir (kullanıcı yazdığını kaybetmesin). */
export function formatPlate(input: string): string {
  const up = foldUpper(input.trim())
  const m = PLATE_RE.exec(up)
  if (m) {
    const [, il, letters, digits] = m
    const [lo, hi] = DIGITS_BY_LETTERS[letters.length]
    if (digits.length >= lo && digits.length <= hi) return `${il} ${letters} ${digits}`
  }
  return up.replace(/\s+/g, ' ')
}

export function isValidPlate(input: string): boolean {
  const up = foldUpper(input.trim())
  const m = PLATE_RE.exec(up)
  if (!m) return false
  const [lo, hi] = DIGITS_BY_LETTERS[m[2].length]
  return m[3].length >= lo && m[3].length <= hi
}

// ---------------------------------------------------------------- KM
/** '12,5' -> 12.5 | '' -> null | geçersiz -> undefined */
export function parseKm(text: string): number | null | undefined {
  const t = text.trim().replace(',', '.')
  if (!t) return null
  const n = Number(t)
  return Number.isFinite(n) && n >= 0 && n <= 5000 ? n : undefined
}

export function formatKm(n: number | null | undefined): string {
  if (n === null || n === undefined) return ''
  return String(n).replace('.', ',')
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`
  return `${(n / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
}

// ---------------------------------------------------------------- tarih / saat
/** Türkiye saatine göre bugün: 'YYYY-MM-DD' */
export function todayStr(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(new Date())
}

export function shiftDay(day: string, delta: number): string {
  const d = new Date(`${day}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + delta)
  return d.toISOString().slice(0, 10)
}

export function formatDayLong(day: string): string {
  return new Intl.DateTimeFormat('tr-TR', {
    timeZone: 'UTC', day: 'numeric', month: 'long', weekday: 'long',
  }).format(new Date(`${day}T12:00:00Z`))
}

/** Backend 'naive UTC' döndürür (Z yok); UTC olarak yorumla. */
export function parseUtc(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
}

export function formatDateTime(iso: string): string {
  const parts = new Intl.DateTimeFormat('tr-TR', {
    timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(parseUtc(iso))
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? ''
  return `${g('day')}.${g('month')}.${g('year')} ${g('hour')}:${g('minute')}`
}
