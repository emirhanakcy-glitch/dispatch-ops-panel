import { useEffect, useState } from 'react'
import { api, errorMessage } from '../lib/api'
import { formatDateTime, formatKm, parseKm } from '../lib/format'
import type { TowRecord } from '../lib/types'
import { Button } from './Button'
import { useFeedback } from './Feedback'
import { Icon } from './Icon'
import { PhotoSlots } from './PhotoSlots'
import { PlateBadge } from './PlateBadge'
import { StatusBadge } from './StatusBadge'

interface Props {
  record: TowRecord
  expanded: boolean
  onToggle: () => void
  onUpdate: (rec: TowRecord) => void
  onOpenMail: () => void
  onEdit: () => void
}

function Route({ pickup, dropoff, clamp }: { pickup: string | null; dropoff: string | null; clamp: boolean }) {
  const line = clamp ? 'truncate' : ''
  return (
    <div className="min-w-0 space-y-1 text-base">
      <p className={`flex items-start gap-2 ${line}`}>
        <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-beacon text-xs font-black">A</span>
        <span className={`min-w-0 break-words ${line} ${pickup ? '' : 'text-ink-soft'}`}>{pickup || 'Alındığı yer girilmemiş'}</span>
      </p>
      <p className={`flex items-start gap-2 ${line}`}>
        <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-black text-white">B</span>
        <span className={`min-w-0 break-words ${line} ${dropoff ? '' : 'text-ink-soft'}`}>{dropoff || 'Gidilen yer girilmemiş'}</span>
      </p>
    </div>
  )
}

/** KM: odaktan çıkınca / Enter ile otomatik kaydolur. */
function KmField({ record, onUpdate }: { record: TowRecord; onUpdate: (r: TowRecord) => void }) {
  const fb = useFeedback()
  const [val, setVal] = useState(formatKm(record.km))
  const [focused, setFocused] = useState(false)
  const [state, setState] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [busy, setBusy] = useState(false)
  const locked = record.is_locked
  const canRecalc = !locked && Boolean(record.pickup_location && record.dropoff_location)

  async function recalc() {
    setBusy(true)
    try {
      onUpdate(await api.recalcKm(record.id))
      fb.ok('KM, alış-varış adreslerinden hesaplandı.')
    } catch (e) {
      fb.err(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!focused) setVal(formatKm(record.km))
  }, [record.km, focused])

  async function save() {
    setFocused(false)
    const km = parseKm(val)
    if (km === undefined) {
      fb.err('KM için geçerli bir sayı girin (örn. 14,5).')
      setVal(formatKm(record.km))
      return
    }
    if (km === record.km) return
    setState('saving')
    try {
      onUpdate(await api.patchRecord(record.id, { km }))
      setState('saved')
      window.setTimeout(() => setState('idle'), 1800)
    } catch (e) {
      fb.err(errorMessage(e))
      setVal(formatKm(record.km))
      setState('idle')
    }
  }

  const id = `km-${record.id}`
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <label htmlFor={id} className="text-lg font-black">Yapılan KM</label>
        <span className="text-sm font-bold text-go" aria-live="polite">
          {state === 'saving'
            ? 'Kaydediliyor…'
            : state === 'saved'
              ? 'Kaydedildi'
              : record.km_source === 'auto'
                ? 'Otomatik hesaplandı'
                : ''}
        </span>
      </div>
      <div className="relative">
        <input
          id={id}
          value={val}
          disabled={locked}
          inputMode="decimal"
          placeholder="Kaç km yol yapıldı?"
          onFocus={() => setFocused(true)}
          onChange={(e) => setVal(e.target.value.replace(/[^\d.,]/g, ''))}
          onBlur={() => void save()}
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          className={`min-h-14 w-full rounded-[12px] border-2 bg-white px-3.5 pr-14 text-2xl font-black tabular-nums focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-sign disabled:bg-concrete ${
            record.km === null ? 'border-beacon-deep bg-warn-soft/50' : 'border-ink'
          }`}
        />
        <span className="pointer-events-none absolute inset-y-0 right-4 flex items-center text-base font-bold text-ink-soft">km</span>
      </div>
      {canRecalc && (
        <Button variant="outline" icon="refresh" full loading={busy} onClick={() => void recalc()} className="mt-2">
          {record.km === null ? 'KM’yi adreslerden hesapla' : 'KM’yi yeniden hesapla'}
        </Button>
      )}
    </div>
  )
}

