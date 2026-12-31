import type {
  Company, CompanyInput, MailPreview, ParsedSms, Photo, RecordInput, RecordList,
  RouteKm, SendResult, TowRecord,
} from './types'

// ---------------------------------------------------------------- erişim anahtarı
const KEY_STORE = 'dispatch.accessKey'
export const UNAUTHORIZED_EVENT = 'dispatch:unauthorized'

export function getAccessKey(): string {
  try {
    return localStorage.getItem(KEY_STORE) ?? ''
  } catch {
    return ''
  }
}

export function setAccessKey(key: string): void {
  try {
    if (key) localStorage.setItem(KEY_STORE, key)
    else localStorage.removeItem(KEY_STORE)
  } catch {
    /* özel gezinme modu: sessizce geç */
  }
}

function withKey(url: string): string {
  const key = getAccessKey()
  if (!key) return url
  return `${url}${url.includes('?') ? '&' : '?'}key=${encodeURIComponent(key)}`
}

// ---------------------------------------------------------------- hata modeli
export class ApiError extends Error {
  status: number
  code: string
  detail: unknown
  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return 'Beklenmeyen bir hata oluştu.'
}

function toApiError(status: number, body: unknown): ApiError {
  let code = 'error'
  let message = `Beklenmeyen hata (${status}).`
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') {
    message = detail
  } else if (Array.isArray(detail)) {
    const parts = detail
      .map((d) => (d as { msg?: string } | null)?.msg)
      .filter((m): m is string => Boolean(m))
    if (parts.length) message = parts.join('; ')
  } else if (detail && typeof detail === 'object') {
    const d = detail as { code?: string; message?: string }
    code = d.code ?? code
    message = d.message ?? message
  }
  if (status === 401) {
    code = 'unauthorized'
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  return new ApiError(status, code, message, detail)
}

const NETWORK_MSG = 'Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.'

// ---------------------------------------------------------------- istek yardımcıları
async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const key = getAccessKey()
  if (key) headers['X-Access-Key'] = key
  let payload: string | undefined
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let res: Response
  try {
    res = await fetch(path, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, 'network', NETWORK_MSG)
  }
  if (res.status === 204) return undefined as T
  let data: unknown = null
  try {
    data = await res.json()
  } catch {
    /* gövde JSON değil */
  }
  if (!res.ok) throw toApiError(res.status, data)
  return data as T
}

/** Fotoğraf yükleme: fetch yükleme ilerlemesi vermediği için XHR kullanılır. */
function upload<T>(
  method: 'POST' | 'PUT',
  path: string,
  form: FormData,
  onProgress?: (percent: number) => void,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(method, path)
    const key = getAccessKey()
    if (key) xhr.setRequestHeader('X-Access-Key', key)
    xhr.timeout = 180_000
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100))
    }
    xhr.onerror = () =>
      reject(new ApiError(0, 'network', 'Yükleme sırasında bağlantı koptu. Tekrar deneyin.'))
    xhr.ontimeout = () =>
      reject(new ApiError(0, 'timeout', 'Yükleme çok uzun sürdü. Bağlantınızı kontrol edip tekrar deneyin.'))
    xhr.onload = () => {
      let data: unknown = null
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        /* JSON değil */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T)
      else reject(toApiError(xhr.status, data))
    }
    xhr.send(form)
  })
}

// ---------------------------------------------------------------- uç noktalar
export const api = {
  health: () => request<{ status: string }>('GET', '/api/health'),

  parseSms: (text: string) => request<ParsedSms>('POST', '/api/sms/parse', { text }),

  listRecords: (day?: string) =>
    request<RecordList>('GET', day ? `/api/records?date=${encodeURIComponent(day)}` : '/api/records'),
  getRecord: (id: number) => request<TowRecord>('GET', `/api/records/${id}`),
  createRecord: (body: RecordInput, force = false) =>
    request<TowRecord>('POST', `/api/records${force ? '?force=true' : ''}`, body),
  patchRecord: (id: number, body: RecordInput) =>
    request<TowRecord>('PATCH', `/api/records/${id}`, body),
  deleteRecord: (id: number) => request<void>('DELETE', `/api/records/${id}`),

  uploadPhotos: (id: number, files: File[], onProgress?: (p: number) => void) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f, f.name))
    return upload<TowRecord>('POST', `/api/records/${id}/photos`, form, onProgress)
  },
  putPhoto: (id: number, position: number, file: File, onProgress?: (p: number) => void) => {
    const form = new FormData()
    form.append('file', file, file.name)
    return upload<TowRecord>('PUT', `/api/records/${id}/photos/${position}`, form, onProgress)
  },
  deletePhoto: (id: number, position: number) =>
    request<TowRecord>('DELETE', `/api/records/${id}/photos/${position}`),

  /** İki adres arası sürüş mesafesi (OpenStreetMap). Hata olursa km=null + açıklama döner, istisna atmaz. */
  routeKm: (pickup: string, dropoff: string) => request<RouteKm>('POST', '/api/geo/route', { pickup, dropoff }),
  recalcKm: (id: number) => request<TowRecord>('POST', `/api/records/${id}/recalculate-km`),

  mailPreview: (id: number) => request<MailPreview>('GET', `/api/records/${id}/mail-preview`),
  send: (id: number) => request<SendResult>('POST', `/api/records/${id}/send`),
  syncExcel: (id: number) => request<SendResult>('POST', `/api/records/${id}/sync-excel`),

  listCompanies: () => request<Company[]>('GET', '/api/companies'),
  createCompany: (b: CompanyInput) => request<Company>('POST', '/api/companies', b),
  updateCompany: (id: number, b: Partial<CompanyInput>) =>
    request<Company>('PATCH', `/api/companies/${id}`, b),
  deleteCompany: (id: number) => request<void>('DELETE', `/api/companies/${id}`),

  rebuildExcel: () => request<{ rows: number; message: string }>('POST', '/api/excel/rebuild'),
}

/** <img src> başlık gönderemediği için anahtar sorguda taşınır; ?v= değişen fotoğrafta önbelleği kırar. */
export const photoSrc = (p: Photo): string => withKey(`${p.url}?v=${p.size_bytes}`)
export const excelDownloadUrl = (): string => withKey('/api/excel/download')
