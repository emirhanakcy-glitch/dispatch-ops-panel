import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorMessage } from './api'
import type { Counts, RecordList, TowRecord } from './types'

export function recount(items: TowRecord[]): Counts {
  return {
    total: items.length,
    pending: items.filter((r) => r.status === 'pending').length,
    ready: items.filter((r) => r.can_send).length,
    sent: items.filter((r) => r.status === 'mail_sent').length,
    failed: items.filter((r) => r.status === 'mail_failed').length,
    sending: items.filter((r) => r.status === 'sending').length,
  }
}

const POLL_MS = 20_000

/** Seçili günün kayıtları. 20 sn'de bir ve uygulamaya dönünce sessizce yenilenir (webhook ile gelen SMS'ler görünsün). */
export function useRecords(day: string, enabled: boolean) {
  const [data, setData] = useState<RecordList | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)

  const refresh = useCallback(
    async (silent = false) => {
      const mine = ++seq.current
      if (!silent) setLoading(true)
      try {
        const d = await api.listRecords(day)
        if (mine !== seq.current) return
        setData(d)
        setError(null)
      } catch (e) {
        if (mine === seq.current && !silent) setError(errorMessage(e))
      } finally {
        if (mine === seq.current && !silent) setLoading(false)
      }
    },
    [day],
  )

  useEffect(() => {
    if (!enabled) return
    setData(null)
    void refresh()
  }, [refresh, enabled])

  useEffect(() => {
    if (!enabled) return
    const tick = () => {
      if (document.visibilityState === 'visible') void refresh(true)
    }
    const id = window.setInterval(tick, POLL_MS)
    document.addEventListener('visibilitychange', tick)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [refresh, enabled])

  const put = useCallback((rec: TowRecord) => {
    setData((d) => {
      if (!d) return d
      const exists = d.items.some((r) => r.id === rec.id)
      const items = exists ? d.items.map((r) => (r.id === rec.id ? rec : r)) : [rec, ...d.items]
      return { ...d, items, counts: recount(items) }
    })
  }, [])

  // Sunucu KM'yi arka planda hesaplıyorsa (adresler var, KM boş) sonucu kısa aralıklarla yokla
  const watching = useRef(new Set<number>())
  const watchKm = useCallback(
    (rec: TowRecord) => {
      if (rec.km !== null || !rec.pickup_location || !rec.dropoff_location || rec.is_locked) return
      if (watching.current.has(rec.id)) return
      watching.current.add(rec.id)
      const delays = [3000, 7000, 12000]
      const step = (i: number) => {
        window.setTimeout(async () => {
          try {
            const fresh = await api.getRecord(rec.id)
            if (fresh.km !== null) {
              put(fresh)
              watching.current.delete(rec.id)
              return
            }
          } catch {
            watching.current.delete(rec.id)
            return
          }
          if (i + 1 < delays.length) step(i + 1)
          else watching.current.delete(rec.id)
        }, delays[i])
      }
      step(0)
    },
    [put],
  )

  const upsert = useCallback(
    (rec: TowRecord) => {
      put(rec)
      watchKm(rec)
    },
    [put, watchKm],
  )

  const remove = useCallback((id: number) => {
    setData((d) => {
      if (!d) return d
      const items = d.items.filter((r) => r.id !== id)
      return { ...d, items, counts: recount(items) }
    })
  }, [])

  return { data, loading, error, refresh, upsert, remove }
}
