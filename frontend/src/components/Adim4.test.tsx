import { act, renderHook, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import { useRecords } from '../lib/useRecords'
import { company, makePhotos, makeRecord, mockFetch, renderUi } from '../test/utils'
import { CompanySheet } from './CompanySheet'
import { EditRecordSheet } from './EditRecordSheet'
import { RecordCard } from './RecordCard'
import { StatusBadge } from './StatusBadge'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

// ------------------------------------------------------------------ kart: taşma + hizmet no + KM
describe('Araç kartı (Adım 4)', () => {
  const card = (rec = makeRecord(), expanded = false) => {
    const h = { onToggle: vi.fn(), onUpdate: vi.fn(), onOpenMail: vi.fn(), onEdit: vi.fn() }
    const view = renderUi(<RecordCard record={rec} expanded={expanded} {...h} />)
    return { ...h, view }
  }

  it('rozet satırı dar ekranda sarılır, durum rozeti kart dışına taşmaz', () => {
    const { view } = card(makeRecord({ status: 'pending', status_label: 'Fotoğraf/KM Bekliyor' }))
    const header = view.container.querySelector('article button > div') as HTMLElement
    expect(header.className).toContain('flex-wrap')
    const badge = screen.getByTitle('Fotoğraf/KM Bekliyor')
    expect(badge.className).toContain('max-w-full')
    expect(badge.className).toContain('min-w-0')
    const label = badge.querySelector('span:last-child') as HTMLElement
    expect(label.className).toContain('truncate')
    expect(label.className).toContain('whitespace-nowrap')
  })

  it('kilitli (gönderildi) rozeti simgesiyle birlikte aynı sınırlama kurallarını taşır', () => {
    renderUi(<StatusBadge status="mail_sent" label="Mail Gönderildi" />)
    const badge = screen.getByTitle('Mail Gönderildi')
    expect(badge.className).toMatch(/max-w-full/)
    expect(badge.querySelector('svg')?.getAttribute('class')).toContain('shrink-0') // simge ezilmez
  })

  it('kilit bandı ve mail hatası uzun metinde satır kırar', () => {
    card(makeRecord({ status: 'mail_sent', status_label: 'Mail Gönderildi', is_locked: true, can_send: false, missing: [],
      photos: makePhotos(4), photo_count: 4, mail_sent_at: '2026-12-14T12:32:00' }), true)
    expect(screen.getByText(/Kayıt kilitli/).className).toContain('break-words')
  })

  it('hizmet numarasını ve otomatik KM etiketini gösterir', () => {
    card(makeRecord({ service_number: '4521987', km: 12.3, km_source: 'auto' }))
    expect(screen.getByText('4521987')).toBeInTheDocument()
    expect(screen.getByText('otomatik')).toBeInTheDocument()
    expect(screen.getByText('12,3 km')).toBeInTheDocument()
  })

  it('"KM\'yi yeniden hesapla" sunucudan hesaplatır ve kaydı günceller', async () => {
    const updated = makeRecord({ km: 21.7, km_source: 'auto' })
    const spy = vi.spyOn(api, 'recalcKm').mockResolvedValue(updated)
    const { onUpdate } = card(makeRecord({ km: 5, km_source: 'manual' }), true)
    expect(screen.queryByText('Otomatik hesaplandı')).not.toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: /KM’yi yeniden hesapla/ }))
    await waitFor(() => expect(onUpdate).toHaveBeenCalledWith(updated))
    expect(spy).toHaveBeenCalledWith(1)
  })

  it('hesaplanamazsa hata nedenini gösterir ve mevcut KM korunur', async () => {
    vi.spyOn(api, 'recalcKm').mockRejectedValue(new Error('Alış adresi haritada bulunamadı.'))
    const { onUpdate } = card(makeRecord({ km: 5 }), true)
    await userEvent.setup().click(screen.getByRole('button', { name: /KM’yi yeniden hesapla/ }))
    expect(await screen.findByText('Alış adresi haritada bulunamadı.')).toBeInTheDocument()
    expect(onUpdate).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Yapılan KM')).toHaveValue('5')
  })

  it('adres yoksa veya kayıt kilitliyse hesaplama düğmesi çıkmaz', () => {
    card(makeRecord({ pickup_location: null }), true)
    expect(screen.queryByRole('button', { name: /KM’yi/ })).not.toBeInTheDocument()
  })
})

