import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, errorMessage, photoSrc } from '../lib/api'
import { formatBytes, formatDateTime } from '../lib/format'
import type { MailPreview, TowRecord } from '../lib/types'
import { Button } from './Button'
import { useFeedback } from './Feedback'
import { Icon, Spinner } from './Icon'
import { PlateBadge } from './PlateBadge'
import { Sheet } from './Sheet'
import { StatusBadge } from './StatusBadge'

interface Props {
  record: TowRecord | null
  open: boolean
  onClose: () => void
  onUpdate: (rec: TowRecord) => void
  onEdit: (rec: TowRecord) => void
  onGoSettings: () => void
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-line px-3.5 py-3 last:border-b-0">
      <p className="text-sm font-bold text-ink-soft">{label}</p>
      <div className="mt-0.5 text-base font-semibold">{children}</div>
    </div>
  )
}

/** Ekran 3: gönderilecek mailin tam önizlemesi + eksik uyarıları + "Onayla ve Gönder". */
export function MailSheet({ record, open, onClose, onUpdate, onEdit, onGoSettings }: Props) {
  const fb = useFeedback()
  const [preview, setPreview] = useState<MailPreview | null>(null)
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [sendError, setSendError] = useState<string | null>(null)
  const [excelError, setExcelError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const sendingRef = useRef(false) // çift dokunmaya karşı senkron koruma (state asenkron güncellenir)

  const recId = record?.id
  // Önizleme; kayıt içeriği (durum, KM, fotoğraf, şirket) değişince yenilenir
  const stamp = record
    ? `${record.status}|${record.km}|${record.photo_count}|${record.company_code}|${record.plate}|${record.photos.map((p) => p.size_bytes).join(',')}`
    : ''

  const loadPreview = useCallback(async () => {
    if (recId === undefined) return
    setLoading(true)
    setLoadError(null)
    try {
      setPreview(await api.mailPreview(recId))
    } catch (e) {
      setLoadError(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }, [recId])

  useEffect(() => {
    if (open) void loadPreview()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, stamp, loadPreview])

  useEffect(() => {
    if (!open) {
      setSendError(null)
      setExcelError(null)
    }
  }, [open])

  // Gönderim sürüyorsa (başka cihaz / webhook) durumu izle
  useEffect(() => {
    if (!open || record?.status !== 'sending' || recId === undefined) return
    const id = window.setInterval(() => {
      api.getRecord(recId).then(onUpdate).catch(() => undefined)
    }, 3000)
    return () => window.clearInterval(id)
  }, [open, record?.status, recId, onUpdate])

  async function send() {
    if (!record || sendingRef.current) return
    sendingRef.current = true
    setSending(true)
    setSendError(null)
    setExcelError(null)
    try {
      const res = await api.send(record.id)
      onUpdate(res.record)
      setExcelError(res.excel_error)
      if (res.excel_synced) fb.ok('Mail gönderildi, Excel güncellendi.')
      else fb.err('Mail gönderildi ama Excel güncellenemedi.')
    } catch (e) {
      setSendError(errorMessage(e))
      if (e instanceof ApiError) {
        const rec = (e.detail as { record?: TowRecord } | undefined)?.record
        if (e.code === 'mail_failed' && rec) onUpdate(rec)
        else if (e.code === 'locked') api.getRecord(record.id).then(onUpdate).catch(() => undefined)
        else if (e.code === 'not_ready') void loadPreview()
      }
    } finally {
      sendingRef.current = false
      setSending(false)
    }
  }

  async function retryExcel() {
    if (!record) return
    try {
      const res = await api.syncExcel(record.id)
      onUpdate(res.record)
      setExcelError(res.excel_error)
      if (res.excel_synced) fb.ok('Excel güncellendi.')
      else fb.err(res.message)
    } catch (e) {
      fb.err(errorMessage(e))
    }
  }

  if (!record) return null
  const sent = record.status === 'mail_sent'
  const inFlight = record.status === 'sending'
  const failed = record.status === 'mail_failed'
  const missing = preview?.missing ?? record.missing
  const needsMailAddress = missing.some((m) => m.includes('mail adresi'))
  const needsPhotos = missing.some((m) => m.includes('fotoğraf'))
  const needsFields = missing.some((m) => m.includes('plaka') || m.includes('Plaka') || m.includes('Şirket kodu') || m.includes('KM'))
  const totalBytes = preview?.attachments.reduce((n, a) => n + a.size_bytes, 0) ?? 0
  const photoByPos = new Map(record.photos.map((p) => [p.position, p]))

  const footer = sent ? (
    <div className="flex min-h-14 items-center justify-center gap-2 rounded-[14px] border-2 border-go bg-go-soft text-lg font-black text-go">
      <Icon name="lock" /> Mail gönderildi, kayıt kilitli
    </div>
  ) : (
    <Button
      variant="go"
      size="lg"
      full
      icon="send"
      loading={sending || inFlight}
      disabled={!record.can_send || loading}
      onClick={() => void send()}
    >
      {sending || inFlight ? 'Gönderiliyor…' : failed ? 'Tekrar gönder' : 'Onayla ve gönder'}
    </Button>
  )

  return (
    <Sheet
      open={open}
      onClose={onClose}
      tall
      footer={footer}
      title={
        <span className="flex items-center gap-3">
          <span>Mail önizleme</span>
        </span>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="flex min-w-0 max-w-full">
            <PlateBadge plate={record.plate} />
          </span>
          <span className="flex min-w-0 max-w-full">
            <StatusBadge status={record.status} label={record.status_label} />
          </span>
        </div>

        {sent && (
          <div className="rounded-[14px] border-2 border-go bg-go-soft px-3.5 py-3 text-go">
            <p className="flex items-center gap-2 text-lg font-black">
              <Icon name="lock" /> İkinci mail gönderilemez
            </p>
            <p className="mt-1 text-base font-semibold">
              {record.mail_sent_at ? `${formatDateTime(record.mail_sent_at)} tarihinde ` : ''}
              <span className="break-all">{record.mail_to ?? 'sigorta adresine'}</span> gönderildi.
            </p>
            <p className="mt-1 text-base font-semibold">
              Excel: {record.excel_synced ? 'güncellendi' : 'henüz güncellenmedi'}
            </p>
            {!record.excel_synced && (
              <Button variant="outline" size="md" icon="refresh" className="mt-2" onClick={() => void retryExcel()}>
                Excel'i tekrar dene
              </Button>
            )}
          </div>
        )}

        {excelError && !sent && (
          <p className="rounded-[12px] bg-warn-soft px-3 py-2.5 text-base font-bold">{excelError}</p>
        )}

        {inFlight && !sending && (
          <p className="flex items-center gap-2 rounded-[12px] bg-sign px-3.5 py-3 text-base font-bold text-white">
            <Spinner /> Gönderim sürüyor. Bu ekran sonucu kendisi gösterecek.
          </p>
        )}

        {failed && (
          <div className="rounded-[14px] border-2 border-stop bg-stop-soft px-3.5 py-3 text-stop">
            <p className="flex items-center gap-2 text-lg font-black">
              <Icon name="alert" /> Mail gönderilemedi
            </p>
            <p className="mt-1 break-words text-base font-semibold">{record.mail_error ?? 'Bilinmeyen hata.'}</p>
            <p className="mt-1 text-base font-semibold text-ink">Sorunu giderip tekrar gönderebilirsiniz.</p>
          </div>
        )}

        {sendError && !failed && (
          <div role="alert" className="flex items-start gap-2 rounded-[12px] bg-stop px-3.5 py-3 text-base font-bold text-white">
            <Icon name="alert" className="mt-0.5" />
            <span>{sendError}</span>
          </div>
        )}

        {/* Eksik gereksinimler */}
        {!sent && !loading && missing.length > 0 && (
          <div className="overflow-hidden rounded-[14px] border-2 border-ink bg-warn-soft">
            <div className="hazard-edge h-2.5" />
            <div className="px-3.5 py-3">
              <p className="text-lg font-black">Şunlar eksik, mail henüz gönderilemez</p>
              <ul className="mt-1.5 list-disc pl-5 text-base font-semibold">
                {missing.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap gap-2">
                {needsFields && (
                  <Button variant="outline" icon="edit" onClick={() => { onClose(); window.setTimeout(() => onEdit(record), 60) }}>
                    Kaydı düzenle
                  </Button>
                )}
                {needsMailAddress && (
                  <Button variant="outline" icon="building" onClick={() => { onClose(); window.setTimeout(onGoSettings, 60) }}>
                    Şirket ayarları
                  </Button>
                )}
                {needsPhotos && (
                  <Button variant="outline" icon="image" onClick={onClose}>
                    Fotoğraf ekle
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}

        {!sent && !loading && !loadError && missing.length === 0 && (
          <p className="flex items-center gap-2 rounded-[12px] border-2 border-go bg-go-soft px-3.5 py-3 text-lg font-black text-go">
            <Icon name="check" /> Gönderime hazır
          </p>
        )}

        {/* Mail içeriği */}
        {loading && !preview && (
          <p className="flex items-center gap-2 py-6 text-base font-bold text-ink-soft">
            <Spinner /> Önizleme yükleniyor…
          </p>
        )}
        {loadError && (
          <div className="rounded-[12px] bg-stop-soft px-3.5 py-3 text-base font-bold text-stop">
            {loadError}
            <Button variant="outline" size="md" icon="refresh" className="mt-2 block" onClick={() => void loadPreview()}>
              Tekrar dene
            </Button>
          </div>
        )}

        {preview && (
          <div className="overflow-hidden rounded-[14px] border-2 border-ink bg-white">
            <Row label="Kime">
              {preview.to.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {preview.to.map((a) => (
                    <span key={a} className="rounded-full bg-concrete px-2.5 py-0.5 text-base">{a}</span>
                  ))}
                </div>
              ) : (
                <span className="font-bold text-stop">Mail adresi tanımlı değil</span>
              )}
            </Row>
            <Row label="Konu">{preview.subject ?? <span className="text-ink-soft">Plaka ve şirket kodu girilince oluşur</span>}</Row>
            <Row label="Mesaj">
              {preview.body ? (
                <pre className="whitespace-pre-wrap font-sans text-base font-medium leading-snug">{preview.body}</pre>
              ) : (
                <span className="text-ink-soft">Plaka ve şirket kodu girilince oluşur</span>
              )}
            </Row>
            <Row label={`Ekler (${preview.attachments.length} fotoğraf${totalBytes ? `, ${formatBytes(totalBytes)}` : ''})`}>
              {preview.attachments.length === 0 ? (
                <span className="text-ink-soft">Henüz fotoğraf yüklenmedi</span>
              ) : (
                <ul className="grid grid-cols-2 gap-2.5">
                  {preview.attachments.map((a, i) => {
                    const photo = photoByPos.get(i + 1) ?? record.photos[i]
                    return (
                      <li key={a.filename} className="overflow-hidden rounded-[10px] border-2 border-ink">
                        {photo && <img src={photoSrc(photo)} alt={a.filename} className="aspect-[4/3] w-full object-cover" loading="lazy" />}
                        <p className="truncate px-2 py-1 text-sm font-bold">{a.filename}</p>
                        <p className="px-2 pb-1.5 text-sm text-ink-soft">{formatBytes(a.size_bytes)}</p>
                      </li>
                    )
                  })}
                </ul>
              )}
            </Row>
          </div>
        )}

        <p className="flex items-start gap-2 text-base text-ink-soft">
          <Icon name="info" className="mt-0.5" />
          <span>
            Mailde Excel eki yok; yalnızca plaka, şirket kodu ve fotoğraflar gider. Gönderince aynı anda master
            Excel'e yeni satır eklenir (tarih, şirket kodu, plaka, alış, varış, KM, mail durumu).
          </span>
        </p>
      </div>
    </Sheet>
  )
}
