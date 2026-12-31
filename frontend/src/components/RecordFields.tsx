import { useId, type ReactNode } from 'react'
import { foldUpper, formatPlate, parseKm } from '../lib/format'
import type { Company, RecordInput } from '../lib/types'
import { Button } from './Button'
import { Icon } from './Icon'
import { PlateBadge } from './PlateBadge'

export interface FormValues {
  company_code: string
  service_number: string
  plate: string
  pickup_location: string
  dropoff_location: string
  km: string
  /** KM adreslerden otomatik hesaplandıysa true; kullanıcı yazınca false olur */
  km_auto: boolean
}

export const emptyForm: FormValues = {
  company_code: '', service_number: '', plate: '', pickup_location: '', dropoff_location: '', km: '', km_auto: false,
}

/** Form -> API gövdesi. KM geçersizse kmInvalid=true döner. */
export function toPayload(v: FormValues): { payload: RecordInput; kmInvalid: boolean } {
  const km = parseKm(v.km)
  return {
    kmInvalid: km === undefined,
    payload: {
      company_code: v.company_code.trim() || null,
      service_number: v.service_number.trim() || null,
      plate: v.plate.trim() ? formatPlate(v.plate) : null,
      pickup_location: v.pickup_location.trim() || null,
      dropoff_location: v.dropoff_location.trim() || null,
      km: km === undefined ? null : km,
      km_auto: typeof km === 'number' && v.km_auto,
    },
  }
}

const INPUT =
  'w-full rounded-[12px] border-2 bg-white px-3.5 text-lg font-semibold text-ink placeholder:font-normal ' +
  'placeholder:text-ink-soft/70 focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-sign disabled:bg-concrete'

function inputClass(missing: boolean): string {
  return `${INPUT} ${missing ? 'border-beacon-deep bg-warn-soft/50' : 'border-ink'}`
}

function Field({
  label, missing, hint, htmlFor, children,
}: { label: string; missing?: boolean; hint?: ReactNode; htmlFor: string; children: ReactNode }) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between gap-2">
        <label htmlFor={htmlFor} className="text-base font-extrabold">
          {label}
        </label>
        {missing && <span className="text-sm font-bold text-beacon-deep">SMS'te bulunamadı, elle girin</span>}
      </div>
      {children}
      {hint && <div className="mt-1.5 text-sm text-ink-soft">{hint}</div>}
    </div>
  )
}

interface Props {
  value: FormValues
  onChange: (v: FormValues) => void
  companies: Company[]
  /** SMS ayrıştırmada bulunamayan alanlar (backend anahtarlarıyla) */
  notFound?: string[]
  disabled?: boolean
  onGoSettings?: () => void
  /** Adres alanlarından çıkılınca (KM'yi otomatik hesaplatmak için) */
  onAddressBlur?: () => void
  /** "KM'yi adreslerden hesapla" düğmesi */
  onRecalcKm?: () => void
  kmBusy?: boolean
}

