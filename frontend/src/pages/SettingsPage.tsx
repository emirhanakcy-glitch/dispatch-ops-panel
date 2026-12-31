import { useState } from 'react'
import { Button, buttonClass } from '../components/Button'
import { CompanySheet } from '../components/CompanySheet'
import { useFeedback } from '../components/Feedback'
import { Icon, Spinner } from '../components/Icon'
import { api, errorMessage, excelDownloadUrl, getAccessKey, setAccessKey } from '../lib/api'
import type { Company } from '../lib/types'

interface Props {
  companies: Company[]
  loading: boolean
  error: string | null
  reload: () => void
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-[18px] border-2 border-ink bg-surface p-4">
      <h2 className="mb-3 text-xl font-black">{title}</h2>
      {children}
    </section>
  )
}

/** Ekran 4: sigorta şirketleri + mail adresleri, master Excel indirme. */
export function SettingsPage({ companies, loading, error, reload }: Props) {
  const fb = useFeedback()
  const [target, setTarget] = useState<Company | 'new' | null>(null)
  const [rebuilding, setRebuilding] = useState(false)
  const webhookUrl = `${window.location.origin}/api/webhook/sms`
  const defaultCompany = companies.find((c) => c.is_default && c.is_active)

  async function rebuild() {
    const ok = await fb.confirm(
      "Excel yeniden oluşturulsun mu?",
      'Dosya, gönderim denenmiş kayıtlardan sıfırdan üretilir. Mevcut dosya yedeklenir.',
      'Yeniden oluştur',
    )
    if (!ok) return
    setRebuilding(true)
    try {
      fb.ok((await api.rebuildExcel()).message)
    } catch (e) {
      fb.err(errorMessage(e))
    } finally {
      setRebuilding(false)
    }
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text)
      fb.ok('Kopyalandı.')
    } catch {
      fb.info('Kopyalanamadı. Adresi elle seçip kopyalayın.')
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <Section title="Sigorta şirketleri">
        <p className="mb-3 text-base text-ink-soft">
          SMS'teki şirket kodu burada tanımlı olmalı; mail bu adreslere gider.
        </p>
        <p
          className={`mb-3 rounded-[12px] px-3.5 py-2.5 text-base font-bold ${
            defaultCompany ? 'bg-go-soft text-go' : 'bg-warn-soft text-ink'
          }`}
        >
          {defaultCompany
            ? `Varsayılan şirket: ${defaultCompany.code}. SMS'te şirket kodu yoksa otomatik yazılır; kayıtta değiştirebilirsiniz.`
            : 'Varsayılan şirket seçilmedi. Bir şirketi açıp “Varsayılan şirket”i işaretlerseniz yeni kayıtlarda otomatik dolar.'}
        </p>
        <Button variant="primary" size="lg" full icon="plus" onClick={() => setTarget('new')}>
          Şirket ekle
        </Button>

        {loading && companies.length === 0 && (
          <p className="mt-4 flex items-center gap-2 text-base font-bold text-ink-soft"><Spinner /> Yükleniyor…</p>
        )}
        {error && (
          <div className="mt-4 rounded-[12px] bg-stop-soft p-3 text-base font-bold text-stop">
            {error}
            <Button variant="outline" icon="refresh" className="mt-2 block" onClick={reload}>Tekrar dene</Button>
          </div>
        )}
        {!loading && !error && companies.length === 0 && (
          <p className="mt-4 rounded-[12px] border-2 border-dashed border-ink/50 p-4 text-center text-base font-bold text-ink-soft">
            Henüz şirket yok. İlk şirketi ekleyin.
          </p>
        )}

        <ul className="mt-4 flex flex-col gap-2.5">
          {companies.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => setTarget(c)}
                className={`flex w-full items-start justify-between gap-3 rounded-[14px] border-2 border-ink bg-white p-3.5 text-left active:translate-y-[2px] ${c.is_active ? '' : 'opacity-60'}`}
              >
                <span className="min-w-0">
                  <span className="flex flex-wrap items-baseline gap-x-2">
                    <span className="text-lg font-black">{c.code}</span>
                    {c.name && <span className="text-base text-ink-soft">{c.name}</span>}
                    {c.is_default && (
                      <span className="rounded-full bg-beacon px-2 text-sm font-black">Varsayılan</span>
                    )}
                    {!c.is_active && <span className="rounded-full bg-concrete px-2 text-sm font-bold">Pasif</span>}
                  </span>
                  {c.recipients.length > 0 ? (
                    <span className="mt-1 block break-all text-base font-semibold">{c.recipients.join(', ')}</span>
                  ) : (
                    <span className="mt-1 flex items-center gap-1.5 text-base font-bold text-stop">
                      <Icon name="alert" className="size-4" /> Mail adresi yok
                    </span>
                  )}
                </span>
                <Icon name="edit" className="mt-1 size-5 text-ink-soft" />
              </button>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Master Excel">
        <p className="mb-3 text-base text-ink-soft">
          Her gönderimde master_dispatch.xlsx dosyasına yeni satır eklenir. Dosyayı indirmeniz yeterli, ayrıca güncellemeniz gerekmez.
        </p>
        <a href={excelDownloadUrl()} download="master_dispatch.xlsx" className={buttonClass('primary', 'lg', true)}>
          <Icon name="download" /> Güncel Excel'i indir
        </a>
        <Button variant="outline" full icon="refresh" loading={rebuilding} onClick={() => void rebuild()} className="mt-3">
          Excel'i kayıtlardan yeniden oluştur
        </Button>
      </Section>

      <Section title="Otomatik SMS yönlendirme">
        <p className="text-base text-ink-soft">
          Telefondaki SMS yönlendirme uygulamasına şu adresi ve gizli anahtarı girerseniz SMS'ler kendiliğinden kayıt olarak gelir.
        </p>
        <div className="mt-3 rounded-[12px] border-2 border-ink bg-white p-3">
          <p className="text-sm font-bold text-ink-soft">Adres (POST)</p>
          <p className="break-all text-base font-bold">{webhookUrl}</p>
          <p className="mt-2 text-sm font-bold text-ink-soft">Başlık</p>
          <p className="text-base font-bold">X-Webhook-Secret: sunucudaki WEBHOOK_SECRET değeri</p>
        </div>
        <Button variant="outline" full icon="copy" onClick={() => void copy(webhookUrl)} className="mt-3">
          Adresi kopyala
        </Button>
      </Section>

      {getAccessKey() && (
        <Button
          variant="outline"
          full
          icon="logout"
          onClick={() => {
            setAccessKey('')
            window.location.reload()
          }}
        >
          Oturumu kapat
        </Button>
      )}

      <CompanySheet target={target} onClose={() => setTarget(null)} onSaved={reload} />
    </div>
  )
}
