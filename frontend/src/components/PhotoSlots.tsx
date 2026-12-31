import { useRef, useState, type ChangeEvent } from 'react'
import { api, errorMessage, photoSrc } from '../lib/api'
import { prepareImage } from '../lib/image'
import type { Photo, TowRecord } from '../lib/types'
import { useBackClose } from '../lib/useBackClose'
import { Button } from './Button'
import { useFeedback } from './Feedback'
import { Icon, Spinner } from './Icon'

const SLOTS = [1, 2, 3, 4]

interface Props {
  record: TowRecord
  locked: boolean
  onChange: (rec: TowRecord) => void
}

/** 4 fotoğraf yuvası: toplu galeri seçimi, tek yuvaya yükleme/değiştirme, önizleme ve silme. */
export function PhotoSlots({ record, locked, onChange }: Props) {
  const fb = useFeedback()
  const bulkRef = useRef<HTMLInputElement>(null)
  const slotRef = useRef<HTMLInputElement>(null)
  const pendingPos = useRef<number | null>(null)
  const [progress, setProgress] = useState<number | null>(null)
  const [preparing, setPreparing] = useState(false)
  const [viewer, setViewer] = useState<Photo | null>(null)

  const busy = preparing || progress !== null
  const byPos = new Map(record.photos.map((p) => [p.position, p]))
  const free = SLOTS.length - record.photos.length
  useBackClose(viewer !== null, () => setViewer(null))

  async function run(fn: (onProgress: (p: number) => void) => Promise<TowRecord>) {
    setProgress(0)
    try {
      onChange(await fn(setProgress))
    } catch (e) {
      fb.err(errorMessage(e))
    } finally {
      setProgress(null)
      setPreparing(false)
    }
  }

  async function onBulk(e: ChangeEvent<HTMLInputElement>) {
    const picked = Array.from(e.target.files ?? [])
    e.target.value = ''
    if (!picked.length) return
    if (free <= 0) {
      fb.info('4 yuva da dolu. Değiştirmek için bir fotoğrafa dokunun.')
      return
    }
    let files = picked
    if (picked.length > free) {
      files = picked.slice(0, free)
      fb.info(`Boş yer ${free} tane: sadece ilk ${free} fotoğraf yüklendi.`)
    }
    setPreparing(true)
    const prepared = await Promise.all(files.map((f) => prepareImage(f)))
    setPreparing(false)
    await run((p) => api.uploadPhotos(record.id, prepared, p))
  }

  async function onSlot(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = ''
    const pos = pendingPos.current
    pendingPos.current = null
    if (!file || !pos) return
    setPreparing(true)
    const prepared = await prepareImage(file)
    setPreparing(false)
    setViewer(null)
    await run((p) => api.putPhoto(record.id, pos, prepared, p))
  }

  function pickForSlot(pos: number) {
    pendingPos.current = pos
    slotRef.current?.click()
  }

  async function remove(photo: Photo) {
    const ok = await fb.confirm(`Fotoğraf ${photo.position} silinsin mi?`, 'Yuva boşalır, yerine yenisini ekleyebilirsiniz.', 'Sil', true)
    if (!ok) return
    setViewer(null)
    try {
      onChange(await api.deletePhoto(record.id, photo.position))
    } catch (e) {
      fb.err(errorMessage(e))
    }
  }

  return (
    <section aria-label="Fotoğraflar">
      <div className="mb-2 flex items-baseline justify-between">
        <h3 className="text-lg font-black">Fotoğraflar</h3>
        <span
          className={`text-lg font-black tabular-nums ${record.photos.length === 4 ? 'text-go' : 'text-beacon-deep'}`}
          aria-label={`${record.photos.length} / 4 fotoğraf yüklendi`}
        >
          {record.photos.length}/4
        </span>
      </div>

      <input ref={bulkRef} type="file" accept="image/*" multiple hidden onChange={onBulk} />
      <input ref={slotRef} type="file" accept="image/*" hidden onChange={onSlot} />

      {!locked && free > 0 && (
        <Button variant="dark" size="lg" full icon="image" disabled={busy} onClick={() => bulkRef.current?.click()} className="mb-3">
          {record.photos.length === 0 ? 'Galeriden 4 fotoğraf seç' : `Galeriden ${free} fotoğraf daha seç`}
        </Button>
      )}

      <div className="relative grid grid-cols-2 gap-3">
        {SLOTS.map((pos) => {
          const photo = byPos.get(pos)
          return photo ? (
            <button
              key={pos}
              type="button"
              onClick={() => setViewer(photo)}
              className="relative aspect-square overflow-hidden rounded-[14px] border-2 border-ink bg-ink active:translate-y-[2px]"
              aria-label={`Fotoğraf ${pos}, önizle`}
            >
              <img src={photoSrc(photo)} alt={`Fotoğraf ${pos}`} className="size-full object-cover" loading="lazy" />
              <span className="absolute left-2 top-2 flex size-7 items-center justify-center rounded-full border-2 border-ink bg-beacon text-sm font-black">
                {pos}
              </span>
            </button>
          ) : (
            <button
              key={pos}
              type="button"
              disabled={locked || busy}
              onClick={() => pickForSlot(pos)}
              className="flex aspect-square flex-col items-center justify-center gap-1.5 rounded-[14px] border-2 border-dashed border-ink/60 bg-surface text-ink-soft active:translate-y-[2px] disabled:opacity-50"
              aria-label={`Fotoğraf ${pos} ekle`}
            >
              <Icon name="camera" className="size-8" />
              <span className="text-base font-bold">Fotoğraf {pos}</span>
            </button>
          )
        })}

        {busy && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-[14px] bg-ink/80 px-8 text-white">
            <Spinner className="size-8" />
            <p className="text-lg font-extrabold">
              {preparing ? 'Fotoğraflar hazırlanıyor…' : `Yükleniyor %${progress ?? 0}`}
            </p>
            {!preparing && (
              <div className="h-3 w-full overflow-hidden rounded-full bg-white/25">
                <div className="h-full bg-beacon transition-[width]" style={{ width: `${progress ?? 0}%` }} />
              </div>
            )}
          </div>
        )}
      </div>

      {viewer && (
        <div className="fixed inset-0 z-[60] flex flex-col bg-black" role="dialog" aria-modal="true" aria-label={`Fotoğraf ${viewer.position}`}>
          <div className="flex items-center justify-between px-4 pb-2 pt-[max(12px,env(safe-area-inset-top))] text-white">
            <p className="text-lg font-extrabold">Fotoğraf {viewer.position}</p>
            <button
              type="button"
              onClick={() => setViewer(null)}
              aria-label="Önizlemeyi kapat"
              className="flex size-12 items-center justify-center rounded-full border-2 border-white/80 active:translate-y-[2px]"
            >
              <Icon name="x" />
            </button>
          </div>
          <img src={photoSrc(viewer)} alt={`Fotoğraf ${viewer.position}`} className="min-h-0 flex-1 object-contain" />
          {!locked && (
            <div className="grid grid-cols-2 gap-3 px-4 pt-3 pb-[max(16px,env(safe-area-inset-bottom))]">
              <Button variant="outline" size="lg" icon="camera" onClick={() => pickForSlot(viewer.position)}>
                Değiştir
              </Button>
              <Button variant="danger" size="lg" icon="trash" onClick={() => void remove(viewer)}>
                Sil
              </Button>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
