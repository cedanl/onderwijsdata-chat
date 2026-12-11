// #1648: jsdom doet geen layout, dus deze test legt de CSS-afspraak vast die het chatdocument binnen het venster houdt.
// De koppen "Jouw vraag"/"Antwoord" per beurt zijn .sr-only (position: absolute). Zonder gepositioneerde voorouder
// rekende de browser ze tot het document, op hun plek in de volle berichtenlijst: het document werd hoger dan het
// venster en scrolde bij een veeg of "Scroll naar beneden" een leeg vlak in. Met .chat-messages als bevattend blok
// tellen ze mee in de scrollhoogte van de lijst, niet van de pagina.
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const ruleBody = selector => css.match(new RegExp(`(?:^|})\\s*${selector.replace('.', '\\.')}\\s*{([^}]*)}`))?.[1]

// Alle regels (ook in media-queries) waarvan een selector eindigt op .chat-messages, zonder pseudo-klasse erachter.
const regelsVoorGesprek = () => [...css.matchAll(/([^{}]+){([^{}]*)}/g)]
  .filter(([, selectors]) => selectors.split(',').some(s => /\.chat-messages\s*$/.test(s.trim())))
  .map(([, , body]) => body)

describe('.chat-messages is het bevattend blok van de berichtenlijst', () => {
  it('heeft position: relative in de basisregel', () => {
    const rule = ruleBody('.chat-messages')
    expect(rule).toBeDefined()
    expect(rule).toMatch(/(?:^|;)\s*position:\s*relative\s*(?:;|$)/)
  })

  it('geen media-query of andere regel zet de positie terug op static', () => {
    const regels = regelsVoorGesprek()
    expect(regels.length).toBeGreaterThan(1)
    for (const body of regels) expect(body).not.toMatch(/position:\s*static/)
  })
})