export function RecordCard({ record, expanded, onToggle, onUpdate, onOpenMail, onEdit }: Props) {
  const locked = record.is_locked
  const ring =
    record.status === 'mail_sent' ? 'border-go' : record.status === 'mail_failed' ? 'border-stop' : 'border-ink'

  return (
    <article id={`rec-${record.id}`} className={`min-w-0 max-w-full scroll-mt-20 overflow-hidden rounded-[16px] border-2 bg-surface ${ring}`}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="block w-full p-3.5 text-left active:bg-concrete/60"
      >
        {/* Dar ekranda rozetler alt alta iner (flex-wrap); hiçbiri kart dışına taşmaz */}
        <div className="flex flex-wrap items-start justify-between gap-x-2 gap-y-2">
          <span className="flex min-w-0 max-w-full">
            <PlateBadge plate={record.plate} />
          </span>
          <span className="flex min-w-0 max-w-full">
            <StatusBadge status={record.status} label={record.status_label} />
          </span>
        </div>

        <p className="mt-2.5 flex min-w-0 flex-wrap items-baseline gap-x-2 break-words">
          <span className="text-lg font-black">{record.company_code || 'Şirket kodu yok'}</span>
          {record.company_name && <span className="text-base text-ink-soft">{record.company_name}</span>}
        </p>
        {record.service_number && (
          <p className="mt-1 break-all text-base font-extrabold tabular-nums">
            <span className="font-semibold text-ink-soft">Hizmet No </span>
            {record.service_number}
          </p>
        )}

        <div className="mt-2">
          <Route pickup={record.pickup_location} dropoff={record.dropoff_location} clamp={!expanded} />
        </div>

        <div className="mt-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 text-base font-extrabold">
            <span className={`tabular-nums ${record.km === null ? 'text-beacon-deep' : ''}`}>
              {record.km === null ? 'KM girilmedi' : `${formatKm(record.km)} km`}
              {record.km !== null && record.km_source === 'auto' && (
                <span className="ml-1 text-sm font-semibold text-ink-soft">otomatik</span>
              )}
            </span>
            <span className="flex items-center gap-1" aria-label={`${record.photo_count} / 4 fotoğraf`}>
              {[1, 2, 3, 4].map((i) => (
                <span
                  key={i}
                  className={`size-3.5 rounded-full border-2 border-ink ${i <= record.photo_count ? 'bg-ink' : 'bg-transparent'}`}
                />
              ))}
              <span className="ml-1 tabular-nums">{record.photo_count}/4</span>
            </span>
          </div>
          <Icon name="chevDown" className={`size-6 transition-transform ${expanded ? 'rotate-180' : ''}`} />
        </div>
      </button>

      {expanded && (
        <div className="animate-fade space-y-5 border-t-2 border-ink/15 p-3.5">
          {locked && (
            <p className="flex items-start gap-2 rounded-[12px] bg-go-soft px-3 py-2.5 text-base font-bold text-go">
              <Icon name="lock" className="mt-0.5" />
              <span className="min-w-0 break-words">
                {record.status === 'sending'
                  ? 'Mail gönderiliyor. Bu sırada kayıt değiştirilemez.'
                  : `Mail gönderildi${record.mail_sent_at ? ` (${formatDateTime(record.mail_sent_at)})` : ''}. Kayıt kilitli.`}
              </span>
            </p>
          )}

          {record.status === 'mail_failed' && record.mail_error && (
            <p className="flex items-start gap-2 rounded-[12px] bg-stop-soft px-3 py-2.5 text-base font-bold text-stop">
              <Icon name="alert" className="mt-0.5" />
              <span className="min-w-0 break-words">{record.mail_error}</span>
            </p>
          )}

          {!locked && (
            <Button variant="outline" icon="edit" full onClick={onEdit}>
              Şirket, plaka ve adresleri düzenle
            </Button>
          )}

          <KmField record={record} onUpdate={onUpdate} />
          <PhotoSlots record={record} locked={locked} onChange={onUpdate} />

          {!locked && record.missing.length > 0 && (
            <div className="overflow-hidden rounded-[12px] border-2 border-ink bg-warn-soft">
              <div className="hazard-edge h-2" />
              <div className="px-3 py-2.5">
                <p className="text-base font-black">Mail için eksikler</p>
                <ul className="mt-1 list-disc pl-5 text-base">
                  {record.missing.map((m) => (
                    <li key={m}>{m}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <Button
            variant={record.can_send ? 'primary' : 'outline'}
            size="lg"
            full
            icon={locked ? 'mail' : 'send'}
            onClick={onOpenMail}
          >
            {locked ? 'Gönderilen maili göster' : record.can_send ? 'Önizle ve gönder' : 'Mail önizlemesi'}
          </Button>
        </div>
      )}
    </article>
  )
}
