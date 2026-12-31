import type { RecordStatus } from '../lib/types'
import { Icon } from './Icon'

const STYLES: Record<RecordStatus, string> = {
  pending: 'bg-warn-soft text-ink border-beacon-deep',
  sending: 'bg-sign text-white border-ink',
  mail_sent: 'bg-go-soft text-go border-go',
  mail_failed: 'bg-stop-soft text-stop border-stop',
}

/**
 * Durum rozeti. Dar ekranda kart dışına taşmaması için: kapsayıcı genişliğiyle sınırlı (max-w-full),
 * simge küçülmez (shrink-0), uzun etiket tek satırda kesilir (truncate), rozet satır içinde bölünmez.
 */
export function StatusBadge({ status, label }: { status: RecordStatus; label: string }) {
  return (
    <span
      title={label}
      className={`inline-flex max-w-full min-w-0 items-center gap-1.5 rounded-full border-2 px-2.5 py-1 text-sm font-bold leading-none ${STYLES[status]}`}
    >
      {status === 'sending' && <span className="size-2 shrink-0 animate-beacon rounded-full bg-white" />}
      {status === 'mail_sent' && <Icon name="lock" className="size-4" />}
      {status === 'mail_failed' && <Icon name="alert" className="size-4" />}
      <span className="min-w-0 truncate whitespace-nowrap">{label}</span>
    </span>
  )
}
