import { useEffect, useState } from 'react'
import { Button } from '../components/Button'
import { EditRecordSheet } from '../components/EditRecordSheet'
import { Icon, Spinner } from '../components/Icon'
import { MailSheet } from '../components/MailSheet'
import { RecordCard } from '../components/RecordCard'
import { formatDayLong, shiftDay, todayStr } from '../lib/format'
import type { Company, RecordList, TowRecord } from '../lib/types'

type Filter = 'all' | 'pending' | 'sent' | 'failed'

interface Props {
  day: string
  setDay: (d: string) => void
  data: RecordList | null
  loading: boolean
  error: string | null
  refresh: (silent?: boolean) => void
  onUpdate: (rec: TowRecord) => void
  onRemove: (id: number) => void
  focusId: number | null
  companies: Company[]
  defaultCompanyCode: string
  onGoSettings: () => void
  onGoNew: () => void
}

function matches(r: TowRecord, f: Filter): boolean {
  if (f === 'all') return true
  if (f === 'pending') return r.status === 'pending' || r.status === 'sending'
  if (f === 'sent') return r.status === 'mail_sent'
  return r.status === 'mail_failed'
}

/** Ekran 2: gün içi araç kartları, durum filtreleri, KM ve 4 fotoğraf yuvası. */
export function TodayPage({
  day, setDay, data, loading, error, refresh, onUpdate, onRemove, focusId, companies, defaultCompanyCode,
  onGoSettings, onGoNew,
}: Props) {
  const [filter, setFilter] = useState<Filter>('all')
  const [expandedId, setExpandedId] = useState<number | null>(null)
  const [mailId, setMailId] = useState<number | null>(null)
  const [editId, setEditId] = useState<number | null>(null)

  const items = data?.items ?? []
  const counts = data?.counts
  const isToday = day === todayStr()

  useEffect(() => {
    if (focusId === null) return
    setFilter('all')
    setExpandedId(focusId)
    const t = window.setTimeout(() => {
      document.getElementById(`rec-${focusId}`)?.scrollIntoView?.({ block: 'start' })
    }, 120)
    return () => window.clearTimeout(t)
  }, [focusId, data?.items.length])

  const visible = items.filter((r) => matches(r, filter))
  const mailRec = items.find((r) => r.id === mailId) ?? null
  const editRec = items.find((r) => r.id === editId) ?? null

  const segments: { key: Filter; label: string; n: number; show: boolean }[] = [
    { key: 'all', label: 'Tümü', n: counts?.total ?? 0, show: true },
    { key: 'pending', label: 'Fotoğraf/KM Bekliyor', n: (counts?.pending ?? 0) + (counts?.sending ?? 0), show: true },
    { key: 'sent', label: 'Mail Gönderildi', n: counts?.sent ?? 0, show: true },
    { key: 'failed', label: 'Mail Hatası', n: counts?.failed ?? 0, show: (counts?.failed ?? 0) > 0 },
  ]

  return (
    <div className="flex flex-col gap-4">
      {/* Gün seçici */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setDay(shiftDay(day, -1))}
          aria-label="Önceki gün"
          className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-surface active:translate-y-[2px]"
        >
          <Icon name="chevL" />
        </button>
        <div className="min-w-0 flex-1 text-center">
          <p className="truncate text-xl font-black">{isToday ? 'Bugün' : formatDayLong(day)}</p>
          {isToday && <p className="text-base text-ink-soft">{formatDayLong(day)}</p>}
        </div>
        <button
          type="button"
          onClick={() => setDay(shiftDay(day, 1))}
          disabled={isToday}
          aria-label="Sonraki gün"
          className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-surface active:translate-y-[2px] disabled:opacity-35"
        >
          <Icon name="chevR" />
        </button>
        <button
          type="button"
          onClick={() => refresh()}
          aria-label="Listeyi yenile"
          className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-ink text-white active:translate-y-[2px]"
        >
          <Icon name="refresh" className={loading ? 'size-5 animate-spin' : 'size-5'} />
        </button>
      </div>
      {!isToday && (
        <Button variant="outline" onClick={() => setDay(todayStr())}>
          Bugüne dön
        </Button>
      )}

      {/* Filtreler */}
      <div role="tablist" aria-label="Durum filtresi" className={`grid gap-2 ${segments.filter((s) => s.show).length === 4 ? 'grid-cols-4' : 'grid-cols-3'}`}>
        {segments
          .filter((s) => s.show)
          .map((s) => {
            const on = filter === s.key
            return (
              <button
                key={s.key}
                type="button"
                role="tab"
                aria-selected={on}
                onClick={() => setFilter(s.key)}
                className={`flex min-h-[72px] flex-col items-center justify-center rounded-[14px] border-2 px-1 py-1.5 text-center leading-tight active:translate-y-[2px] ${
                  on ? 'border-ink bg-ink text-white' : 'border-ink bg-surface text-ink'
                }`}
              >
                <span className="text-2xl font-black tabular-nums">{s.n}</span>
                <span className="text-[13px] font-bold">{s.label}</span>
              </button>
            )
          })}
      </div>

      {counts && counts.ready > 0 && filter !== 'pending' && (
        <button
          type="button"
          onClick={() => setFilter('pending')}
          className="flex min-h-12 items-center justify-between gap-2 rounded-[12px] border-2 border-ink bg-beacon px-3.5 text-left text-base font-black active:translate-y-[2px]"
        >
          <span>{counts.ready} kayıt gönderime hazır</span>
          <Icon name="send" />
        </button>
      )}

      {/* Liste */}
      {error && !data && (
        <div className="rounded-[14px] border-2 border-stop bg-stop-soft p-4 text-stop">
          <p className="text-base font-bold">{error}</p>
          <Button variant="outline" icon="refresh" className="mt-3" onClick={() => refresh()}>
            Tekrar dene
          </Button>
        </div>
      )}

      {loading && !data && (
        <p className="flex items-center justify-center gap-2 py-10 text-base font-bold text-ink-soft">
          <Spinner /> Kayıtlar yükleniyor…
        </p>
      )}

      {data && visible.length === 0 && (
        <div className="rounded-[16px] border-2 border-dashed border-ink/50 p-6 text-center">
          <Icon name="truck" className="mx-auto size-10 text-ink-soft" />
          <p className="mt-2 text-lg font-black">
            {items.length === 0 ? (isToday ? 'Bugün henüz kayıt yok' : 'Bu günde kayıt yok') : 'Bu filtrede kayıt yok'}
          </p>
          <p className="mt-1 text-base text-ink-soft">
            {items.length === 0 && isToday ? "Sigortadan gelen SMS’i yapıştırarak ilk kaydı açın." : 'Başka bir filtre seçin.'}
          </p>
          {items.length === 0 && isToday && (
            <Button variant="primary" size="lg" icon="plus" className="mt-4" onClick={onGoNew}>
              Yeni kayıt
            </Button>
          )}
        </div>
      )}

      <div className="flex flex-col gap-3.5">
        {visible.map((r) => (
          <RecordCard
            key={r.id}
            record={r}
            expanded={expandedId === r.id}
            onToggle={() => setExpandedId(expandedId === r.id ? null : r.id)}
            onUpdate={onUpdate}
            onOpenMail={() => setMailId(r.id)}
            onEdit={() => setEditId(r.id)}
          />
        ))}
      </div>

      <MailSheet
        record={mailRec}
        open={mailId !== null && mailRec !== null}
        onClose={() => setMailId(null)}
        onUpdate={onUpdate}
        onEdit={(rec) => setEditId(rec.id)}
        onGoSettings={onGoSettings}
      />
      <EditRecordSheet
        record={editRec}
        open={editId !== null && editRec !== null}
        companies={companies}
        defaultCompanyCode={defaultCompanyCode}
        onClose={() => setEditId(null)}
        onSaved={onUpdate}
        onDeleted={(id) => {
          onRemove(id)
          setExpandedId(null)
        }}
        onGoSettings={onGoSettings}
      />
    </div>
  )
}
