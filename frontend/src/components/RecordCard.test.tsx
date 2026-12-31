import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import { makePhotos, makeRecord, mockFetch, renderUi } from '../test/utils'
import { RecordCard } from './RecordCard'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function card(rec = makeRecord(), expanded = true) {
  const handlers = { onToggle: vi.fn(), onUpdate: vi.fn(), onOpenMail: vi.fn(), onEdit: vi.fn() }
  renderUi(<RecordCard record={rec} expanded={expanded} {...handlers} />)
  return handlers
}

describe('Araç kartı', () => {
  it('özet satırında plaka, şirket, rota, KM ve foto sayısı görünür', () => {
    card(makeRecord({ photos: makePhotos(2), photo_count: 2 }), false)
    expect(screen.getByRole('img', { name: 'Plaka 34 ABC 123' })).toBeInTheDocument()
    expect(screen.getByText('INSA1')).toBeInTheDocument()
    expect(screen.getByText('Kadıköy')).toBeInTheDocument()
    expect(screen.getByText('14,5 km')).toBeInTheDocument()
    expect(screen.getByText('2/4')).toBeInTheDocument()
    expect(screen.getByText('Fotoğraf/KM Bekliyor')).toBeInTheDocument()
  })

  it('KM alanı odaktan çıkınca kaydeder', async () => {
    const calls = mockFetch({ 'PATCH /api/records/1': ({ body }) => ({ body: makeRecord({ km: (body as { km: number }).km }) }) })
    const { onUpdate } = card(makeRecord({ km: null }))
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Yapılan KM'), '22,5')
    await user.tab()
    await waitFor(() => expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({ km: 22.5 })))
    expect(calls[0].body).toEqual({ km: 22.5 })
  })

  it('galeriden fazla dosya seçilirse sadece boş yer kadarını yükler', async () => {
    const spy = vi.spyOn(api, 'uploadPhotos').mockResolvedValue(makeRecord({ photos: makePhotos(4), photo_count: 4 }))
    const { onUpdate } = card(makeRecord({ photos: makePhotos(2), photo_count: 2 }))
    const input = document.querySelector('input[multiple]') as HTMLInputElement
    const files = [1, 2, 3].map((i) => new File([`x${i}`], `f${i}.jpg`, { type: 'image/jpeg' }))
    fireEvent.change(input, { target: { files } })

    await waitFor(() => expect(spy).toHaveBeenCalledOnce())
    expect(spy.mock.calls[0][0]).toBe(1)
    expect(spy.mock.calls[0][1]).toHaveLength(2)
    expect(await screen.findByText(/sadece ilk 2 fotoğraf yüklendi/)).toBeInTheDocument()
    await waitFor(() => expect(onUpdate).toHaveBeenCalled())
  })

  it('4 foto doluyken toplu seçim düğmesi çıkmaz; yuvalar önizlenebilir', async () => {
    card(makeRecord({ photos: makePhotos(4), photo_count: 4, can_send: true, missing: [] }))
    expect(screen.queryByRole('button', { name: /Galeriden/ })).not.toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Fotoğraf 3, önizle' }))
    expect(screen.getByRole('dialog', { name: 'Fotoğraf 3' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Değiştir/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Sil$/ })).toBeInTheDocument()
  })

  it('gönderilmiş kart kilitlidir: düzenleme, yükleme ve silme yok', async () => {
    const { onOpenMail } = card(
      makeRecord({
        status: 'mail_sent', status_label: 'Mail Gönderildi', is_locked: true, can_send: false, missing: [],
        photos: makePhotos(4), photo_count: 4, mail_sent_at: '2026-12-14T12:32:00',
      }),
    )
    expect(screen.getByText(/Kayıt kilitli/)).toBeInTheDocument()
    expect(screen.getByLabelText('Yapılan KM')).toBeDisabled()
    expect(screen.queryByRole('button', { name: /düzenle/i })).not.toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Fotoğraf 1, önizle' }))
    expect(screen.queryByRole('button', { name: /^Sil$/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Önizlemeyi kapat' }))
    await user.click(screen.getByRole('button', { name: /Gönderilen maili göster/ }))
    expect(onOpenMail).toHaveBeenCalled()
  })

  it('eksik gereksinimleri kartta listeler', () => {
    card(makeRecord({ km: null, missing: ['Yapılan KM', '4 fotoğraf'] }))
    expect(screen.getByText('Mail için eksikler')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mail önizlemesi' })).toBeInTheDocument()
  })
})
