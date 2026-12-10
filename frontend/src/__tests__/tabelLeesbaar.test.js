// #1514: de cellen van een tabel in een antwoord hadden geen padding; "Jaar" en "Studenten" plakten aan elkaar.
// #1515: een tabel breder dan een telefoon gaf geen teken dat er rechts nog kolommen lagen.
// De regels in styles.css; de maat in de browser staat in build.md (Playwright op 390x844).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

// De declaraties van de regel met precies deze selector (buiten @media), of null.
function regel(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const m = new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`).exec(css)
  return m ? m[1] : null
}

const px = waarde => Number.parseFloat(waarde)

describe('een tabel in een antwoord (#1514)', () => {
  const cel = regel('.message-bubble .tabel-scroll :is(th, td)')

  it('heeft ruimte in elke cel: minstens 4 px boven en onder, 12 px links en rechts', () => {
    expect(cel).not.toBeNull()
    const [boven, rechts = boven, onder = boven, links = rechts] = /padding:\s*([^;]+);/.exec(cel)[1].trim().split(/\s+/).map(px)
    expect(Math.min(boven, onder)).toBeGreaterThanOrEqual(4)
    expect(Math.min(links, rechts)).toBeGreaterThanOrEqual(12)
  })

  it('heeft een scheidingslijn onder elke rij', () => {
    expect(cel).toMatch(/border-bottom:\s*1px solid var\(--gray-200\)/)
  })

  it('laat de waardentabel en de dashboardprint zoals ze waren', () => {
    expect(regel('.figuur-tabel :is(th, td)')).toMatch(/padding:\s*4px 16px 4px 0;/)
    // In een antwoord wint de nieuwe regel op specificiteit; de waardentabel krijgt haar eigen maat terug.
    expect(regel('.message-bubble .tabel-scroll .figuur-tabel :is(th, td)')).toMatch(/padding:\s*4px 16px 4px 0;/)
    expect(regel('.message-bubble .tabel-scroll .figuur-tabel :is(th, td):last-child')).toMatch(/padding-right:\s*0;/)
    expect(css).toMatch(/\.dashboard-content \.tabel-scroll :is\(th, td\) \{ white-space: normal !important; padding: 3px 4px !important; \}/)
  })
})

describe('een brede tabel in een antwoord (#1515)', () => {
  const box = regel('.message-bubble-assistant .tabel-scroll')

  it('toont een schaduw aan de rechterrand die aan de box vastzit, afgedekt door een laag die met de inhoud meeschuift', () => {
    expect(box).not.toBeNull()
    // De afdekking rechts schuift mee (local): aan het eind van de tabel en zonder overloop dekt zij de schaduw af.
    expect(box).toContain('linear-gradient(to left, var(--tabel-grond) 30%, transparent) right center / 24px 100% no-repeat local')
    // De schaduw rechts zit aan de box vast (scroll): zichtbaar zolang er rechts nog kolommen liggen.
    expect(box).toContain('radial-gradient(farthest-side at 100% 50%, var(--tabel-schaduw), transparent) right center / 10px 100% no-repeat scroll')
  })

  it('dekt af met de kleur van de grond onder het antwoord', () => {
    expect(box).toMatch(/--tabel-grond:\s*var\(--gray-50\)/)
    expect(regel('.chat-main')).toMatch(/background:\s*var\(--gray-50\)/)
  })
})
