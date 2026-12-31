import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { makePhotos, makeRecord, mockFetch, renderUi } from '../test/utils'
import { MailSheet } from './MailSheet'

afterEach(() => vi.unstubAllGlobals())

const PREVIEW = {
  to: ['claims@insurer-a.example'], subject: 'Çekici Hizmeti - 34 ABC 123 - INSA1',
  body: 'Merhaba,\n\nŞirket Kodu : INSA1', missing: [], can_send: true,
  attachments: [1, 2, 3, 4].map((i) => ({ filename: `34ABC123_${i}.jpg`, size_bytes: 600_000 })),
}

function open(record = makeRecord(), onUpdate = vi.fn()) {
  renderUi(<MailSheet record={record} open onClose={vi.fn()} onUpdate={onUpdate} onEdit={vi.fn()} onGoSettings={vi.fn()} />)
  return onUpdate
}

describe('Mail önizleme ve gönderim', () => {
  it('eksikleri Türkçe uyarır ve gönderimi kapatır', async () => {
    mockFetch({
      'GET /api/records/1/mail-preview': () => ({
        body: { ...PREVIEW, can_send: false, missing: ['Yapılan KM', '2 fotoğraf'], attachments: PREVIEW.attachments.slice(0, 2) },
      }),
    })
    open(makeRecord({ km: null, missing: ['Yapılan KM', '2 fotoğraf'], photos: makePhotos(2), photo_count: 2 }))
    expect(await screen.findByText('Şunlar eksik, mail henüz gönderilemez')).toBeInTheDocument()
    expect(screen.getByText('Yapılan KM', { selector: 'li' })).toBeInTheDocument()
    expect(screen.getByText('2 fotoğraf', { selector: 'li' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Onayla ve gönder/ })).toBeDisabled()
  })

  it('hazırken mail gövdesini ve ekleri gösterir; tek tıkla bir kez gönderir', async () => {
    const sent = makeRecord({ status: 'mail_sent', status_label: 'Mail Gönderildi', is_locked: true, can_send: false, missing: [], excel_synced: true,
      photos: makePhotos(4), photo_count: 4, mail_to: 'claims@insurer-a.example', mail_sent_at: '2026-12-14T12:32:00' })
    let release!: () => void
    const gate = new Promise<void>((r) => { release = r })
    const calls = mockFetch({
      'GET /api/records/1/mail-preview': () => ({ body: PREVIEW }),
      'POST /api/records/1/send': async () => {
        await gate
        return { body: { record: sent, excel_synced: true, excel_error: null, message: 'ok' } }
      },
    })
    const onUpdate = open(makeRecord({ can_send: true, missing: [], photos: makePhotos(4), photo_count: 4 }))

    expect(await screen.findByText('Gönderime hazır')).toBeInTheDocument()
    expect(screen.getByText('claims@insurer-a.example')).toBeInTheDocument()
    expect(screen.getByText('Çekici Hizmeti - 34 ABC 123 - INSA1')).toBeInTheDocument()
    expect(screen.getByText(/Ekler \(4 fotoğraf/)).toBeInTheDocument()

    const user = userEvent.setup()
    const btn = screen.getByRole('button', { name: /Onayla ve gönder/ })
    await user.click(btn)
    await user.click(btn) // ikinci dokunuş
    expect(screen.getByRole('button', { name: /Gönderiliyor/ })).toBeDisabled()
    release()
    await waitFor(() => expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({ status: 'mail_sent' })))
    expect(calls.filter((c) => c.method === 'POST' && c.url.endsWith('/send'))).toHaveLength(1)
  })

  it('gönderilmiş kayıtta kilit gösterir, gönder düğmesi yoktur', async () => {
    mockFetch({ 'GET /api/records/1/mail-preview': () => ({ body: { ...PREVIEW, can_send: false } }) })
    open(makeRecord({
      status: 'mail_sent', status_label: 'Mail Gönderildi', is_locked: true, can_send: false, missing: [],
      photos: makePhotos(4), photo_count: 4, mail_to: 'claims@insurer-a.example', mail_sent_at: '2026-12-14T12:32:00', excel_synced: true,
    }))
    expect(await screen.findByText('İkinci mail gönderilemez')).toBeInTheDocument()
    expect(screen.getByText(/14\.12\.2026 15:32 tarihinde/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Onayla ve gönder|Tekrar gönder/ })).not.toBeInTheDocument()
  })

  it('mail hatasında nedeni gösterir ve "Tekrar gönder" sunar; sunucu hatasını kayda işler', async () => {
    const failed = makeRecord({ status: 'mail_failed', status_label: 'Mail Hatası', can_send: true, missing: [],
      mail_error: 'Mail sunucusuna bağlanılamadı.', photos: makePhotos(4), photo_count: 4 })
    mockFetch({
      'GET /api/records/1/mail-preview': () => ({ body: PREVIEW }),
      'POST /api/records/1/send': () => ({
        status: 502, body: { detail: { code: 'mail_failed', message: 'Mail gönderilemedi: Mail sunucusuna bağlanılamadı.', record: failed } },
      }),
    })
    const onUpdate = open(makeRecord({ can_send: true, missing: [], photos: makePhotos(4), photo_count: 4 }))
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Onayla ve gönder/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/Mail sunucusuna bağlanılamadı/)
    expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({ status: 'mail_failed' }))
  })
})
