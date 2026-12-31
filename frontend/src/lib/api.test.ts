import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, photoSrc, setAccessKey, UNAUTHORIZED_EVENT } from './api'
import { mockFetch } from '../test/utils'

afterEach(() => {
  setAccessKey('')
  vi.unstubAllGlobals()
})

describe('api istemcisi', () => {
  it('{code,message} hatalarını ApiError yapar', async () => {
    mockFetch({
      'POST /api/records/1/send': () => ({ status: 409, body: { detail: { code: 'locked', message: 'Kilitli.' } } }),
    })
    await expect(api.send(1)).rejects.toMatchObject({ status: 409, code: 'locked', message: 'Kilitli.' })
  })

  it('FastAPI doğrulama dizisini ve düz metni okur', async () => {
    mockFetch({
      'GET /api/records/1': () => ({ status: 422, body: { detail: [{ msg: 'alan gerekli' }, { msg: 'ikinci' }] } }),
      'GET /api/records/2': () => ({ status: 400, body: { detail: 'düz hata' } }),
    })
    await expect(api.getRecord(1)).rejects.toThrow('alan gerekli; ikinci')
    await expect(api.getRecord(2)).rejects.toThrow('düz hata')
  })

  it('ağ hatasını Türkçe mesaja çevirir', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    const err = await api.listCompanies().catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('network')
    expect(err.message).toMatch(/Sunucuya ulaşılamadı/)
  })

  it('401 olayını yayınlar ve anahtarı başlığa koyar', async () => {
    const heard = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, heard)
    setAccessKey('pin-1')
    const calls = mockFetch({
      'GET /api/companies': () => ({ status: 401, body: { detail: { code: 'unauthorized', message: 'Geçersiz' } } }),
    })
    await expect(api.listCompanies()).rejects.toMatchObject({ code: 'unauthorized' })
    expect(heard).toHaveBeenCalledOnce()
    expect(calls[0].url).toBe('/api/companies')
    const init = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][1] as RequestInit
    expect((init.headers as Record<string, string>)['X-Access-Key']).toBe('pin-1')
    window.removeEventListener(UNAUTHORIZED_EVENT, heard)
  })

  it('fotoğraf adresine anahtar ve sürüm ekler', () => {
    const p = { id: 5, position: 1, url: '/api/photos/5', size_bytes: 321, width: 1, height: 1 }
    expect(photoSrc(p)).toBe('/api/photos/5?v=321')
    setAccessKey('a b')
    expect(photoSrc(p)).toBe('/api/photos/5?v=321&key=a%20b')
  })

  it('204 yanıtında boş döner', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(api.deleteCompany(3)).resolves.toBeUndefined()
  })
})
