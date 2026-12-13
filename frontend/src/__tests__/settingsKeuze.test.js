// Contrast van de keuzeknoppen in Instellingen (#1638), de focusring in de eigen vraag (#1640) en de lichte tekst op
// de hero (#1642). jsdom rekent geen cascade; deze tests lezen de regels en tokens uit styles.css en rekenen de
// verhoudingen na (WCAG: tekst 4,5:1, rand en focusring 3:1).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const SRC = join(__dirname, '..')
const ruw = readFileSync(join(SRC, 'styles.css'), 'utf8')
const css = ruw.replace(/\/\*[\s\S]*?\*\//g, '')
const modal = readFileSync(join(SRC, 'components', 'SettingsModal.jsx'), 'utf8')
const home = readFileSync(join(SRC, 'pages', 'HomePage.jsx'), 'utf8')

const blok = kop => css.slice(css.indexOf(kop)).match(/\{([^}]*)\}/)[1]
const LICHT = blok(':root {')
const DONKER = blok('html.dark {')
const TERUGVAL = blok('html:not(.dark):not(.light) {')

// De waarde van een token in een thema: de donkere blokken zetten maar een deel, de rest komt uit :root.
function token(naam, thema) {
  for (const tokens of thema === 'licht' ? [LICHT] : [DONKER, LICHT]) {
    const m = tokens.match(new RegExp(`${naam}:\\s*([^;]+);`))
    if (!m) continue
    const waarde = m[1].trim()
    const ref = waarde.match(/^var\((--[\w-]+)\)$/)
    return ref ? token(ref[1], thema) : waarde
  }
  throw new Error(`${naam} ontbreekt`)
}
const kleur = (waarde, thema) => {
  const ref = waarde.trim().match(/^var\((--[\w-]+)\)$/)
  return ref ? token(ref[1], thema) : waarde.trim()
}

const luminantie = hex => {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const verhouding = (a, b) => {
  const [licht, donker] = [luminantie(a), luminantie(b)].sort((x, y) => y - x)
  return (licht + 0.05) / (donker + 0.05)
}

// De declaraties van een regel met precies deze kiezer, in het hele bestand (ook binnen een media-blok).
function regel(kiezer) {
  const r = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].find(([, k]) => k.split(',').map(s => s.trim()).includes(kiezer))
  return r?.[2]
}
const eigenschap = (body, naam) => body?.match(new RegExp(`(?:^|[;\\s])${naam}:\\s*([^;]+);?`))?.[1].trim()

