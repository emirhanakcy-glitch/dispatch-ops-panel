import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { company, makeRecord, mockFetch, renderUi } from '../test/utils'
import { NewRecordPage, stripText } from './NewRecordPage'

afterEach(() => vi.unstubAllGlobals())

const PARSED = {
  company_code: 'INSA1', service_number: null, plate: '34 ABC 123', pickup_location: 'Kadıköy', dropoff_location: null,
  method: 'fallback', ai_error: null, missing_fields: ['service_number', 'dropoff_location'],
}

type Route = () => { status?: number; body?: unknown }

function setup(extra: Record<string, Route> = {}, props: { defaultCompanyCode?: string; parsed?: unknown } = {}) {
  const calls = mockFetch({ 'POST /api/sms/parse': () => ({ body: props.parsed ?? PARSED }), ...extra })
  const onCreated = vi.fn()
  const onOpenExisting = vi.fn()
  renderUi(
    <NewRecordPage
      companies={[company(), company({ id: 2, code: 'INSB', name: 'Insurer B', is_default: false })]}
      defaultCompanyCode={props.defaultCompanyCode ?? ''}
      onCreated={onCreated}
      onOpenExisting={onOpenExisting}
      onGoSettings={vi.fn()}
    />,
  )
  return { calls, onCreated, onOpenExisting }
}

