// @vitest-environment jsdom
// #1296: op 390 px met de tekst op 200% scrolde /chat horizontaal (de navigatiebalk), en het invoerveld en de
// verstuurknop hadden vaste px-maten. jsdom rekent geen layout en geen container- of mediaqueries, dus deze test legt de
// CSS-afspraken vast; de meting zelf staat in tests/e2e/mobiel-tekst200.spec.js (Playwright, zie de MR).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { maxHoogte } from '../components/Composer'
import { MAX_TEXTAREA_HEIGHT } from '../constants'

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const nav = readFileSync(join(__dirname, '..', 'components', 'Nav.jsx'), 'utf8')

// De declaraties van de eerste regel met precies deze kiezer, binnen `blok` (standaard het hele bestand).
const regel = (kiezer, blok = css) =>
  new RegExp(`(?:^|[{}])\\s*${kiezer.replace(/[.*()]/g, '\\$&')}\\s*{([^}]*)}`).exec(blok)?.[1] ?? ''

function blok(kop) {
  const start = css.indexOf(kop)
  if (start === -1) return ''
  const open = css.indexOf('{', start)
  let diepte = 0
  for (let eind = open; eind < css.length; eind++) {
    if (css[eind] === '{') diepte++
    if (css[eind] === '}' && --diepte === 0) return css.slice(open + 1, eind)
  }
  return ''
}

const TELEFOON = blok('@media (max-width: 1024px) {\n  .hero h1')

describe('de navigatiebalk bij grotere tekst (#1296)', () => {
  it('laat het merk krimpen in plaats van de knoppen buiten beeld te duwen', () => {
    expect(regel('.navbar .navbar-brand')).toMatch(/min-width:\s*0/)
    expect(regel('.navbar .navbar-name')).toMatch(/min-width:\s*0/)
    expect(regel('.navbar .navbar-name')).toMatch(/text-overflow:\s*ellipsis/)
    expect(regel('.navbar-acties', TELEFOON)).toMatch(/flex:\s*0 0 auto/)
  })

  it('zet de maten van de balk in CSS, niet inline: anders kon geen regel ze overschrijven', () => {
    expect(nav).toMatch(/className="navbar-brand">/)
    expect(nav).toMatch(/className="navbar-acties">/)
  })

  it('laat het woordmerk weg (alleen uit beeld) als de balk in em te smal is', () => {
    expect(regel('.navbar .container')).toMatch(/container:\s*navbalk\s*\/\s*inline-size/)
    const smal = blok('@container navbalk (max-width: 23em)')
    expect(regel('.navbar .navbar-name', smal)).toMatch(/clip-path:\s*inset\(50%\)/)
    expect(regel('.navbar .navbar-name', smal)).not.toMatch(/display:\s*none|visibility:\s*hidden/)
  })
})

describe('het invoerveld groeit mee met de tekst (#1296)', () => {
  it('heeft geen vaste px-hoogtes of -breedtes meer op een telefoon', () => {
    expect(regel('.send-btn', TELEFOON)).toMatch(/width:\s*var\(--send-maat\);\s*height:\s*var\(--send-maat\)/)
    expect(css).toMatch(/--send-maat:\s*max\(var\(--tap-min\),\s*[\d.]+rem\)/)
    expect(regel('.chat-input-slot::before', TELEFOON)).toMatch(/var\(--send-maat\)/)
    expect(regel('.chat-input', TELEFOON)).toMatch(/padding:\s*[\d.]+em 0/)
    expect(regel('.chat-input::placeholder', TELEFOON)).toMatch(/line-height:\s*[\d.]+rem/)
    expect(regel('.chat-input')).toMatch(/max-height:\s*[\d.]+rem/)
    expect(regel('.send-btn svg')).toMatch(/width:\s*[\d.]+rem/)
  })

  it('laat de verstuurknop ook op een breed scherm meegroeien, met 38 px bij gewone tekst', () => {
    expect(regel('.send-btn')).toMatch(/width:\s*var\(--send-maat-breed\);\s*height:\s*var\(--send-maat-breed\)/)
    expect(css).toMatch(/--send-maat-breed:\s*max\(38px,\s*[\d.]+rem\)/)
  })

  it('houdt het veld minstens 16 px (iOS), maar laat het groeien', () => {
    expect(css).toMatch(/\.chat-input\s*{\s*line-height:\s*1\.5;\s*font-size:\s*max\(16px,\s*[\d.]+rem\);?\s*}/)
  })

  it('laat het veld bij grotere tekst ook hoger worden', () => {
    const veld = size => {
      const el = document.createElement('textarea')
      el.style.fontSize = size
      document.body.appendChild(el)
      return el
    }
    expect(maxHoogte(veld('16px'))).toBe(MAX_TEXTAREA_HEIGHT)
    expect(maxHoogte(veld('14px'))).toBe(MAX_TEXTAREA_HEIGHT)
    expect(maxHoogte(veld('32px'))).toBe(2 * MAX_TEXTAREA_HEIGHT)
  })
})
