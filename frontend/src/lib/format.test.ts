import { describe, expect, it } from 'vitest'
import {
  formatBytes, formatDateTime, formatKm, formatPlate, isValidPlate, parseKm, parseUtc, shiftDay, todayStr,
} from './format'

describe('plaka', () => {
  it('biçimlendirir', () => {
    expect(formatPlate('34abc123')).toBe('34 ABC 123')
    expect(formatPlate(' 06-ab-1234 ')).toBe('06 AB 1234')
    expect(formatPlate('81 a 1234')).toBe('81 A 1234')
  })
  it('geçersizi bozmadan büyük harfe çevirir', () => {
    expect(formatPlate('99 abc 123')).toBe('99 ABC 123')
    expect(formatPlate('34 abcd 12')).toBe('34 ABCD 12')
  })
  it('doğrular', () => {
    expect(isValidPlate('34 ABC 123')).toBe(true)
    expect(isValidPlate('34 ABC 1234')).toBe(false)
    expect(isValidPlate('99 ABC 123')).toBe(false)
  })
})

describe('km', () => {
  it('virgül ve boş değerleri işler', () => {
    expect(parseKm('12,5')).toBe(12.5)
    expect(parseKm('  ')).toBeNull()
    expect(parseKm('abc')).toBeUndefined()
    expect(parseKm('-3')).toBeUndefined()
    expect(parseKm('6000')).toBeUndefined()
    expect(formatKm(12.5)).toBe('12,5')
    expect(formatKm(null)).toBe('')
  })
})

describe('tarih', () => {
  it('gün kaydırır ve bugünü üretir', () => {
    expect(shiftDay('2026-12-31', 1)).toBe('2027-01-01')
    expect(shiftDay('2026-03-01', -1)).toBe('2026-02-28')
    expect(todayStr()).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })
  it("naive UTC'yi Türkiye saatine çevirir", () => {
    expect(parseUtc('2026-12-14T12:32:00').toISOString()).toBe('2026-12-14T12:32:00.000Z')
    expect(formatDateTime('2026-12-14T12:32:00.123456')).toBe('14.12.2026 15:32')
    expect(formatDateTime('2026-12-14T21:30:00')).toBe('15.12.2026 00:30')
  })
  it('bayt biçimi', () => {
    expect(formatBytes(900)).toBe('900 B')
    expect(formatBytes(2048)).toBe('2 KB')
    expect(formatBytes(2.5 * 1024 * 1024)).toBe('2,5 MB')
  })
})