describe('Yeni kayıt (SMS)', () => {
  it('SMS ayrıştırır, alanları doldurur, bulunamayanı işaretler', async () => {
    const user = userEvent.setup()
    setup()
    await user.type(screen.getByLabelText('Sigortadan gelen SMS'), 'INSA1 34ABC123 Kadıköy')
    await user.click(screen.getByRole('button', { name: /Ayrıştır/ }))

    await waitFor(() => expect(screen.getByLabelText('Araç plakası')).toHaveValue('34 ABC 123'))
    expect(screen.getByLabelText('Şirket kodu')).toHaveValue('INSA1')
    expect(screen.getByLabelText('Alındığı yer')).toHaveValue('Kadıköy')
    expect(screen.getByLabelText('Gidilen yer')).toHaveValue('')
    expect(screen.getByTestId('sms-strip')).toHaveTextContent('SMS okundu (kural tabanlı), 2 alan boş')
    expect(screen.getAllByText(/SMS'te bulunamadı/)).toHaveLength(2) // hizmet no + gidilen yer
  })

  it('düzenlenen alanlar + KM ile kaydı oluşturur', async () => {
    const user = userEvent.setup()
    const { calls, onCreated } = setup({ 'POST /api/records': () => ({ status: 201, body: makeRecord({ id: 9 }) }) })
    await user.type(screen.getByLabelText('Sigortadan gelen SMS'), 'sms')
    await user.click(screen.getByRole('button', { name: /Ayrıştır/ }))
    await waitFor(() => expect(screen.getByLabelText('Araç plakası')).toHaveValue('34 ABC 123'))

    await user.type(screen.getByLabelText('Gidilen yer'), 'Pendik')
    await user.type(screen.getByLabelText('Yapılan KM'), '14,5')
    await user.click(screen.getByRole('button', { name: 'Kaydı oluştur' }))

    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ id: 9 })))
    const post = calls.find((c) => c.url === '/api/records')!
    expect(post.body).toMatchObject({
      company_code: 'INSA1', plate: '34 ABC 123', pickup_location: 'Kadıköy', dropoff_location: 'Pendik', km: 14.5, raw_sms: 'sms',
    })
    expect(screen.getByLabelText('Araç plakası')).toHaveValue('') // form temizlendi
  })

  it('plaka yokken kaydet kapalı; aynı plaka uyarısında mevcut kaydı açar', async () => {
    const user = userEvent.setup()
    const { onOpenExisting } = setup({
      'POST /api/records': () => ({
        status: 409,
        body: { detail: { code: 'duplicate', message: '34 ABC 123 plakası için bugün zaten bir kayıt var.', record_id: 7 } },
      }),
    })
    expect(screen.getByRole('button', { name: 'Kaydı oluştur' })).toBeDisabled()

    await user.type(screen.getByLabelText('Araç plakası'), '34abc123')
    await user.click(screen.getByRole('button', { name: 'Kaydı oluştur' }))
    expect(await screen.findByText('Bu iş bugün zaten kayıtlı')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Mevcut kaydı aç' }))
    expect(onOpenExisting).toHaveBeenCalledWith(7)
  })

  it('tanımsız şirket kodunu uyarır', async () => {
    const user = userEvent.setup()
    setup()
    await user.type(screen.getByLabelText('Şirket kodu'), 'zzz')
    expect(screen.getByText(/“ZZZ” Ayarlar'da tanımlı değil/)).toBeInTheDocument()
  })
})


// ------------------------------------------------------------- Adım 4
const FULL = {
  company_code: null, service_number: '4521987', plate: '34 ABC 123', pickup_location: 'Kadıköy',
  dropoff_location: 'Pendik', method: 'fallback', ai_error: null, missing_fields: ['company_code'],
}

async function pasteAndParse(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Sigortadan gelen SMS'), 'sms')
  await user.click(screen.getByRole('button', { name: /Ayrıştır/ }))
}

describe('Hizmet numarası, varsayılan şirket ve otomatik KM', () => {
  it('SMS\'ten gelen hizmet numarasını doldurur ve kayda gönderir', async () => {
    const user = userEvent.setup()
    const { calls } = setup(
      { 'POST /api/geo/route': () => ({ body: { km: null, message: 'x' } }), 'POST /api/records': () => ({ status: 201, body: makeRecord() }) },
      { parsed: FULL },
    )
    await pasteAndParse(user)
    await waitFor(() => expect(screen.getByLabelText('Hizmet numarası')).toHaveValue('4521987'))
    await user.click(screen.getByRole('button', { name: 'Kaydı oluştur' }))
    await waitFor(() => expect(calls.find((c) => c.url === '/api/records')).toBeTruthy())
    expect(calls.find((c) => c.url === '/api/records')!.body).toMatchObject({ service_number: '4521987' })
  })

  it('varsayılan şirket otomatik dolar; değiştirilebilir; boşaltılınca geri yazılmaz; SMS kodu ezer', async () => {
    const user = userEvent.setup()
    setup({ 'POST /api/geo/route': () => ({ body: { km: null, message: null } }) }, { defaultCompanyCode: 'INSA1', parsed: FULL })
    const field = screen.getByLabelText('Şirket kodu')
    await waitFor(() => expect(field).toHaveValue('INSA1'))
    await user.click(screen.getByRole('button', { name: 'INSB' }))            // seçim değiştirilebilir
    expect(field).toHaveValue('INSB')
    await user.clear(field)
    expect(field).toHaveValue('')                                              // kullanıcı bilerek boşalttı: geri yazılmaz
  })

  it('SMS\'te şirket kodu yoksa varsayılan korunur; "bulunamadı" uyarısı çıkmaz', async () => {
    const user = userEvent.setup()
    setup({ 'POST /api/geo/route': () => ({ body: { km: null, message: null } }) }, { defaultCompanyCode: 'INSA1', parsed: FULL })
    await pasteAndParse(user)
    await waitFor(() => expect(screen.getByLabelText('Araç plakası')).toHaveValue('34 ABC 123'))
    expect(screen.getByLabelText('Şirket kodu')).toHaveValue('INSA1')
    expect(screen.queryByText(/SMS'te bulunamadı/)).not.toBeInTheDocument()
  })

  it('iki adres varsa KM otomatik hesaplanır, etiketlenir ve km_auto ile kaydedilir', async () => {
    const user = userEvent.setup()
    const { calls } = setup(
      { 'POST /api/geo/route': () => ({ body: { km: 12.3, message: null } }), 'POST /api/records': () => ({ status: 201, body: makeRecord() }) },
      { parsed: FULL },
    )
    await pasteAndParse(user)
    await waitFor(() => expect(screen.getByLabelText('Yapılan KM')).toHaveValue('12,3'))
    expect(screen.getByText(/otomatik hesaplandı/i)).toBeInTheDocument()
    expect(calls.find((c) => c.url === '/api/geo/route')!.body).toEqual({ pickup: 'Kadıköy', dropoff: 'Pendik' })

    await user.click(screen.getByRole('button', { name: 'Kaydı oluştur' }))
    await waitFor(() => expect(calls.find((c) => c.url === '/api/records')).toBeTruthy())
    expect(calls.find((c) => c.url === '/api/records')!.body).toMatchObject({ km: 12.3, km_auto: true })
  })

  it('kullanıcı KM yazarsa otomatik değer eklenmez; yazdığı "elle" kaydolur', async () => {
    const user = userEvent.setup()
    const { calls } = setup(
      { 'POST /api/geo/route': () => ({ body: { km: 12.3, message: null } }), 'POST /api/records': () => ({ status: 201, body: makeRecord() }) },
      { parsed: FULL },
    )
    await user.type(screen.getByLabelText('Yapılan KM'), '40')
    await pasteAndParse(user)
    await waitFor(() => expect(screen.getByLabelText('Araç plakası')).toHaveValue('34 ABC 123'))
    expect(screen.getByLabelText('Yapılan KM')).toHaveValue('40')
    expect(calls.some((c) => c.url === '/api/geo/route')).toBe(false)
    await user.click(screen.getByRole('button', { name: 'Kaydı oluştur' }))
    await waitFor(() => expect(calls.find((c) => c.url === '/api/records')).toBeTruthy())
    expect(calls.find((c) => c.url === '/api/records')!.body).toMatchObject({ km: 40, km_auto: false })
  })

  it('harita servisi cevap vermezse hata göstermez, KM boş ve elle girilebilir kalır', async () => {
    const user = userEvent.setup()
    setup({ 'POST /api/geo/route': () => ({ status: 500, body: { detail: 'çöktü' } }) }, { parsed: FULL })
    await pasteAndParse(user)
    await waitFor(() => expect(screen.getByLabelText('Araç plakası')).toHaveValue('34 ABC 123'))
    await waitFor(() => expect(screen.queryByText(/hesaplanıyor/)).not.toBeInTheDocument())
    const km = screen.getByLabelText('Yapılan KM')
    expect(km).toHaveValue('')
    expect(km).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    await user.type(km, '15')
    expect(km).toHaveValue('15')
  })

  it('"KM\'yi adreslerden hesapla" düğmesi çalışır; bulunamazsa nedenini söyler', async () => {
    const user = userEvent.setup()
    let km: number | null = null
    setup({ 'POST /api/geo/route': () => ({ body: { km, message: 'Varış adresi haritada bulunamadı.' } }) }, { parsed: FULL })
    await pasteAndParse(user)
    const btn = await screen.findByRole('button', { name: /KM’yi adreslerden hesapla/ })
    await user.click(btn)
    expect(await screen.findByText('Varış adresi haritada bulunamadı.')).toBeInTheDocument()
    km = 7.5
    await user.click(screen.getByRole('button', { name: /KM’yi adreslerden hesapla/ }))
    await waitFor(() => expect(screen.getByLabelText('Yapılan KM')).toHaveValue('7,5'))
  })
})


// ------------------------------------------------------------- kompakt durum şeridi
describe('SMS ayrıştırma durum şeridi', () => {
  it('büyük yeşil tik bloğu yok; tek satırlık, taşmayan kompakt şerit var', async () => {
    const user = userEvent.setup()
    setup()
    await pasteAndParse(user)
    const strip = await screen.findByTestId('sms-strip')
    expect(strip.tagName).toBe('P')                                  // tek satırlık metin
    expect(strip.className).not.toMatch(/border-go|bg-go-soft|border-2|py-2\.5/)   // eski büyük blok sınıfları yok
    expect(strip.className).toContain('max-w-full')
    const text = strip.querySelector('span') as HTMLElement
    expect(text.className).toMatch(/truncate/)                       // uzun metin kesilir, satır kırılmaz
    expect(text.className).toMatch(/min-w-0/)
    expect(text.textContent).not.toMatch(/\n/)
    expect(screen.queryByText(/Alanları kontrol edin/)).not.toBeInTheDocument()
  })

  it('boş alan sayısı doldurdukça azalır, hepsi dolunca kaybolur', async () => {
    const user = userEvent.setup()
    setup()
    await pasteAndParse(user)
    expect(await screen.findByTestId('sms-strip')).toHaveTextContent('2 alan boş')
    await user.type(screen.getByLabelText('Gidilen yer'), 'Pendik')
    expect(screen.getByTestId('sms-strip')).toHaveTextContent('1 alan boş')
    await user.type(screen.getByLabelText('Hizmet numarası'), '4521987')
    expect(screen.getByTestId('sms-strip')).toHaveTextContent('SMS okundu (kural tabanlı)')
    expect(screen.getByTestId('sms-strip')).not.toHaveTextContent('alan boş')
  })

  it('SMS\'ten hiçbir şey çıkmazsa uyarı tonunda tek satır gösterir', async () => {
    const user = userEvent.setup()
    setup({}, { parsed: {
      company_code: null, service_number: null, plate: null, pickup_location: null, dropoff_location: null,
      method: 'none', ai_error: null, missing_fields: ['company_code', 'service_number', 'plate', 'pickup_location', 'dropoff_location'],
    } })
    await pasteAndParse(user)
    const strip = await screen.findByTestId('sms-strip')
    expect(strip).toHaveTextContent('SMS’ten bilgi çıkmadı, elle doldurun')
    expect(strip).not.toHaveTextContent('alan boş')
    expect(strip.className).toContain('bg-warn-soft')
  })

  it('metin üreticisi: yöntemlere göre kısa metinler', () => {
    expect(stripText('ai', 0)).toBe('SMS okundu (yapay zekâ)')
    expect(stripText('ai+fallback', 1)).toBe('SMS okundu (yapay zekâ + kurallar), 1 alan boş')
    expect(stripText('fallback', 3)).toBe('SMS okundu (kural tabanlı), 3 alan boş')
    expect(stripText('none', 5)).toBe('SMS’ten bilgi çıkmadı, elle doldurun')
    for (const m of ['ai', 'ai+fallback', 'fallback', 'none'] as const) expect(stripText(m, 5).length).toBeLessThan(48)
  })
})
