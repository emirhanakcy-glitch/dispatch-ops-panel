import { useEffect, useId, useState } from 'react'
import { api, errorMessage } from '../lib/api'
import type { Company } from '../lib/types'
import { Button } from './Button'
import { useFeedback } from './Feedback'
import { Sheet } from './Sheet'

interface Props {
  /** null: kapalı, 'new': yeni şirket, Company: düzenleme */
  target: Company | 'new' | null
  onClose: () => void
  onSaved: () => void
}

const INPUT =
  'w-full rounded-[12px] border-2 border-ink bg-white px-3.5 text-lg font-semibold placeholder:font-normal placeholder:text-ink-soft/70 ' +
  'focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-sign'

export function CompanySheet({ target, onClose, onSaved }: Props) {
  const fb = useFeedback()
  const uid = useId()
  const editing = target && target !== 'new' ? target : null
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [active, setActive] = useState(true)
  const [isDefault, setIsDefault] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!target) return
    setCode(editing?.code ?? '')
    setName(editing?.name ?? '')
    setEmail(editing?.email ?? '')
    setActive(editing?.is_active ?? true)
    setIsDefault(editing?.is_default ?? false)
    setError(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target])

  async function save() {
    if (!code.trim()) return setError('Şirket kodu gerekli.')
    setSaving(true)
    setError(null)
    try {
      const body = {
        code: code.trim(), name: name.trim(), email: email.trim(), is_active: active,
        is_default: active && isDefault,
      }
      if (editing) await api.updateCompany(editing.id, body)
      else await api.createCompany(body)
      fb.ok(editing ? 'Şirket güncellendi.' : 'Şirket eklendi.')
      onSaved()
      onClose()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (!editing) return
    const ok = await fb.confirm(
      `${editing.code} silinsin mi?`,
      'Bu şirketin mevcut kayıtları silinmez ama mail adresi olmadığı için gönderilemez.',
      'Şirketi sil',
      true,
    )
    if (!ok) return
    try {
      await api.deleteCompany(editing.id)
      fb.ok('Şirket silindi.')
      onSaved()
      onClose()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <Sheet
      open={target !== null}
      onClose={onClose}
      title={editing ? `${editing.code} düzenle` : 'Sigorta şirketi ekle'}
      footer={
        <Button variant="primary" size="lg" full icon="check" loading={saving} onClick={() => void save()}>
          Kaydet
        </Button>
      }
    >
      <div className="flex flex-col gap-5 pt-1">
        <div>
          <label htmlFor={`${uid}-code`} className="mb-1.5 block text-base font-extrabold">Şirket kodu</label>
          <input
            id={`${uid}-code`}
            className={`${INPUT} min-h-14 uppercase`}
            value={code}
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            placeholder="Örn. INSA1"
            onChange={(e) => setCode(e.target.value.toUpperCase())}
          />
          <p className="mt-1.5 text-sm text-ink-soft">SMS'teki şirket koduyla aynı yazılmalı.</p>
        </div>
        <div>
          <label htmlFor={`${uid}-name`} className="mb-1.5 block text-base font-extrabold">Şirket adı</label>
          <input
            id={`${uid}-name`}
            className={`${INPUT} min-h-14`}
            value={name}
            placeholder="Örn. Insurer A"
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor={`${uid}-mail`} className="mb-1.5 block text-base font-extrabold">Hasar mail adresi</label>
          <textarea
            id={`${uid}-mail`}
            rows={2}
            className={`${INPUT} resize-none py-3`}
            value={email}
            inputMode="email"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            placeholder="claims@insurer.example"
            onChange={(e) => setEmail(e.target.value)}
          />
          <p className="mt-1.5 text-sm text-ink-soft">Birden fazla adres için virgülle ayırın.</p>
        </div>

        <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3 rounded-[12px] border-2 border-ink bg-surface px-3.5">
          <span>
            <span className="block text-base font-extrabold">Aktif</span>
            <span className="block text-sm text-ink-soft">Pasif şirkete mail gönderilmez.</span>
          </span>
          <input
            type="checkbox"
            checked={active}
            onChange={(e) => {
              setActive(e.target.checked)
              if (!e.target.checked) setIsDefault(false)
            }}
            className="size-7 accent-ink"
          />
        </label>

        <label
          className={`flex min-h-14 items-center justify-between gap-3 rounded-[12px] border-2 border-ink bg-surface px-3.5 ${
            active ? 'cursor-pointer' : 'opacity-50'
          }`}
        >
          <span>
            <span className="block text-base font-extrabold">Varsayılan şirket</span>
            <span className="block text-sm text-ink-soft">
              SMS'te şirket kodu yoksa yeni kayda otomatik yazılır. Aynı anda yalnızca bir şirket olabilir.
            </span>
          </span>
          <input
            type="checkbox"
            checked={isDefault}
            disabled={!active}
            onChange={(e) => setIsDefault(e.target.checked)}
            className="size-7 shrink-0 accent-ink"
          />
        </label>

        {error && (
          <p role="alert" className="rounded-[12px] bg-stop px-3.5 py-3 text-base font-bold text-white">
            {error}
          </p>
        )}

        {editing && (
          <Button variant="outline" icon="trash" full onClick={() => void remove()} className="text-stop">
            Şirketi sil
          </Button>
        )}
      </div>
    </Sheet>
  )
}