describe('keuzeknoppen in Instellingen (#1638)', () => {
  const basis = regel('.settings-keuze')
  const gekozen = regel('.settings-keuze[aria-pressed="true"]')
  const randVan = body => eigenschap(body, 'border-color') ?? eigenschap(body, 'border').match(/var\(--[\w-]+\)|#[0-9A-Fa-f]{6}/)[0]

  it('haalt de kleuren uit een klasse, niet uit inline stijlen', () => {
    expect(basis).toBeDefined()
    expect(gekozen).toBeDefined()
    expect(modal.match(/className="settings-keuze"/g)).toHaveLength(3)
    expect(modal).not.toMatch(/\?\s*'var\(--blue-(50|500|700)\)'/)
  })

  it('heeft een eigen donkere regel voor de tekst, ook in de prefers-color-scheme-terugval', () => {
    expect(eigenschap(regel('html.dark .settings-keuze[aria-pressed="true"]'), 'color')).toBe('var(--accent-text)')
    const terugval = ruw.match(/@media \(prefers-color-scheme: dark\) \{\s*html:not\(\.dark\):not\(\.light\) \.settings-keuze\[aria-pressed="true"\] \{([^}]*)\}/)
    expect(eigenschap(terugval?.[1], 'color')).toBe('var(--accent-text)')
    // De terugval zet dezelfde tokens als html.dark.
    expect(TERUGVAL.match(/--accent-text:\s*([^;]+);/)[1]).toBe(token('--accent-text', 'donker'))
  })

  it.each([
    ['licht', () => eigenschap(gekozen, 'color')],
    ['donker', () => eigenschap(regel('html.dark .settings-keuze[aria-pressed="true"]'), 'color')],
  ])('de gekozen tekst haalt 4,5:1 tegen zijn vulling in %s', (thema, tekst) => {
    const vulling = kleur(eigenschap(gekozen, 'background'), thema)
    expect(verhouding(kleur(tekst(), thema), vulling)).toBeGreaterThanOrEqual(4.5)
  })

  it.each(['licht', 'donker'])('de rand van de gekozen knop verschilt 3:1 van een niet-gekozen knop in %s', thema => {
    expect(verhouding(kleur(randVan(gekozen), thema), kleur(randVan(basis), thema))).toBeGreaterThanOrEqual(3)
  })

  it('de oude tekstkleur faalde in donker (de reden van deze regel)', () => {
    expect(verhouding(token('--blue-700', 'donker'), token('--blue-50', 'donker'))).toBeLessThan(4.5)
  })
})

describe('focusring in de eigen vraag (#1640)', () => {
  it.each(['licht', 'donker'])('is wit en haalt 3:1 tegen --blue-600 in %s', thema => {
    const ring = eigenschap(regel('.message.user .message-bubble :focus-visible'), 'outline-color')
    expect(ring).toBe('var(--on-color)')
    expect(eigenschap(regel('.message.user .message-bubble'), 'background')).toBe('var(--blue-600)')
    expect(verhouding(kleur(ring, thema), token('--blue-600', thema))).toBeGreaterThanOrEqual(3)
  })
})

describe('lichte tekst op de hero (#1642)', () => {
  // Wit met alfa a over een achtergrond b: per kanaal a*255 + (1-a)*b.
  const meng = (alfa, hex) => '#' + [1, 3, 5].map(i => Math.round(alfa * 255 + (1 - alfa) * parseInt(hex.slice(i, i + 2), 16))
    .toString(16).padStart(2, '0')).join('')
  const alfa = body => Number(eigenschap(body, 'color').match(/rgba\(255,\s*255,\s*255,\s*([\d.]+)\)/)[1])
  // De lichtste pixel onder "of" en de statlabels, gemeten in Chromium op 1440x900 en 1280x800 (tekst transparant,
  // schermafdruk van het vak): onder "Open onderwijsdata" op 1280x800. Daar haalt .9 wit 5,8:1, .65 maar 3,7:1.
  const LICHTSTE = '#216282'

  it('"of" staat in een klasse, niet inline', () => {
    expect(home).toMatch(/<span className="hero-of">of<\/span>/)
    expect(home).not.toMatch(/rgba\(255,255,255,\.5\)/)
  })

  it.each(['.hero-of', '.hero-stat-label'])('%s haalt 4,5:1 op de lichtste plek eronder', kiezer => {
    expect(verhouding(meng(alfa(regel(kiezer)), LICHTSTE), LICHTSTE)).toBeGreaterThanOrEqual(4.5)
  })

  it('de oude .65 haalde het daar niet', () => {
    expect(verhouding(meng(0.65, LICHTSTE), LICHTSTE)).toBeLessThan(4.5)
  })
})

describe('focusring op de donkere hero en het CTA-blok (#1640)', () => {
  it.each(['.hero :focus-visible', '.cta-section :focus-visible'])('%s is wit', kiezer => {
    expect(eigenschap(regel(kiezer), 'outline-color')).toBe('var(--on-color)')
  })

  it.each(['--blue-900', '--blue-700', '--teal-600'])('wit haalt 3:1 op %s, de kleuren van hun gradient', naam => {
    expect(verhouding('#FFFFFF', token(naam, 'licht'))).toBeGreaterThanOrEqual(3)
  })
})
