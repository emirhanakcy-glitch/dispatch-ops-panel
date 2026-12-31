import { useEffect, useRef } from 'react'

/**
 * Açık bir sheet/önizleme için telefonun "geri" tuşunu bağlar: geri -> sheet kapanır, sayfadan çıkılmaz.
 * Sheet koddan kapatılırsa eklenen geçmiş kaydı da temizlenir.
 */
export function useBackClose(open: boolean, onClose: () => void): void {
  const cb = useRef(onClose)
  cb.current = onClose

  useEffect(() => {
    if (!open) return
    const token = Math.random().toString(36).slice(2)
    history.pushState({ sheet: token }, '')
    let popped = false
    const onPop = () => {
      popped = true
      cb.current()
    }
    window.addEventListener('popstate', onPop, { once: true })
    return () => {
      window.removeEventListener('popstate', onPop)
      if (!popped && (history.state as { sheet?: string } | null)?.sheet === token) history.back()
    }
  }, [open])
}
