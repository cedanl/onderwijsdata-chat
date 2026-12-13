// Lichte vaste kleuren in het donkere thema (#1643), color-scheme (#1646) en het rangnummer van de eigen instelling
// (#1647). jsdom rekent geen cascade; deze tests lezen de regels en tokens uit styles.css en rekenen de verhoudingen na
// (WCAG: tekst 4,5:1, iconen en randen 3:1).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseRules } from './helpers/cssRegels'
import { luminance, contrast } from './helpers/pageRun'

const SRC = join(__dirname, '..')
const css = readFileSync(join(SRC, 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const regels = parseRules(css)
const bron = pad => readFileSync(join(SRC, ...pad.split('/')), 'utf8')
const kpis = bron('components/dashboards/shared/kpis.jsx')
const shell = bron('components/dashboards/shared/shell.jsx')
const peers = bron('components/dashboards/shared/charts-peers.jsx')

const DONKER_MEDIA = '@media (prefers-color-scheme: dark)'
const VARIANTEN = [['html.dark', null], ['html:not(.dark):not(.light)', DONKER_MEDIA]]

const blok = kop => css.slice(css.indexOf(kop)).match(/\{([^}]*)\}/)[1]
const LICHT = blok(':root {')
const DONKER = blok('html.dark {')

// De waarde van een token in een thema: de donkere blokken zetten maar een deel, de rest komt uit :root.
function token(naam, thema) {
  for (const tokens of thema === 'licht' ? [LICHT] : [DONKER, LICHT]) {
    const m = tokens.match(new RegExp(`${naam}:\\s*([^;]+);`))
    if (!m) continue
    const ref = m[1].trim().match(/^var\((--[\w-]+)\)$/)
    return ref ? token(ref[1], thema) : m[1].trim()
  }
  throw new Error(`${naam} ontbreekt`)
}
const kleur = (waarde, thema) => {
  const ref = waarde.trim().match(/^var\((--[\w-]+)\)$/)
  return ref ? token(ref[1], thema) : waarde.trim()
}

// De declaraties van alle regels met precies deze kiezer in dit media-blok, samengevoegd (de laatste wint).
function declaraties(kiezer, media = null) {
  const body = regels.filter(r => r.media === media && r.selectors.includes(kiezer)).map(r => r.body).join(';')
  return naam => [...body.matchAll(new RegExp(`(?:^|[;\\s])${naam}:\\s*([^;]+)`, 'g'))].at(-1)?.[1].trim()
}

describe('icoontegels en kaarten in het donkere thema (#1643)', () => {
  const TEGELS = ['.feature-icon.teal', '.feature-icon.purple', '.benefit-icon', '.kpi-icon--paars', '.kpi-icon--oranje']
  const KAARTEN = ['.chart-card.db-melding--fout', '.chart-card.db-melding--info']

  describe.each(VARIANTEN)('%s', (prefix, media) => {
    it.each(TEGELS)('%s: donkere tegel, icoon 3:1', klasse => {
      const d = declaraties(`${prefix} ${klasse}`, media)
      expect(d('background'), klasse).toBeDefined()
      expect(luminance(d('background'))).toBeLessThanOrEqual(0.6)
      expect(luminance(d('background'))).toBeLessThan(0.1)
      expect(contrast(d('color'), d('background'))).toBeGreaterThanOrEqual(3)
    })

    it.each(KAARTEN)('%s: donkere kaart, tekst 4,5:1, rand op de pagina', klasse => {
      const d = declaraties(`${prefix} ${klasse}`, media)
      expect(luminance(d('background'))).toBeLessThan(0.1)
      expect(contrast(d('color'), d('background'))).toBeGreaterThanOrEqual(4.5)
      expect(d('border-color')).toBeDefined()
    })
  })

  it('houdt de lichte KPI-tegels en kaarten zoals ze waren, icoon 3:1 en tekst 4,5:1', () => {
    expect(declaraties('.kpi-icon--paars')('background')).toBe('#F5F3FF')
    expect(declaraties('.kpi-icon--oranje')('background')).toBe('#FFF7ED')
    for (const klasse of ['.kpi-icon--paars', '.kpi-icon--oranje']) {
      const d = declaraties(klasse)
      expect(contrast(d('color'), d('background')), klasse).toBeGreaterThanOrEqual(3)
    }
    const fout = declaraties('.chart-card.db-melding--fout')
    expect([fout('background'), fout('border-color'), fout('color')]).toEqual(['#FEF2F2', '#FECACA', '#991B1B'])
    const info = declaraties('.chart-card.db-melding--info')
    expect([info('background'), info('border-color'), info('color')]).toEqual(['#FFFBEB', '#FDE68A', '#92400E'])
    for (const d of [fout, info]) expect(contrast(d('color'), d('background'))).toBeGreaterThanOrEqual(4.5)
  })

  it('zet de kleuren met klassen, niet inline in kpis.jsx en shell.jsx', () => {
    for (const tekst of [kpis, shell]) expect(tekst).not.toMatch(/#FEF2F2|#FFFBEB|#F5F3FF|#FFF7ED|#FECACA|#FDE68A|#991B1B|#92400E/)
    expect(kpis).toContain('className="kpi-icon kpi-icon--paars"')
    expect(kpis).toContain('className="kpi-icon kpi-icon--oranje"')
    expect(kpis).not.toMatch(/stroke="#7C3AED"|stroke="#F59E0B"/)
    expect(shell).toContain('db-melding--fout')
    expect(shell).toContain('db-melding--info')
  })
})

describe('color-scheme volgt het thema (#1646)', () => {
  it('licht als standaard en bij html.light, donker bij html.dark en in de terugval', () => {
    expect(declaraties(':root')('color-scheme')).toBe('light')
    expect(declaraties('html.light')('color-scheme')).toBe('light')
    expect(declaraties('html.dark')('color-scheme')).toBe('dark')
    expect(declaraties('html:not(.dark):not(.light)', DONKER_MEDIA)('color-scheme')).toBe('dark')
  })

  it.each(VARIANTEN)('het gekozen keuzerondje haalt 3:1 op de kaart in %s', (prefix, media) => {
    const accent = kleur(declaraties(`${prefix} .formulier-optie input`, media)('accent-color'), 'donker')
    expect(contrast(accent, token('--white', 'donker'))).toBeGreaterThanOrEqual(3)
    expect(contrast(accent, token('--gray-50', 'donker'))).toBeGreaterThanOrEqual(3)
  })
})

describe('rangnummer van de eigen instelling (#1647)', () => {
  const rang = peers.match(/color: row\.eigen \? '(var\(--[\w-]+\))' : 'var\(--muted-text\)'/)

  it('gebruikt voor de eigen rij een eigen kleur', () => {
    expect(rang, 'rangcel met eigen kleur').not.toBeNull()
  })

  it.each(['licht', 'donker'])('haalt 4,5:1 op de eigen rij (--blue-50) in %s', thema => {
    expect(contrast(kleur(rang[1], thema), token('--blue-50', thema))).toBeGreaterThanOrEqual(4.5)
  })

  it('--muted-text haalde daar in licht geen 4,5:1', () => {
    expect(contrast(token('--muted-text', 'licht'), token('--blue-50', 'licht'))).toBeLessThan(4.5)
  })
})