export function RecordFields({
  value, onChange, companies, notFound = [], disabled, onGoSettings, onAddressBlur, onRecalcKm, kmBusy = false,
}: Props) {
  const uid = useId()
  const set = <K extends keyof FormValues>(k: K, v: FormValues[K]) => onChange({ ...value, [k]: v })
  const active = companies.filter((c) => c.is_active)
  const code = value.company_code.trim().toUpperCase()
  const unknown = code !== '' && !active.some((c) => c.code === code)
  const nf = (k: string) => notFound.includes(k)
  const kmInvalid = parseKm(value.km) === undefined
  const hasAddresses = value.pickup_location.trim() !== '' && value.dropoff_location.trim() !== ''

  return (
    <div className="flex flex-col gap-5">
      {/* Şirket */}
      <Field
        label="Şirket kodu"
        htmlFor={`${uid}-company`}
        missing={nf('company_code')}
        hint={
          unknown ? (
            <span className="flex flex-wrap items-center gap-x-2 font-bold text-beacon-deep">
              <Icon name="alert" className="size-4" />
              “{code}” Ayarlar'da tanımlı değil, mail gitmez.
              {onGoSettings && (
                <button type="button" onClick={onGoSettings} className="underline underline-offset-2">
                  Şirket ekle
                </button>
              )}
            </span>
          ) : null
        }
      >
        {active.length > 0 && (
          <div className="-mx-4 mb-2 flex gap-2 overflow-x-auto px-4 pb-1">
            {active.map((c) => {
              const on = c.code === code
              return (
                <button
                  key={c.id}
                  type="button"
                  disabled={disabled}
                  aria-pressed={on}
                  aria-label={c.is_default ? `${c.code} (varsayılan)` : c.code}
                  onClick={() => set('company_code', on ? '' : c.code)}
                  className={`flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border-2 border-ink px-4 text-base font-extrabold active:translate-y-[2px] ${
                    on ? 'bg-ink text-white' : 'bg-surface text-ink'
                  }`}
                >
                  {c.is_default && <span aria-hidden="true" className={on ? 'text-beacon' : 'text-beacon-deep'}>★</span>}
                  {c.code}
                </button>
              )
            })}
          </div>
        )}
        <input
          id={`${uid}-company`}
          className={`${inputClass(nf('company_code'))} min-h-14 uppercase`}
          value={value.company_code}
          disabled={disabled}
          autoCapitalize="characters"
          autoCorrect="off"
          spellCheck={false}
          placeholder="Örn. INSA1"
          onChange={(e) => set('company_code', e.target.value.toUpperCase())}
        />
      </Field>

      {/* Hizmet numarası */}
      <Field label="Hizmet numarası" htmlFor={`${uid}-service`} missing={nf('service_number')}>
        <input
          id={`${uid}-service`}
          className={`${inputClass(nf('service_number'))} min-h-14 uppercase tabular-nums`}
          value={value.service_number}
          disabled={disabled}
          autoCapitalize="characters"
          autoCorrect="off"
          spellCheck={false}
          placeholder="SMS'teki hizmet / dosya numarası"
          onChange={(e) => set('service_number', e.target.value.toUpperCase())}
        />
      </Field>

      {/* Plaka */}
      <Field label="Araç plakası" htmlFor={`${uid}-plate`} missing={nf('plate')}>
        <input
          id={`${uid}-plate`}
          className={`${inputClass(nf('plate'))} min-h-14 uppercase tracking-wider`}
          value={value.plate}
          disabled={disabled}
          autoCapitalize="characters"
          autoCorrect="off"
          spellCheck={false}
          placeholder="34 ABC 123"
          onChange={(e) => set('plate', foldUpper(e.target.value))}
          onBlur={() => value.plate.trim() && set('plate', formatPlate(value.plate))}
        />
        {value.plate.trim() !== '' && (
          <div className="mt-2.5">
            <PlateBadge plate={value.plate} size="lg" />
          </div>
        )}
      </Field>

      {/* Yerler */}
      <Field label="Alındığı yer" htmlFor={`${uid}-pickup`} missing={nf('pickup_location')}>
        <textarea
          id={`${uid}-pickup`}
          rows={2}
          className={`${inputClass(nf('pickup_location'))} resize-none py-3 leading-snug`}
          value={value.pickup_location}
          disabled={disabled}
          placeholder="Aracın alındığı adres"
          onChange={(e) => set('pickup_location', e.target.value)}
          onBlur={onAddressBlur}
        />
      </Field>
      <Field label="Gidilen yer" htmlFor={`${uid}-dropoff`} missing={nf('dropoff_location')}>
        <textarea
          id={`${uid}-dropoff`}
          rows={2}
          className={`${inputClass(nf('dropoff_location'))} resize-none py-3 leading-snug`}
          value={value.dropoff_location}
          disabled={disabled}
          placeholder="Aracın götürüldüğü adres"
          onChange={(e) => set('dropoff_location', e.target.value)}
          onBlur={onAddressBlur}
        />
      </Field>

      {/* KM */}
      <Field
        label="Yapılan KM"
        htmlFor={`${uid}-km`}
        hint={
          kmInvalid ? (
            <span className="font-bold text-stop">Geçerli bir sayı girin (örn. 14,5)</span>
          ) : kmBusy ? (
            <span className="font-bold text-sign">Adresler arası mesafe hesaplanıyor…</span>
          ) : value.km_auto ? (
            <span className="font-bold text-go">
              Alış-varış arası sürüş mesafesinden otomatik hesaplandı. Gerçek km farklıysa değiştirin.
            </span>
          ) : null
        }
      >
        <div className="relative">
          <input
            id={`${uid}-km`}
            className={`${inputClass(false)} min-h-14 pr-14 tabular-nums`}
            value={value.km}
            disabled={disabled}
            inputMode="decimal"
            placeholder="0"
            onChange={(e) => onChange({ ...value, km: e.target.value.replace(/[^\d.,]/g, ''), km_auto: false })}
          />
          <span className="pointer-events-none absolute inset-y-0 right-4 flex items-center text-base font-bold text-ink-soft">
            km
          </span>
        </div>
        {onRecalcKm && hasAddresses && !disabled && (
          <Button variant="outline" icon="refresh" full loading={kmBusy} onClick={onRecalcKm} className="mt-2">
            {value.km.trim() === '' ? 'KM’yi adreslerden hesapla' : 'KM’yi yeniden hesapla'}
          </Button>
        )}
      </Field>
    </div>
  )
}
