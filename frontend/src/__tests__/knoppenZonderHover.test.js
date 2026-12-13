// #773: kopiëren, opnieuw sturen en CSV per grafiek bestonden alleen bij muis-hover. jsdom rekent
// geen media queries en geen :hover, dus deze tests leggen de CSS-afspraken vast; het beeld op 390 px
// en de toetsenbordfocus zijn bij de wijziging gemeten (zie de MR).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

// Zonder commentaar: anders hoort de tekst erboven bij de kiezer van de regel eronder.
const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

const regels = [...css.matchAll(/([^{}]+){([^{}]*)}/g)].map(([, kiezer, body]) => ({ kiezer: kiezer.trim(), body }))
const zichtbaar = body => /opacity:\s*1\b/.test(body)

// De knop en de container waarin hij met de muis verschijnt.
const KNOPPEN = [
  ['.message.user', '.resend-btn'],
  // "Pas vraag aan" naast "Opnieuw sturen" (#1584).
  ['.message.user', '.pas-aan-btn'],
  ['.plotly-figure-wrap', '.csv-download-btn'],
  ['.message-bubble-assistant', '.copy-btn-message'],
  ['.message.user .message-bubble', '.copy-btn-message'],
  ['.code-block-wrap', '.copy-btn-code'],
]

const ZONDER_HOVER = '@media (hover: none), (max-width: 768px)'

function zonderHoverBlokken() {
  const blokken = []
  let i = css.indexOf(ZONDER_HOVER)
  while (i !== -1) {
    const open = css.indexOf('{', i)
    let diepte = 0
    let eind = open
    for (; eind < css.length; eind++) {
      if (css[eind] === '{') diepte++
      if (css[eind] === '}' && --diepte === 0) break
    }
    blokken.push({ start: i, tekst: css.slice(open + 1, eind) })
    i = css.indexOf(ZONDER_HOVER, eind)
  }
  return blokken
}

describe('knoppen die niet alleen bij hover bestaan (#773)', () => {
  it.each(KNOPPEN)('%s %s verschijnt ook als er focus in de container staat', (container, knop) => {
    const regel = regels.find(r => r.kiezer.split(',').map(s => s.trim()).includes(`${container}:focus-within ${knop}`))
    expect(regel, `${container}:focus-within ${knop}`).toBeDefined()
    expect(zichtbaar(regel.body)).toBe(true)
  })

  it.each(['.resend-btn', '.pas-aan-btn', '.csv-download-btn', '.copy-btn'])('%s staat altijd zichtbaar zonder hover en in een smal venster', knop => {
    const blok = zonderHoverBlokken().find(b => [...b.tekst.matchAll(/([^{}]+){([^{}]*)}/g)]
      .some(([, kiezer, body]) => kiezer.split(',').map(s => s.trim()).includes(knop) && zichtbaar(body)))
    expect(blok, knop).toBeDefined()
    // Later in het bestand dan de basisregel met opacity 0, anders wint die bij gelijke specificiteit.
    const basis = css.search(new RegExp(`\\n\\${knop}\\s*{[^}]*opacity:\\s*0`))
    expect(basis).toBeGreaterThan(-1)
    expect(blok.start).toBeGreaterThan(basis)
  })

  // Eerst alleen zonder hover (#623); sinds #1641 in de basisregels, want ook bij hover en focus op een breed scherm
  // lag de knop over de vraag. De regel staat dus buiten elk media-blok en geldt op elk scherm.
  it('de kopieerknop houdt de eerste regel van een vraag vrij, op elk scherm', () => {
    const regel = regels.find(r => r.kiezer === '.message.user .message-bubble::before')
    expect(regel).toBeDefined()
    expect(regel.body).toMatch(/float:\s*right/)
    expect(regel.body).toMatch(/width:\s*24px/)
    expect(regel.body).toMatch(/height:\s*1lh/)
    const plek = css.search(/\n\.message\.user \.message-bubble::before\s*{/)
    expect(plek).toBeGreaterThan(-1)
    expect(zonderHoverBlokken().some(b => b.tekst.includes('.message.user .message-bubble::before'))).toBe(false)
  })

  it('"Pas vraag aan" houdt zijn plek als hij uit staat, zoals "Opnieuw sturen" (#661, #1584)', () => {
    const regel = regels.find(r => r.kiezer.split(',').map(s => s.trim()).includes('.pas-aan-btn:disabled'))
    expect(regel?.body).toMatch(/visibility:\s*hidden/)
    expect(regel?.body).not.toMatch(/display:\s*none/)
  })

  it('met een muis op een breed scherm blijven de knoppen verborgen tot hover', () => {
    for (const knop of ['.resend-btn', '.pas-aan-btn', '.csv-download-btn', '.copy-btn']) {
      const basis = regels.find(r => r.kiezer === knop)
      expect(basis?.body, knop).toMatch(/opacity:\s*0\b/)
    }
  })
})
