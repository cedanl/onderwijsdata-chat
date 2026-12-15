// #1650: op een liggende telefoon (740x360, 844x390) valt het onderste deel van ☰ en ⋯ buiten beeld en
// scrollt de pagina eronder mee. jsdom doet geen lay-out, dus dit legt de CSS-afspraak vast: beide menu's
// zijn hooguit zo hoog als het zichtbare deel onder de navbar en scrollen zelf.
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { buildReportHtml } from '../reportHtml.js'

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

// Alle declaraties van regels in een @media (max-width: 1024px)-blok waarvan de selectorlijst `selector` noemt.
function smalDeclaraties(selector) {
  const uit = []
  const mediaRe = /@media \(max-width: 1024px\)\s*\{/g
  let m
  while ((m = mediaRe.exec(css))) {
    let diepte = 1
    let i = mediaRe.lastIndex
    const start = i
    while (diepte > 0 && i < css.length) {
      if (css[i] === '{') diepte++
      else if (css[i] === '}') diepte--
      i++
    }
    const blok = css.slice(start, i - 1)
    for (const [, sel, body] of blok.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
      if (sel.split(',').map(s => s.trim()).includes(selector)) uit.push(body)
    }
  }
  return uit.join(';')
}

describe.each(['.navbar-menu', '.navbar-meer-menu'])('%s op een lage telefoon (#1650)', selector => {
  const regels = smalDeclaraties(selector)

  it('is hooguit zo hoog als het zichtbare deel onder de navbar, met vh als terugval', () => {
    expect(regels).toMatch(/max-height:\s*calc\(100vh - var\(--navbar-h\) - 8px\)/)
    expect(regels).toMatch(/max-height:\s*calc\(100dvh - var\(--navbar-h\) - 8px\)/)
  })

  it('scrollt zelf, zonder de pagina mee te nemen', () => {
    expect(regels).toMatch(/overflow-y:\s*auto/)
    expect(regels).toMatch(/overscroll-behavior:\s*contain/)
  })

  it('laat de regels niet krimpen in de flexkolom', () => {
    expect(smalDeclaraties(`${selector} > *`)).toMatch(/flex-shrink:\s*0/)
  })
})

describe('rapporttitel op 360 px (#1651)', () => {
  it('breekt een lang woord af met een koppelteken, naast overflow-wrap', () => {
    const html = buildReportHtml({ title: 'Arbeidsmarktperspectieven van gediplomeerden', blocks: [] })
    expect(html).toContain('lang="nl"')
    const regel = html.match(/\.header h1\{([^}]*)\}/)[1]
    expect(regel).toMatch(/hyphens:auto/)
    expect(html).toMatch(/\.header h1[^{]*\{overflow-wrap:anywhere\}/)
  })
})
