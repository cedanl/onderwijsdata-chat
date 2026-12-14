// #1620: jsdom doet geen layout, dus dit legt de CSS-afspraak vast; de meting zelf staat in
// tests/e2e/bronstatus-plaats.spec.js. De melding ligt vast onder de navigatie, over de pagina: als blok tussen
// navigatie en inhoud maakte ze de chat hoger dan het venster en schoof ze de pagina omlaag.
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const ruleBody = selector => css.match(new RegExp(`(?:^|})\\s*${selector.replace(/[.:]/g, m => `\\${m}`)}\\s*{([^}]*)}`))?.[1]
const getal = (regel, eigenschap) => Number(regel.match(new RegExp(`${eigenschap}:\\s*(\\d+)`))?.[1])

describe('plaats van de bronstatusmelding (#1620)', () => {
  it('ligt vast direct onder de navigatie en neemt geen plek in de stroom', () => {
    const regel = ruleBody('.bronstatus')
    expect(regel).toContain('position: fixed')
    expect(regel).toContain('top: var(--navbar-h)')
  })

  it('ligt onder de navigatie (en haar menu\'s), boven de inhoud', () => {
    const melding = getal(ruleBody('.bronstatus'), 'z-index')
    expect(melding).toBeLessThan(getal(ruleBody('.navbar'), 'z-index'))
    expect(melding).toBeGreaterThan(11) // het invoerveld en zijn lagen op een telefoon
  })

  it('laat klikken naast de melding door; de melding zelf heeft een dichte achtergrond', () => {
    expect(ruleBody('.bronstatus')).toContain('pointer-events: none')
    const melding = ruleBody('.bronstatus-melding')
    expect(melding).toContain('pointer-events: auto')
    expect(melding).toContain('var(--white)')
  })

  it('neemt leeg geen ruimte in', () => {
    expect(ruleBody('.bronstatus:empty')).toContain('display: none')
  })
})
