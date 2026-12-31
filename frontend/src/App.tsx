import { useCallback, useEffect, useState } from 'react'
import { AccessGate } from './components/AccessGate'
import { FeedbackProvider } from './components/Feedback'
import { Icon, type IconName } from './components/Icon'
import { api, errorMessage, UNAUTHORIZED_EVENT } from './lib/api'
import { todayStr } from './lib/format'
import type { Company, TowRecord } from './lib/types'
import { useRecords } from './lib/useRecords'
import { NewRecordPage } from './pages/NewRecordPage'
import { SettingsPage } from './pages/SettingsPage'
import { TodayPage } from './pages/TodayPage'

type Tab = 'new' | 'today' | 'settings'

const HASH: Record<Tab, string> = { new: '#/yeni', today: '#/bugun', settings: '#/ayarlar' }
const TITLE: Record<Tab, string> = { new: 'Yeni çekici kaydı', today: 'Araçlar', settings: 'Ayarlar' }

function tabFromHash(): Tab {
  const h = window.location.hash
  if (h.startsWith('#/yeni')) return 'new'
  if (h.startsWith('#/ayarlar')) return 'settings'
  return 'today'
}

function Shell() {
  const [tab, setTabState] = useState<Tab>(tabFromHash)
  const [day, setDay] = useState(todayStr)
  const [focusId, setFocusId] = useState<number | null>(null)
  const [authNeeded, setAuthNeeded] = useState(false)
  const [companies, setCompanies] = useState<Company[]>([])
  const [companiesLoading, setCompaniesLoading] = useState(true)
  const [companiesError, setCompaniesError] = useState<string | null>(null)

  const records = useRecords(day, !authNeeded)
  const defaultCompanyCode = companies.find((c) => c.is_default && c.is_active)?.code ?? ''

  const setTab = useCallback((t: Tab) => {
    setTabState(t)
    window.history.replaceState(window.history.state, '', HASH[t])
    window.scrollTo({ top: 0 })
  }, [])

  const loadCompanies = useCallback(async () => {
    setCompaniesLoading(true)
    try {
      setCompanies(await api.listCompanies())
      setCompaniesError(null)
    } catch (e) {
      setCompaniesError(errorMessage(e))
    } finally {
      setCompaniesLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadCompanies()
  }, [loadCompanies])

  useEffect(() => {
    const onUnauthorized = () => setAuthNeeded(true)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  const openRecord = useCallback(
    (id: number) => {
      setDay(todayStr())
      setFocusId(id)
      setTab('today')
    },
    [setTab],
  )

  const onCreated = useCallback(
    (rec: TowRecord) => {
      records.upsert(rec)
      void records.refresh(true)
      openRecord(rec.id)
    },
    [records, openRecord],
  )

  const pendingBadge =
    day === todayStr() && records.data ? records.data.counts.pending + records.data.counts.sending : 0

  const nav: { tab: Tab; label: string; icon: IconName }[] = [
    { tab: 'new', label: 'Yeni SMS', icon: 'plus' },
    { tab: 'today', label: 'Araçlar', icon: 'truck' },
    { tab: 'settings', label: 'Ayarlar', icon: 'sliders' },
  ]

  return (
    <div className="min-h-dvh bg-concrete font-sans text-ink">
      <header className="sticky top-0 z-30 border-b-2 border-beacon bg-ink pt-[env(safe-area-inset-top)] text-white">
        <div className="mx-auto flex h-14 max-w-xl items-center gap-3 px-4">
          <span className="flex size-9 items-center justify-center rounded-[10px] bg-beacon text-ink">
            <Icon name="truck" className="size-6" />
          </span>
          <div className="min-w-0 leading-tight">
            <p className="truncate text-lg font-black">Dispatch Ops</p>
            <p className="truncate text-sm font-semibold text-white/70">{TITLE[tab]}</p>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-xl px-4 pt-4 pb-[calc(104px+env(safe-area-inset-bottom))]">
        {/* Sayfalar gizlenir, söküldüğünde form içeriği kaybolmasın diye */}
        <div hidden={tab !== 'new'}>
          <NewRecordPage
            companies={companies}
            defaultCompanyCode={defaultCompanyCode}
            onCreated={onCreated}
            onOpenExisting={openRecord}
            onGoSettings={() => setTab('settings')}
          />
        </div>
        <div hidden={tab !== 'today'}>
          <TodayPage
            day={day}
            setDay={setDay}
            data={records.data}
            loading={records.loading}
            error={records.error}
            refresh={records.refresh}
            onUpdate={records.upsert}
            onRemove={records.remove}
            focusId={focusId}
            companies={companies}
            defaultCompanyCode={defaultCompanyCode}
            onGoSettings={() => setTab('settings')}
            onGoNew={() => setTab('new')}
          />
        </div>
        <div hidden={tab !== 'settings'}>
          <SettingsPage
            companies={companies}
            loading={companiesLoading}
            error={companiesError}
            reload={() => void loadCompanies()}
          />
        </div>
      </main>

      <nav
        aria-label="Ana menü"
        className="fixed inset-x-0 bottom-0 z-40 border-t-2 border-beacon bg-ink pb-[env(safe-area-inset-bottom)]"
      >
        <div className="mx-auto grid max-w-xl grid-cols-3">
          {nav.map((n) => {
            const on = tab === n.tab
            return (
              <button
                key={n.tab}
                type="button"
                onClick={() => setTab(n.tab)}
                aria-current={on ? 'page' : undefined}
                className={`relative flex min-h-[68px] flex-col items-center justify-center gap-1 text-base font-extrabold active:bg-white/10 ${
                  on ? 'text-beacon' : 'text-white/75'
                }`}
              >
                {on && <span className="absolute inset-x-6 top-0 h-1 rounded-b-full bg-beacon" />}
                <span className="relative">
                  <Icon name={n.icon} className="size-7" />
                  {n.tab === 'today' && pendingBadge > 0 && (
                    <span className="absolute -right-3 -top-2 flex min-w-5 items-center justify-center rounded-full border-2 border-ink bg-beacon px-1 text-xs font-black text-ink">
                      {pendingBadge}
                    </span>
                  )}
                </span>
                {n.label}
              </button>
            )
          })}
        </div>
      </nav>

      {authNeeded && (
        <AccessGate
          onSuccess={() => {
            setAuthNeeded(false)
            void loadCompanies()
            void records.refresh()
          }}
        />
      )}
    </div>
  )
}

export default function App() {
  return (
    <FeedbackProvider>
      <Shell />
    </FeedbackProvider>
  )
}
