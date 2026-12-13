// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { applyMode, stopSysteemLuisteraar, THEME_COLOR } from '../theme'

function osPrefersDark(dark) {
  window.matchMedia = q => ({ matches: dark && q.includes('dark'), media: q })
}

const html = () => document.documentElement.classList

describe('applyMode', () => {
  beforeEach(() => { document.documentElement.className = '' })

  it('marks an explicit light choice so a dark OS cannot override it', () => {
    osPrefersDark(true)
    applyMode('light')
    expect(html().contains('light')).toBe(true)
    expect(html().contains('dark')).toBe(false)
  })

  it('applies dark on a light OS when chosen', () => {
    osPrefersDark(false)
    applyMode('dark')
    expect(html().contains('dark')).toBe(true)
    expect(html().contains('light')).toBe(false)
  })

  it('follows the OS in system mode', () => {
    osPrefersDark(true)
    applyMode('system')
    expect(html().contains('dark')).toBe(true)
    osPrefersDark(false)
    applyMode('system')
    expect(html().contains('dark')).toBe(false)
    expect(html().contains('light')).toBe(false)
  })

  it('switches cleanly from light to dark', () => {
    osPrefersDark(false)
    applyMode('light')
    applyMode('dark')
    expect([...html()]).toEqual(['dark'])
  })
})

// #1639: in modus 'system' volgt de app een wissel van het OS zonder herladen. Een nagebootste matchMedia die zijn
// luisteraars bewaart, zodat de test een `change` kan sturen en kan tellen hoeveel er hangen.
function nepSysteem(dark, { oud = false } = {}) {
  const luisteraars = new Set()
  const mql = {
    media: '(prefers-color-scheme: dark)',
    get matches() { return dark },
  }
  if (oud) {
    mql.addListener = f => luisteraars.add(f)
    mql.removeListener = f => luisteraars.delete(f)
  } else {
    mql.addEventListener = (type, f) => { if (type === 'change') luisteraars.add(f) }
    mql.removeEventListener = (type, f) => { if (type === 'change') luisteraars.delete(f) }
  }
  window.matchMedia = q => (q.includes('prefers-color-scheme: dark') ? mql : { matches: false, media: q })
  return {
    luisteraars,
    wissel(naarDonker) {
      dark = naarDonker
      for (const f of [...luisteraars]) f({ matches: dark, media: mql.media })
    },
  }
}

describe('systeemwissel (#1639)', () => {
  beforeEach(() => {
    document.documentElement.className = ''
    document.head.innerHTML = `
      <meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
      <meta name="theme-color" content="#1A1F2E" media="(prefers-color-scheme: dark)">`
  })
  afterEach(() => { applyMode('light') })

  it('zet in modus system de klasse dark bij een wissel van het OS, heen en terug', () => {
    const os = nepSysteem(false)
    applyMode('system')
    expect(html().contains('dark')).toBe(false)
    os.wissel(true)
    expect(html().contains('dark')).toBe(true)
    expect(html().contains('light')).toBe(false)
    os.wissel(false)
    expect(html().contains('dark')).toBe(false)
  })

  it('houdt de theme-color-metas op hun eigen media-kleur na een wissel', () => {
    const os = nepSysteem(false)
    applyMode('system')
    os.wissel(true)
    const kleuren = [...document.querySelectorAll('meta[name="theme-color"]')].map(m => m.getAttribute('content'))
    expect(kleuren).toEqual([THEME_COLOR.light, THEME_COLOR.dark])
  })

  it.each(['light', 'dark'])('verandert in modus %s niets bij een wissel van het OS', mode => {
    const os = nepSysteem(mode === 'light')
    applyMode(mode)
    const voor = [...html()]
    os.wissel(mode !== 'light')
    expect([...html()]).toEqual(voor)
    expect(os.luisteraars.size).toBe(0)
  })

  it('laat geen dubbele luisteraars achter na twee keer applyMode', () => {
    const os = nepSysteem(false)
    applyMode('system')
    applyMode('system')
    expect(os.luisteraars.size).toBe(1)
    applyMode('dark')
    expect(os.luisteraars.size).toBe(0)
  })

  it('werkt met een oude matchMedia die alleen addListener kent', () => {
    const os = nepSysteem(false, { oud: true })
    applyMode('system')
    os.wissel(true)
    expect(html().contains('dark')).toBe(true)
    applyMode('light')
    expect(os.luisteraars.size).toBe(0)
  })

  it('crasht niet als matchMedia geen luisteraars kent', () => {
    window.matchMedia = q => ({ matches: false, media: q })
    expect(() => applyMode('system')).not.toThrow()
  })
})

describe('opruimen bij unmount (#1639)', () => {
  it('stopSysteemLuisteraar haalt de luisteraar weg, daarna doet een wissel niets', () => {
    document.documentElement.className = ''
    const os = nepSysteem(false)
    applyMode('system')
    stopSysteemLuisteraar()
    expect(os.luisteraars.size).toBe(0)
    os.wissel(true)
    expect(html().contains('dark')).toBe(false)
  })
})
