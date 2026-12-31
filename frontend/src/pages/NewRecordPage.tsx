import { useEffect, useRef, useState } from 'react'
import { Button } from '../components/Button'
import { useFeedback } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { RecordFields, emptyForm, toPayload, type FormValues } from '../components/RecordFields'
import { api, ApiError, errorMessage } from '../lib/api'
import { formatKm } from '../lib/format'
import type { Company, ParsedSms, TowRecord } from '../lib/types'

interface Props {
  companies: Company[]
  /** Ayarlardaki varsayılan şirketin kodu ('' = yok) */
  defaultCompanyCode: string
  onCreated: (rec: TowRecord) => void
  onOpenExisting: (id: number) => void
  onGoSettings: () => void
}

/** Tek satırlık durum şeridi metinleri: kısa tutulur, dar ekranda taşmaz (CSS'te de truncate var). */
const STRIP_TEXT: Record<ParsedSms['method'], string> = {
  ai: 'SMS okundu (yapay zekâ)',
  'ai+fallback': 'SMS okundu (yapay zekâ + kurallar)',
  fallback: 'SMS okundu (kural tabanlı)',
  none: 'SMS’ten bilgi çıkmadı, elle doldurun',
}

export function stripText(method: ParsedSms['method'], emptyCount: number): string {
  const base = STRIP_TEXT[method]
  return method !== 'none' && emptyCount > 0 ? `${base}, ${emptyCount} alan boş` : base
}

