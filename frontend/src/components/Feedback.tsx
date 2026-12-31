import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from 'react'
import { Button, type Variant } from './Button'
import { Icon } from './Icon'

// ---------------------------------------------------------------- toast
type ToastKind = 'ok' | 'err' | 'info'
interface ToastItem { id: number; kind: ToastKind; text: string }

// ---------------------------------------------------------------- dialog
export interface DialogAction { key: string; label: string; variant?: Variant }
interface DialogOptions { title: string; message?: string; actions: DialogAction[] }
interface DialogState extends DialogOptions { resolve: (key: string | null) => void }

interface FeedbackApi {
  ok: (text: string) => void
  err: (text: string) => void
  info: (text: string) => void
  ask: (opts: DialogOptions) => Promise<string | null>
  confirm: (title: string, message: string, confirmText: string, danger?: boolean) => Promise<boolean>
}

const Ctx = createContext<FeedbackApi | null>(null)

export function useFeedback(): FeedbackApi {
  const v = useContext(Ctx)
  if (!v) throw new Error('FeedbackProvider eksik')
  return v
}

const TOAST_STYLE: Record<ToastKind, string> = {
  ok: 'bg-go text-white',
  err: 'bg-stop text-white',
  info: 'bg-ink text-white',
}

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const [dialog, setDialog] = useState<DialogState | null>(null)
  const nextId = useRef(1)

  const push = useCallback((kind: ToastKind, text: string) => {
    const id = nextId.current++
    setToasts((t) => [...t.slice(-2), { id, kind, text }])
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'err' ? 7000 : 4000)
  }, [])

  const ask = useCallback(
    (opts: DialogOptions) => new Promise<string | null>((resolve) => setDialog({ ...opts, resolve })),
    [],
  )

  const confirm = useCallback(
    async (title: string, message: string, confirmText: string, danger = false) =>
      (await ask({
        title,
        message,
        actions: [
          { key: 'yes', label: confirmText, variant: danger ? 'danger' : 'primary' },
          { key: 'no', label: 'Vazgeç', variant: 'outline' },
        ],
      })) === 'yes',
    [ask],
  )

  const api = useMemo<FeedbackApi>(
    () => ({
      ok: (t) => push('ok', t),
      err: (t) => push('err', t),
      info: (t) => push('info', t),
      ask,
      confirm,
    }),
    [push, ask, confirm],
  )

  const close = (key: string | null) => {
    dialog?.resolve(key)
    setDialog(null)
  }

  useEffect(() => {
    if (!dialog) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        dialog.resolve(null)
        setDialog(null)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [dialog])

  return (
    <Ctx.Provider value={api}>
      {children}

      <div
        className="pointer-events-none fixed inset-x-0 bottom-[calc(84px+env(safe-area-inset-bottom))] z-[80] mx-auto flex max-w-xl flex-col gap-2 px-4"
        role="status"
        aria-live="polite"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`animate-sheet pointer-events-auto flex items-start gap-2 rounded-[14px] border-2 border-ink px-4 py-3 text-base font-bold shadow-[0_3px_0_0_var(--color-ink)] ${TOAST_STYLE[t.kind]}`}
          >
            <Icon name={t.kind === 'ok' ? 'check' : t.kind === 'err' ? 'alert' : 'info'} className="mt-0.5 size-5" />
            <span className="min-w-0 flex-1">{t.text}</span>
          </div>
        ))}
      </div>

      {dialog && (
        <div className="fixed inset-0 z-[90] flex items-center justify-center p-4" role="alertdialog" aria-modal="true">
          <div className="animate-fade absolute inset-0 bg-ink/70" />
          <div className="animate-sheet relative w-full max-w-sm rounded-[20px] border-2 border-ink bg-surface p-5">
            <h2 className="text-xl font-black">{dialog.title}</h2>
            {dialog.message && <p className="mt-2 text-base leading-snug text-ink-soft">{dialog.message}</p>}
            <div className="mt-5 flex flex-col gap-2.5">
              {dialog.actions.map((a) => (
                <Button key={a.key} variant={a.variant ?? 'outline'} size="lg" full onClick={() => close(a.key)}>
                  {a.label}
                </Button>
              ))}
            </div>
          </div>
        </div>
      )}
    </Ctx.Provider>
  )
}
