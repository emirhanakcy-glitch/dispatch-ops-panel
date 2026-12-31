import { useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../lib/api'
import { formatKm, formatPlate } from '../lib/format'
import type { Company, TowRecord } from '../lib/types'
import { Button } from './Button'
import { useFeedback } from './Feedback'
import { RecordFields, toPayload, type FormValues } from './RecordFields'
import { Sheet } from './Sheet'

interface Props {
  record: TowRecord | null
  open: boolean
  companies: Company[]
  /** Ayarlardaki varsayılan şirket kodu: kayıtta şirket yoksa öneri olarak doldurulur */
  defaultCompanyCode: string
  onClose: () => void
  onSaved: (rec: TowRecord) => void
  onDeleted: (id: number) => void
  onGoSettings: () => void
}

function fromRecord(r: TowRecord, defaultCode: string): FormValues {
  return {
    company_code: r.company_code ?? defaultCode,
    service_number: r.service_number ?? '',
    plate: r.plate ? formatPlate(r.plate) : '',
    pickup_location: r.pickup_location ?? '',
    dropoff_location: r.dropoff_location ?? '',
    km: formatKm(r.km),
    km_auto: r.km_source === 'auto',
  }
}

export function EditRecordSheet({
  record, open, companies, defaultCompanyCode, onClose, onSaved, onDeleted, onGoSettings,
}: Props) {
  const fb = useFeedback()
  const [form, setForm] = useState<FormValues | null>(null)
  const [saving, setSaving] = useState(false)
  const [kmBusy, setKmBusy] = useState(false)
  const formRef = useRef<FormValues | null>(null)
  formRef.current = form
  const kmSeq = useRef(0)

  useEffect(() => {
    if (open && record) setForm(fromRecord(record, defaultCompanyCode))
    // yalnızca sheet açılırken / farklı kayda geçilirken başlat
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, record?.id])

  if (!record || !form) return null

  async function estimateKm(force: boolean) {
    const f = formRef.current
    if (!f || !f.pickup_location.trim() || !f.dropoff_location.trim()) return
    if (!force && f.km.trim() !== '' && !f.km_auto) return // elle girilen KM'ye dokunma
    const mine = ++kmSeq.current
    setKmBusy(true)
    try {
      const r = await api.routeKm(f.pickup_location, f.dropoff_location)
      if (mine !== kmSeq.current) return
      if (r.km !== null) {
        setForm((cur) => (cur && (force || cur.km.trim() === '' || cur.km_auto) ? { ...cur, km: formatKm(r.km), km_auto: true } : cur))
      } else if (force) {
        fb.info(r.message ?? 'KM hesaplanamadı. Elle girebilirsiniz.')
      }
    } catch (e) {
      if (force) fb.err(errorMessage(e))
    } finally {
      if (mine === kmSeq.current) setKmBusy(false)
    }
  }

  async function save() {
    if (!form || !record) return
    const { payload, kmInvalid } = toPayload(form)
    if (!payload.plate) return fb.err('Araç plakası boş bırakılamaz.')
    if (kmInvalid) return fb.err('KM için geçerli bir sayı girin (örn. 14,5).')
    if (payload.km === record.km) {
      // KM değişmediyse gönderme: aksi halde otomatik KM yanlışlıkla "elle girildi" olarak işaretlenir
      delete payload.km
      delete payload.km_auto
    }
    setSaving(true)
    try {
      onSaved(await api.patchRecord(record.id, payload))
      fb.ok('Kayıt güncellendi.')
      onClose()
    } catch (e) {
      fb.err(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (!record) return
    const ok = await fb.confirm(
      'Kayıt silinsin mi?',
      'Kayıt ve yüklenen fotoğrafları kalıcı olarak silinir.',
      'Kaydı sil',
      true,
    )
    if (!ok) return
    try {
      await api.deleteRecord(record.id)
      onDeleted(record.id)
      fb.ok('Kayıt silindi.')
      onClose()
    } catch (e) {
      fb.err(errorMessage(e))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Kaydı düzenle"
      footer={
        <Button variant="primary" size="lg" full icon="check" loading={saving} onClick={() => void save()}>
          Kaydet
        </Button>
      }
    >
      <div className="flex flex-col gap-6 pt-1">
        <RecordFields
          value={form}
          onChange={setForm}
          companies={companies}
          onGoSettings={() => { onClose(); window.setTimeout(onGoSettings, 60) }}
          onAddressBlur={() => void estimateKm(false)}
          onRecalcKm={() => void estimateKm(true)}
          kmBusy={kmBusy}
        />
        <Button variant="outline" icon="trash" full onClick={() => void remove()} className="text-stop">
          Kaydı sil
        </Button>
      </div>
    </Sheet>
  )
}
