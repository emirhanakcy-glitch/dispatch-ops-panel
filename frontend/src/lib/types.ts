// Backend (FastAPI) şemalarıyla birebir eşleşir: backend/app/schemas.py

export type RecordStatus = 'pending' | 'sending' | 'mail_sent' | 'mail_failed'

/** 'auto': adreslerden hesaplandı | 'manual': elle girildi | null: boş/eski kayıt */
export type KmSource = 'auto' | 'manual' | null

export interface Photo {
  id: number
  position: number
  url: string
  size_bytes: number
  width: number | null
  height: number | null
}

export interface TowRecord {
  id: number
  record_date: string
  company_code: string | null
  company_name: string | null
  service_number: string | null
  plate: string | null
  pickup_location: string | null
  dropoff_location: string | null
  km: number | null
  km_source: KmSource
  status: RecordStatus
  status_label: string
  is_locked: boolean
  can_send: boolean
  missing: string[]
  photos: Photo[]
  photo_count: number
  mail_to: string | null
  mail_sent_at: string | null
  mail_error: string | null
  excel_synced: boolean
  source: string
  created_at: string
}

export interface Counts {
  total: number
  pending: number
  ready: number
  sent: number
  failed: number
  sending: number
}

export interface RecordList {
  date: string
  counts: Counts
  items: TowRecord[]
}

export type ParseMethod = 'ai' | 'ai+fallback' | 'fallback' | 'none'

export interface ParsedSms {
  company_code: string | null
  service_number: string | null
  plate: string | null
  pickup_location: string | null
  dropoff_location: string | null
  method: ParseMethod
  ai_error: string | null
  missing_fields: string[]
}

export interface Company {
  id: number
  code: string
  name: string
  email: string
  recipients: string[]
  is_active: boolean
  is_default: boolean
}

export interface CompanyInput {
  code: string
  name: string
  email: string
  is_active: boolean
  is_default: boolean
}

export interface AttachmentInfo {
  filename: string
  size_bytes: number
}

export interface MailPreview {
  to: string[]
  subject: string | null
  body: string | null
  attachments: AttachmentInfo[]
  missing: string[]
  can_send: boolean
}

export interface SendResult {
  record: TowRecord
  excel_synced: boolean
  excel_error: string | null
  message: string
}

export interface RecordInput {
  company_code?: string | null
  service_number?: string | null
  plate?: string | null
  pickup_location?: string | null
  dropoff_location?: string | null
  km?: number | null
  /** KM adresten otomatik hesaplandıysa true (sunucuda km_source='auto' olur) */
  km_auto?: boolean
  raw_sms?: string | null
}

export interface RouteKm {
  km: number | null
  message: string | null
}