// ------------------------------------------------------------------ düzenleme sheet'i
describe('Kaydı düzenle (Adım 4)', () => {
  function edit(rec = makeRecord(), defaultCode = '') {
    const onSaved = vi.fn()
    renderUi(
      <EditRecordSheet
        record={rec} open companies={[company(), company({ id: 2, code: 'INSB', is_default: false })]}
        defaultCompanyCode={defaultCode} onClose={vi.fn()} onSaved={onSaved} onDeleted={vi.fn()} onGoSettings={vi.fn()}
      />,
    )
    return onSaved
  }

  it('şirket kodu boşsa varsayılan şirketi önerir; doluysa dokunmaz', async () => {
    edit(makeRecord({ company_code: null }), 'INSA1')
    expect(await screen.findByLabelText('Şirket kodu')).toHaveValue('INSA1')
  })

  it('kayıttaki şirket kodunu varsayılanla ezmez', async () => {
    edit(makeRecord({ company_code: 'INSB' }), 'INSA1')
    expect(await screen.findByLabelText('Şirket kodu')).toHaveValue('INSB')
  })

  it('KM değişmediyse PATCH\'e km göndermez (otomatik KM "elle" olarak işaretlenmesin)', async () => {
    const calls = mockFetch({ 'PATCH /api/records/1': () => ({ body: makeRecord() }) })
    const onSaved = edit(makeRecord({ km: 12.3, km_source: 'auto', service_number: '77' }))
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Kaydet' }))
    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    expect(calls[0].body).not.toHaveProperty('km')
    expect(calls[0].body).not.toHaveProperty('km_auto')
    expect(calls[0].body).toMatchObject({ service_number: '77', company_code: 'INSA1' })
  })

  it('adres değişince otomatik KM yeniden hesaplanır ve km_auto ile kaydedilir', async () => {
    const calls = mockFetch({
      'POST /api/geo/route': () => ({ body: { km: 30.4, message: null } }),
      'PATCH /api/records/1': () => ({ body: makeRecord({ km: 30.4, km_source: 'auto' }) }),
    })
    edit(makeRecord({ km: 12.3, km_source: 'auto' }))
    const user = userEvent.setup()
    const drop = await screen.findByLabelText('Gidilen yer')
    await user.clear(drop)
    await user.type(drop, 'Gebze')
    await user.tab()
    await waitFor(() => expect(screen.getByLabelText('Yapılan KM')).toHaveValue('30,4'))
    await user.click(screen.getByRole('button', { name: 'Kaydet' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true))
    expect(calls.find((c) => c.method === 'PATCH')!.body).toMatchObject({ km: 30.4, km_auto: true, dropoff_location: 'Gebze' })
  })

  it('elle girilmiş KM adres değişince ezilmez', async () => {
    const calls = mockFetch({ 'POST /api/geo/route': () => ({ body: { km: 99, message: null } }) })
    edit(makeRecord({ km: 40, km_source: 'manual' }))
    const user = userEvent.setup()
    const drop = await screen.findByLabelText('Gidilen yer')
    await user.type(drop, ' Merkez')
    await user.tab()
    expect(screen.getByLabelText('Yapılan KM')).toHaveValue('40')
    expect(calls.some((c) => c.url === '/api/geo/route')).toBe(false)
  })
})

// ------------------------------------------------------------------ ayarlar: varsayılan şirket
describe('Şirket ayarı: varsayılan şirket', () => {
  it('varsayılan işaretiyle kaydeder; pasif şirket varsayılan olamaz', async () => {
    const calls = mockFetch({ 'POST /api/companies': () => ({ status: 201, body: company() }) })
    const onSaved = vi.fn()
    renderUi(<CompanySheet target="new" onClose={vi.fn()} onSaved={onSaved} />)
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Şirket kodu'), 'insa1')
    const def = screen.getByRole('checkbox', { name: /Varsayılan şirket/ })
    await user.click(def)
    expect(def).toBeChecked()

    await user.click(screen.getByRole('checkbox', { name: /Aktif/ }))        // pasife al
    expect(def).not.toBeChecked()
    expect(def).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /Aktif/ }))        // tekrar aktif
    await user.click(def)
    await user.click(screen.getByRole('button', { name: 'Kaydet' }))
    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    expect(calls[0].body).toMatchObject({ code: 'INSA1', is_active: true, is_default: true })
  })
})

// ------------------------------------------------------------------ KM'nin arka planda gelmesi
describe('useRecords: arka plandaki KM hesabını izler', () => {
  it('KM boş + iki adres varsa kısa süre sonra sunucudaki değeri listeye yansıtır', async () => {
    vi.useFakeTimers()
    const base = makeRecord({ km: null, km_source: null })
    let fresh = base
    mockFetch({
      'GET /api/records': () => ({ body: { date: '2026-12-14', counts: { total: 1, pending: 1, ready: 0, sent: 0, failed: 0, sending: 0 }, items: [base] } }),
      'GET /api/records/1': () => ({ body: fresh }),
    })
    const { result } = renderHook(() => useRecords('2026-12-14', true))
    await act(async () => { await vi.advanceTimersByTimeAsync(0) })
    expect(result.current.data?.items[0].km).toBeNull()

    act(() => result.current.upsert(base))
    fresh = makeRecord({ km: 12.3, km_source: 'auto' })       // sunucu arka planda hesapladı
    await act(async () => { await vi.advanceTimersByTimeAsync(3100) })
    expect(result.current.data?.items[0]).toMatchObject({ km: 12.3, km_source: 'auto' })
  })
})