/** Ekran 1: SMS'i yapıştır, alanlar (hizmet no, adresler, KM dahil) dolsun, düzelt, kaydı oluştur. */
export function NewRecordPage({ companies, defaultCompanyCode, onCreated, onOpenExisting, onGoSettings }: Props) {
  const fb = useFeedback()
  const smsRef = useRef<HTMLTextAreaElement>(null)
  const [sms, setSms] = useState('')
  const [form, setForm] = useState<FormValues>(emptyForm)
  const [parsed, setParsed] = useState<ParsedSms | null>(null)
  const [parsing, setParsing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [kmBusy, setKmBusy] = useState(false)

  const formRef = useRef(form)
  formRef.current = form
  const companyTouched = useRef(false) // kullanıcı şirketi kendisi değiştirdiyse varsayılanı geri yazma
  const kmSeq = useRef(0)

  // Varsayılan şirket: kullanıcıyı her kayıtta kod girmeye zorlamaz, istenirse değiştirilebilir
  useEffect(() => {
    if (defaultCompanyCode && !companyTouched.current && form.company_code === '') {
      setForm((f) => ({ ...f, company_code: defaultCompanyCode }))
    }
  }, [defaultCompanyCode, form.company_code])

  function onFormChange(v: FormValues) {
    if (v.company_code !== formRef.current.company_code) companyTouched.current = true
    setForm(v)
  }

  /** Alış-varış arası sürüş mesafesi. Elle yazılmış KM'ye (force olmadıkça) dokunmaz; hata verirse sessizce boş bırakır. */
  async function estimateKm(pickup: string, dropoff: string, force = false) {
    if (!pickup.trim() || !dropoff.trim()) return
    const cur = formRef.current
    if (!force && cur.km.trim() !== '' && !cur.km_auto) return
    const mine = ++kmSeq.current
    setKmBusy(true)
    try {
      const r = await api.routeKm(pickup, dropoff)
      if (mine !== kmSeq.current) return
      if (r.km !== null) {
        setForm((f) => (force || f.km.trim() === '' || f.km_auto ? { ...f, km: formatKm(r.km), km_auto: true } : f))
      } else {
        setForm((f) => (f.km_auto ? { ...f, km: '', km_auto: false } : f)) // eski otomatik KM artık geçersiz
        if (force) fb.info(r.message ?? 'KM hesaplanamadı. Elle girebilirsiniz.')
      }
    } catch (e) {
      if (force) fb.err(errorMessage(e))
    } finally {
      if (mine === kmSeq.current) setKmBusy(false)
    }
  }

  async function parse(text: string) {
    if (!text.trim()) return
    setParsing(true)
    try {
      const p = await api.parseSms(text)
      setParsed(p)
      const cur = formRef.current
      const pickup = p.pickup_location ?? cur.pickup_location
      const dropoff = p.dropoff_location ?? cur.dropoff_location
      setForm((prev) => ({
        ...prev,
        company_code: p.company_code ?? prev.company_code,
        service_number: p.service_number ?? prev.service_number,
        plate: p.plate ?? prev.plate,
        pickup_location: p.pickup_location ?? prev.pickup_location,
        dropoff_location: p.dropoff_location ?? prev.dropoff_location,
      }))
      void estimateKm(pickup, dropoff)
    } catch (e) {
      fb.err(errorMessage(e))
    } finally {
      setParsing(false)
    }
  }

  async function pasteFromClipboard() {
    try {
      const text = await navigator.clipboard.readText()
      if (!text.trim()) return fb.info('Panoda metin yok. Önce SMS’i kopyalayın.')
      setSms(text)
      await parse(text)
    } catch {
      fb.info('Panoya erişilemedi. Kutuya uzun basıp “Yapıştır”ı seçin.')
      smsRef.current?.focus()
    }
  }

  function reset() {
    kmSeq.current++
    companyTouched.current = false
    setKmBusy(false)
    setSms('')
    setForm(emptyForm)
    setParsed(null)
  }

  async function create(force = false): Promise<void> {
    const { payload, kmInvalid } = toPayload(form)
    if (!payload.plate) return fb.err('Araç plakası gerekli.')
    if (kmInvalid) return fb.err('KM için geçerli bir sayı girin (örn. 14,5).')
    payload.raw_sms = sms.trim() || null
    setSaving(true)
    try {
      const rec = await api.createRecord(payload, force)
      fb.ok('Kayıt oluşturuldu. Şimdi fotoğrafları ekleyin.')
      reset()
      onCreated(rec)
    } catch (e) {
      if (e instanceof ApiError && e.code === 'duplicate') {
        const existingId = (e.detail as { record_id?: number } | undefined)?.record_id
        const choice = await fb.ask({
          title: 'Bu iş bugün zaten kayıtlı',
          message: e.message,
          actions: [
            { key: 'open', label: 'Mevcut kaydı aç', variant: 'primary' },
            { key: 'force', label: 'Yine de yeni kayıt aç', variant: 'outline' },
            { key: 'cancel', label: 'Vazgeç', variant: 'ghost' },
          ],
        })
        if (choice === 'open' && existingId) onOpenExisting(existingId)
        else if (choice === 'force') await create(true)
      } else {
        fb.err(errorMessage(e))
      }
    } finally {
      setSaving(false)
    }
  }

  // Doldurulan alanın "SMS'te bulunamadı" uyarısı kaybolsun
  const notFound = (parsed?.missing_fields ?? []).filter((k) => {
    const v = (form as unknown as Record<string, unknown>)[k]
    return typeof v === 'string' ? v.trim() === '' : true
  })

  return (
    <div className="flex flex-col gap-6">
      <section>
        <label htmlFor="sms-text" className="mb-1.5 block text-lg font-black">
          Sigortadan gelen SMS
        </label>
        <textarea
          id="sms-text"
          ref={smsRef}
          rows={5}
          value={sms}
          placeholder="SMS metnini buraya yapıştırın"
          onChange={(e) => setSms(e.target.value)}
          onPaste={() => window.setTimeout(() => void parse(smsRef.current?.value ?? ''), 0)}
          className="w-full resize-none rounded-[14px] border-2 border-ink bg-white p-3.5 text-lg leading-snug placeholder:text-ink-soft/70 focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-sign"
        />
        <div className="mt-3 grid grid-cols-2 gap-3">
          <Button variant="outline" size="lg" icon="clipboard" onClick={() => void pasteFromClipboard()} disabled={parsing}>
            Panodan yapıştır
          </Button>
          <Button variant="primary" size="lg" icon="sparkle" loading={parsing} disabled={!sms.trim()} onClick={() => void parse(sms)}>
            Ayrıştır
          </Button>
        </div>

        {parsed && (
          <p
            role="status"
            data-testid="sms-strip"
            title={parsed.ai_error ? 'Yapay zekâ şu an kullanılamadı; kurallar kullanıldı.' : undefined}
            className={`mt-2.5 flex min-w-0 max-w-full items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-semibold ${
              parsed.method === 'none' ? 'bg-warn-soft text-ink' : 'bg-surface text-ink-soft'
            }`}
          >
            <Icon name={parsed.method === 'none' ? 'alert' : 'check'} className="size-4" />
            <span className="min-w-0 flex-1 truncate">{stripText(parsed.method, notFound.length)}</span>
          </p>
        )}
      </section>

      <section className="rounded-[18px] border-2 border-ink bg-surface p-4">
        <h2 className="mb-4 text-xl font-black">Kayıt bilgileri</h2>
        <RecordFields
          value={form}
          onChange={onFormChange}
          companies={companies}
          notFound={notFound}
          onGoSettings={onGoSettings}
          onAddressBlur={() => void estimateKm(formRef.current.pickup_location, formRef.current.dropoff_location)}
          onRecalcKm={() => void estimateKm(form.pickup_location, form.dropoff_location, true)}
          kmBusy={kmBusy}
        />
        <p className="mt-4 text-sm text-ink-soft">
          KM boşsa alış-varış adreslerinden otomatik hesaplanır; hesaplanamazsa elle girebilirsiniz.
        </p>
      </section>

      <div className="flex flex-col gap-3">
        <Button variant="primary" size="lg" full icon="check" loading={saving} disabled={!form.plate.trim()} onClick={() => void create()}>
          Kaydı oluştur
        </Button>
        {(sms || form.plate || form.service_number || form.pickup_location || form.dropoff_location || form.km) && (
          <Button variant="ghost" onClick={reset}>
            Formu temizle
          </Button>
        )}
      </div>
    </div>
  )
}
