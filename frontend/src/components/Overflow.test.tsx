import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeRecord, renderUi } from '../test/utils'
import { PlateBadge } from './PlateBadge'
import { RecordCard } from './RecordCard'
import { StatusBadge } from './StatusBadge'

/**
 * jsdom'da yerleşim (layout) hesaplanmadığı için taşmayı önleyen CSS sınıfları doğrulanır.
 * Gerçek ekran kontrolü README'deki "elle kontrol listesi"ndedir.
 */
describe('rozet ve kart taşma koruması', () => {
  it('plaka rozeti kapsayıcıyı aşmaz: sınırlı genişlik, TR bandı küçülmez, plaka metni kesilir', () => {
    renderUi(<PlateBadge plate="34 ABC 1234" size="lg" />)
    const badge = screen.getByRole('img', { name: /Plaka/ })
    expect(badge.className).toMatch(/max-w-full/)
    expect(badge.className).toMatch(/overflow-hidden/)
    const [band, text] = Array.from(badge.children) as HTMLElement[]
    expect(band.className).toMatch(/shrink-0/)
    expect(text.className).toMatch(/truncate/)
    expect(text.className).toMatch(/min-w-0/)
    expect(text.className).toMatch(/min-\[360px\]:text-4xl/)          // en dar ekranlarda daha küçük punto
  })

  it.each(['pending', 'sending', 'mail_sent', 'mail_failed'] as const)('durum/kilit rozeti (%s) uzun etikette kesilir', (status) => {
    const label = 'Çok uzun bir durum etiketi bu rozetin taşmasına sebep olmamalıdır'
    renderUi(<StatusBadge status={status} label={label} />)
    const badge = screen.getByTitle(label)
    expect(badge.className).toMatch(/max-w-full/)
    expect(badge.className).toMatch(/min-w-0/)
    const text = badge.lastElementChild as HTMLElement
    expect(text.className).toMatch(/truncate/)
    expect(text.className).toMatch(/whitespace-nowrap/)
    badge.querySelectorAll('svg').forEach((s) => expect(s.getAttribute('class')).toMatch(/shrink-0/))   // simge ezilmez
  })

  it('kart: kapsayıcı sınırlı, başlık satırı sarılır, uzun metinler satır kırar', () => {
    const long = 'U'.repeat(80)
    const rec = makeRecord({
      status: 'mail_failed', status_label: 'Mail Hatası', company_name: long, service_number: long,
      pickup_location: long, dropoff_location: long, mail_error: long, is_locked: false,
    })
    const { container } = renderUi(
      <RecordCard record={rec} expanded onToggle={() => {}} onUpdate={() => {}} onOpenMail={() => {}} onEdit={() => {}} />,
    )
    const article = container.querySelector('article') as HTMLElement
    expect(article.className).toMatch(/max-w-full/)
    expect(article.className).toMatch(/overflow-hidden/)
    expect((article.querySelector('button > div') as HTMLElement).className).toMatch(/flex-wrap/)
    for (const el of screen.getAllByText(long)) {
      const cls = `${el.className} ${el.parentElement?.className ?? ''}`
      expect(cls).toMatch(/break-(words|all)|truncate/)
    }
  })

  it('genel güvenlik ağı: sayfa yatay taşmaz (overflow-x: clip)', () => {
    const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf-8')
    expect(css).toMatch(/html\s*{[^}]*overflow-x:\s*clip/)
    expect(css).toMatch(/body\s*{[^}]*overflow-x:\s*clip/)
  })
})
