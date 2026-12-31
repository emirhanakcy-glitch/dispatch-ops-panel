import { useState, type FormEvent } from 'react'
import { api, errorMessage, setAccessKey } from '../lib/api'
import { Button } from './Button'
import { Icon } from './Icon'

/** Sunucuda APP_ACCESS_KEY tanımlıysa ilk açılışta (ve anahtar geçersizse) çıkar. */
export function AccessGate({ onSuccess }: { onSuccess: () => void }) {
  const [key, setKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!key.trim()) return
    setBusy(true)
    setError(null)
    setAccessKey(key.trim())
    try {
      await api.listCompanies()
      onSuccess()
    } catch (err) {
      setAccessKey('')
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-ink p-5">
      <form onSubmit={submit} className="w-full max-w-sm rounded-[22px] border-2 border-beacon bg-surface p-5">
        <div className="mb-4 flex size-14 items-center justify-center rounded-[14px] border-2 border-ink bg-beacon">
          <Icon name="truck" className="size-8" />
        </div>
        <h1 className="text-2xl font-black">Dispatch Ops Panel</h1>
        <p className="mt-1 text-base text-ink-soft">Devam etmek için erişim anahtarını girin.</p>
        <label htmlFor="access-key" className="mt-5 mb-1.5 block text-base font-extrabold">Erişim anahtarı</label>
        <input
          id="access-key"
          type="password"
          autoFocus
          autoComplete="current-password"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          className="min-h-14 w-full rounded-[12px] border-2 border-ink bg-white px-3.5 text-lg font-semibold focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-sign"
        />
        {error && <p role="alert" className="mt-3 rounded-[12px] bg-stop px-3.5 py-2.5 text-base font-bold text-white">{error}</p>}
        <Button type="submit" variant="primary" size="lg" full loading={busy} disabled={!key.trim()} className="mt-5">
          Giriş yap
        </Button>
      </form>
    </div>
  )
}
