// @vitest-environment jsdom
// #1183 (besluit 26-11-2026): het product heet overal openEDUdata+. #1122: de rapport-PDF had "EDUdata" in de kop en
// "openEDUdata+" in de metaregel en de voet. Eén constante (constants.js), gelijk aan `title` in CITATION.cff; de
// backend heeft dezelfde naam in core/productnaam.py (tests/test_productnaam.py).
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { PRODUCTNAAM } from '../constants'
import { NPULS_PRODUCTNAAM } from '../npulsHuisstijl'
import { APP_NAME } from '../hooks/useDocumentTitle'
import { buildReportHtml } from '../reportHtml'
import { rapportUitHtml } from '../rapportUitHtml'
import { rapportMarkdown } from '../rapportMarkdown'
import { conversationMarkdown, conversationNotebook } from '../conversationExport'

const ROOT = join(__dirname, '..', '..', '..')

function citatieTitel() {
  const cff = readFileSync(join(ROOT, 'CITATION.cff'), 'utf8')
  return cff.match(/^title:\s*(.+)$/m)[1].trim().replace(/^["']|["']$/g, '')
}

// "EDUdata" mag alleen voorkomen als deel van "openEDUdata+".
const losseNamen = tekst => tekst.split(PRODUCTNAAM).join('').match(/EDUdata|Onderwijsdata Chat/g) || []

const rapport = {
  title: 'Instroom hbo in Utrecht',
  auteur: 'jansen',
  datum: '30 oktober 2026',
  onderzoeksvraag: 'Hoeveel studenten stromen in het hbo in?',
  conclusie: 'De instroom is **stabiel**.',
  bronnen: ['CBS StatLine 85353NED'],
  manifest: { model: 'azure/gpt-4.1', app: '2.8.0', data_as_of: [] },
}

describe('één productnaam (#1183)', () => {
  it('is openEDUdata+, gelijk aan de titel in CITATION.cff', () => {
    expect(PRODUCTNAAM).toBe('openEDUdata+')
    expect(citatieTitel()).toBe(PRODUCTNAAM)
  })

  it('is dezelfde voor de tabtitel en de Npuls-kop van PDF en dashboard', () => {
    expect(APP_NAME).toBe(PRODUCTNAAM)
    expect(NPULS_PRODUCTNAAM).toBe(PRODUCTNAAM)
  })
})

describe('de rapport-PDF noemt overal dezelfde naam (#1122)', () => {
  const html = buildReportHtml(rapport, { instelling: 'Hogeschool Utrecht' })
  const doc = new window.DOMParser().parseFromString(html, 'text/html')

  it('in de printkop, de metaregel en de voet', () => {
    expect(doc.querySelector('.header > .print-merk').textContent.trim()).toBe(PRODUCTNAAM)
    expect(doc.querySelector('.meta').textContent).toContain(`Opgesteld door jansen met ${PRODUCTNAAM} (AI-assistent)`)
    expect(doc.querySelector('.footer').textContent).toBe(`Gegenereerd door ${PRODUCTNAAM} · Gebaseerd op open onderwijsdata`)
  })

  it('heeft nergens "EDUdata" zonder "open" en "+"', () => {
    expect(losseNamen(html)).toEqual([])
    expect(losseNamen(buildReportHtml({ title: 'Kort' }))).toEqual([])
  })

  it('zet dezelfde naam in de Word- en Markdown-export, die het rapport teruglezen', () => {
    // De Word-export leest het rapport met dezelfde regels (tools/rapport_docx/uit_html.py, rapportDocxPariteit).
    const gelezen = rapportUitHtml(html)
    expect(gelezen.meta.join(' · ')).toContain(`Opgesteld door jansen met ${PRODUCTNAAM} (AI-assistent)`)
    const md = rapportMarkdown(gelezen)
    expect(md).toContain(`met ${PRODUCTNAAM} (AI-assistent)`)
    expect(losseNamen(md)).toEqual([])
  })
})

describe('de gespreksexport noemt dezelfde naam', () => {
  const gesprek = [{ role: 'user', content: 'Hoeveel?' }, { role: 'assistant', content: 'Zoveel.', done: true, tools: [] }]

  it('in Markdown en in het notebook', () => {
    expect(conversationMarkdown(gesprek, { datum: '26 november 2026' })).toContain(`Geëxporteerd uit ${PRODUCTNAAM} op 26 november 2026.`)
    const nb = conversationNotebook(gesprek, { datum: '26 november 2026' })
    expect(JSON.stringify(nb)).toContain(`Geëxporteerd uit ${PRODUCTNAAM} op 26 november 2026.`)
  })
})
