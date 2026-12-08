import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseRules } from './helpers/cssRegels'
import { contrast } from './helpers/pageRun'

// Contrast, beweging en tikvlakken van de verbruiksmeter en zijn melding (#1463), uit styles.css, in het lichte en
// het donkere thema (WCAG 2.2 AA: 4,5:1 voor tekst, 3:1 voor de balk en zijn rand).
const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const rules = parseRules(css)

function tokens(selector, media = null) {
  const rule = rules.find(r => r.selectors.includes(selector) && r.media === media)
  return Object.fromEntries([...rule.body.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, k, v]) => [k, v.trim()]))
}
const root = tokens(':root')
const donkerTokens = tokens('html.dark')
const systeemDonker = tokens('html:not(.dark):not(.light)', '@media (prefers-color-scheme: dark)')

// De waarde van een token in een thema; var() wordt opgezocht in hetzelfde thema, dan in :root.
function waarde(naam, thema) {
  const v = thema[naam] ?? root[naam]
  const verwijzing = /^var\((--[\w-]+)\)$/.exec(v)
  return verwijzing ? waarde(verwijzing[1], thema) : v
}
const licht = naam => waarde(naam, {})
const donker = naam => waarde(naam, donkerTokens)

// Een rgba-achtergrond over het vlak eronder, als #RRGGBB.
function over(rgba, onder) {
  const [r, g, b, a] = rgba.match(/[\d.]+/g).map(Number)
  const ond = [1, 3, 5].map(i => parseInt(onder.slice(i, i + 2), 16))
  return '#' + [r, g, b].map((c, i) => Math.round(c * a + ond[i] * (1 - a)).toString(16).padStart(2, '0')).join('')
}
const decl = (selector, prop, media = null) => {
  const rule = rules.find(r => r.selectors.includes(selector) && r.media === media)
  return new RegExp(`(?:^|[;\\s])${prop}:\\s*([^;]+)`).exec(rule?.body ?? '')?.[1].trim()
}

describe('kleuren van de verbruiksmeter (#1463)', () => {
  const vullingen = ['--verbruik-vulling', '--verbruik-bijna', '--verbruik-op']

  it('heeft dezelfde donkere tokens voor html.dark en het systeemthema', () => {
    for (const naam of vullingen) expect(systeemDonker[naam], naam).toBe(donkerTokens[naam])
  })

  it('vult de balk standaard in Npuls Zwart', () => {
    expect(root['--verbruik-vulling']).toBe('var(--npuls-zwart)')
  })

  it.each(vullingen)('%s haalt 3:1 tegen de balk en het invoerkader, licht en donker', naam => {
    for (const vlak of ['--gray-100', '--white']) {
      expect(contrast(licht(naam), licht(vlak)), `licht ${naam} op ${vlak}`).toBeGreaterThanOrEqual(3)
      expect(contrast(donker(naam), donker(vlak)), `donker ${naam} op ${vlak}`).toBeGreaterThanOrEqual(3)
    }
  })

  it('heeft een rand die 3:1 haalt tegen het invoerkader', () => {
    expect(decl('.verbruik-balk', 'border')).toContain('var(--gray-500)')
    expect(contrast(licht('--gray-500'), licht('--white'))).toBeGreaterThanOrEqual(3)
    expect(contrast(donker('--gray-500'), donker('--white'))).toBeGreaterThanOrEqual(3)
  })

  it('houdt het percentage als tekst op 4,5:1; bij hover wordt de gewone tekst donker', () => {
    expect(contrast(licht('--muted-text'), licht('--white'))).toBeGreaterThanOrEqual(4.5)
    expect(contrast(donker('--muted-text'), donker('--white'))).toBeGreaterThanOrEqual(4.5)
    expect(decl('.usage-meter-knop:hover', 'color')).toBe('var(--gray-900)')
    expect(contrast(licht('--gray-900'), licht('--gray-100'))).toBeGreaterThanOrEqual(4.5)
    expect(contrast(donker('--gray-900'), donker('--gray-100'))).toBeGreaterThanOrEqual(4.5)
  })

  it('houdt amber en rood als tekst op 4,5:1, ook op de hover-achtergrond', () => {
    for (const naam of ['--verbruik-bijna', '--verbruik-op']) {
      for (const vlak of ['--white', '--gray-100']) {
        expect(contrast(licht(naam), licht(vlak)), `licht ${naam} op ${vlak}`).toBeGreaterThanOrEqual(4.5)
        expect(contrast(donker(naam), donker(vlak)), `donker ${naam} op ${vlak}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })
})

describe('kleuren van de melding (#1463)', () => {
  const banner = (selector, media = null) => ({ tekst: decl(selector, 'color', media), vlak: decl(selector, 'background', media) })

  it.each(['--warn', '--full'])('context-limit-banner%s haalt 4,5:1 in beide thema\'s', soort => {
    const l = banner(`.context-limit-banner${soort}`)
    expect(contrast(l.tekst, l.vlak)).toBeGreaterThanOrEqual(4.5)
    const d = banner(`html.dark .context-limit-banner${soort}`)
    expect(contrast(d.tekst, over(d.vlak, donker('--white')))).toBeGreaterThanOrEqual(4.5)
  })

  it('tekent het icoon in de kleur van de tekst', () => {
    expect(decl('.verbruik-melding svg', 'width')).toBe('16px')
  })
})

describe('beweging en tikvlakken (#1463)', () => {
  it('schuift de vulling niet bij prefers-reduced-motion', () => {
    expect(decl('.verbruik-vulling', 'transition')).toMatch(/width/)
    expect(decl('.verbruik-vulling', 'transition', '@media (prefers-reduced-motion: reduce)')).toBe('none')
  })

  it('geeft de knop van de meter 24 px, en 44 px op een aanraakscherm', () => {
    expect(decl('.usage-meter-knop', 'min-height')).toBe('var(--tap-min-aa)')
    expect(decl('.usage-meter-knop', 'min-height', '@media (pointer: coarse), (max-width: 1024px)')).toBe('var(--tap-min)')
  })

  it('geeft het menu-item Verbruik op een telefoon 44 px', () => {
    const regel = rules.find(r => r.selectors.includes('.navbar-menu-item') && /min-height:\s*var\(--tap-min\)/.test(r.body))
    expect(regel).toBeDefined()
  })
})
