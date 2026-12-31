import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { vi } from 'vitest'
import { FeedbackProvider } from '../components/Feedback'
import type { Company, TowRecord } from '../lib/types'

export function renderUi(ui: ReactElement) {
  return render(<FeedbackProvider>{ui}</FeedbackProvider>)
}

export function makeRecord(over: Partial<TowRecord> = {}): TowRecord {
  return {
    id: 1, record_date: '2026-12-14', company_code: 'INSA1', company_name: 'Insurer A', service_number: null,
    plate: '34 ABC 123', pickup_location: 'Kadıköy', dropoff_location: 'Pendik', km: 14.5, km_source: 'manual',
    status: 'pending', status_label: 'Fotoğraf/KM Bekliyor', is_locked: false, can_send: false,
    missing: ['4 fotoğraf'], photos: [], photo_count: 0, mail_to: null, mail_sent_at: null,
    mail_error: null, excel_synced: false, source: 'web', created_at: '2026-12-14T09:00:00',
    ...over,
  }
}

export function makePhotos(n: number): TowRecord['photos'] {
  return Array.from({ length: n }, (_, i) => ({
    id: 100 + i, position: i + 1, url: `/api/photos/${100 + i}`, size_bytes: 500_000, width: 1600, height: 1200,
  }))
}

export const company = (over: Partial<Company> = {}): Company => ({
  id: 1, code: 'INSA1', name: 'Insurer A', email: 'claims@insurer-a.example', recipients: ['claims@insurer-a.example'], is_active: true, is_default: false, ...over,
})

export interface Call { method: string; url: string; body: unknown }
type Handler = (c: Call) => { status?: number; body?: unknown } | Promise<{ status?: number; body?: unknown }>

/** fetch'i yönlendirme tablosuyla taklit eder. Anahtar: "METHOD /yol" (sorgu dizesi hariç). */
export function mockFetch(routes: Record<string, Handler>) {
  const calls: Call[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    const call = { method, url, body }
    calls.push(call)
    const h = routes[`${method} ${url.split('?')[0]}`]
    if (!h) return new Response(JSON.stringify({ detail: `mock yok: ${method} ${url}` }), { status: 500 })
    const r = await h(call)
    return new Response(JSON.stringify(r.body ?? null), {
      status: r.status ?? 200, headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fn)
  return calls
}
