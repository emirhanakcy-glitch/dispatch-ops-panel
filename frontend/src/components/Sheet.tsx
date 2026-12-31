import { useEffect, type ReactNode } from 'react'
import { useBackClose } from '../lib/useBackClose'
import { Icon } from './Icon'

interface Props {
  open: boolean
  onClose: () => void
  title: ReactNode
  children: ReactNode
  footer?: ReactNode
  tall?: boolean
}

/** Alttan açılan sayfa. Telefonun geri tuşu ve Esc ile kapanır; arka plan kaydırılmaz. */
export function Sheet({ open, onClose, title, children, footer, tall = false }: Props) {
  useBackClose(open, onClose)

  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKey)
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center" role="dialog" aria-modal="true">
      <div className="animate-fade absolute inset-0 bg-ink/65" onClick={onClose} />
      <div
        className={`animate-sheet relative flex w-full max-w-xl flex-col rounded-t-[22px] border-x-2 border-t-2 border-ink bg-concrete ${
          tall ? 'h-[94dvh]' : 'max-h-[94dvh]'
        }`}
      >
        <div className="flex items-center justify-between gap-3 px-4 pb-2 pt-3">
          <h2 className="min-w-0 flex-1 truncate text-xl font-black">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Kapat"
            className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-surface active:translate-y-[2px]"
          >
            <Icon name="x" />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-4">{children}</div>
        {footer && (
          <div className="border-t-2 border-ink bg-surface px-4 pt-3 pb-[max(12px,env(safe-area-inset-bottom))]">
            {footer}
          </div>
        )}
      </div>
    </div>
  )
}
