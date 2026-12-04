// @vitest-environment jsdom
// #1245: de knop "Citeer" bij een data-antwoord kopieert een bronvermelding in twee lagen: per bron één regel uit de
// bronregel (met de versie en hash uit het manifest), daarna één regel "Bewerkt met openEDUdata+ v… (commit …)".
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

vi.mock('../api', async importOriginal => ({ ...await importOriginal(), fetchVersion: vi.fn() }))

import { fetchVersion } from '../api'
import { Message } from '../components/Message'
import { PRODUCTNAAM } from '../constants'
import { bewerkingRegel, bronLagen, citeerbaar, citeerDatum, citeerTekst } from '../citeerregel'
import { vergeetAppVersie } from '../hooks/useAppVersie'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const DATUM = new Date(2026, 10, 26)
const CBS_BRON = 'CBS · Hoger onderwijs; ingeschrevenen (85423NED), 2023/24 t/m 2025/26, cijfers 2025/26 voorlopig, '
  + 'bijgewerkt door CBS op 10-04-2026, opgehaald op 25-11-2026'
const DUO_BRON = 'DUO · Ingeschrevenen hbo (p01hoinges), versie van 30-10-2026'
const CBS = { bron: 'cbs', dataset: '85423NED', periodestatus: ['Definitief', 'Voorlopig'], inhoudshash: ['3f2a9c01be77'] }
const DUO = { bron: 'duo', dataset: 'p01hoinges', peilmoment: 'versie van 30-10-2026', bronhash: ['9e107d9d372bb6826bd81d3542a419d6'] }
const MANIFEST = { model: 'azure/gpt-4.1', app: '2.8.0', commit: '487d8d3', data_as_of: [CBS, DUO] }

const antwoord = (extra = {}) => ({
  id: 1, role: 'assistant', content: 'De HU had **38.000** studenten.', done: true, bronnen: [CBS_BRON], ...extra,
})

function citatieTitel() {
  const cff = readFileSync(join(__dirname, '..', '..', '..', 'CITATION.cff'), 'utf8')
  return cff.match(/^title:\s*(.+)$/m)[1].trim().replace(/^["']|["']$/g, '')
}

describe('citeerTekst (#1245)', () => {
  it('CBS: de bronregel met de inhoudshash, "voorlopig" uit de regel zelf, dan de bewerking', () => {
    const tekst = citeerTekst(antwoord({ manifest: { ...MANIFEST, data_as_of: [CBS] } }), { datum: DATUM })
    const regels = tekst.split('\n')
    expect(regels).toHaveLength(2)
    expect(regels[0]).toBe(`${CBS_BRON}, inhoudshash 3f2a9c01be77.`)
    expect(regels[0]).toContain('voorlopig')
    expect(regels[1]).toBe(
      `Bewerkt met ${PRODUCTNAAM} v2.8.0 (commit 487d8d3), CEDA/Npuls, 26-11-2026; inhoudshash 3f2a9c01be77.`,
    )
  })

  it('CBS: noemt "voorlopig" uit het manifest als de bronregel het niet zegt (#1097)', () => {
    const kaal = 'CBS · Hoger onderwijs; ingeschrevenen (85423NED), opgehaald op 25-11-2026'
    const [regel] = bronLagen(antwoord({ bronnen: [kaal], manifest: { ...MANIFEST, data_as_of: [CBS] } }))
    expect(regel).toBe(`${kaal}, cijfers voorlopig, inhoudshash 3f2a9c01be77.`)
  })

  it('DUO: de bestandsversie en de md5 van het bestand', () => {
    const zonderVersie = 'DUO · Ingeschrevenen hbo (p01hoinges)'
    const [regel] = bronLagen(antwoord({ bronnen: [zonderVersie], manifest: { ...MANIFEST, data_as_of: [DUO] } }))
    expect(regel).toBe(`${zonderVersie}, versie van 30-10-2026, md5 9e107d9d372bb6826bd81d3542a419d6.`)
    // Staat de versie al in de bronregel, dan niet nog eens.
    const [metVersie] = bronLagen(antwoord({ bronnen: [DUO_BRON], manifest: { ...MANIFEST, data_as_of: [DUO] } }))
    expect(metVersie).toBe(`${DUO_BRON}, md5 9e107d9d372bb6826bd81d3542a419d6.`)
  })

  it('een koppeling van twee bronnen: twee regels in laag 1, één bewerking met beide hashes', () => {
    const tekst = citeerTekst(antwoord({ bronnen: [CBS_BRON, DUO_BRON], manifest: MANIFEST }), { datum: DATUM })
    const regels = tekst.split('\n')
    expect(regels).toHaveLength(3)
    expect(regels[0]).toContain('(85423NED)')
    expect(regels[0]).toContain('inhoudshash 3f2a9c01be77')
    expect(regels[0]).not.toContain('md5')
    expect(regels[1]).toContain('(p01hoinges)')
    expect(regels[1]).toContain('md5 9e107d9d372bb6826bd81d3542a419d6')
    expect(regels[1]).not.toContain('inhoudshash')
    expect(regels[2]).toBe(`Bewerkt met ${PRODUCTNAAM} v2.8.0 (commit 487d8d3), CEDA/Npuls, 26-11-2026; `
      + 'inhoudshash 3f2a9c01be77; md5 9e107d9d372bb6826bd81d3542a419d6.')
  })

  it('zonder manifest: laag 2 zonder commit, met de versie uit /version als die bekend is', () => {
    const msg = antwoord()
    expect(citeerTekst(msg, { datum: DATUM, versie: '2.8.1' }).split('\n')).toEqual([
      `${CBS_BRON}.`,
      `Bewerkt met ${PRODUCTNAAM} v2.8.1, CEDA/Npuls, 26-11-2026.`,
    ])
    expect(bewerkingRegel(msg, { datum: DATUM })).toBe(`Bewerkt met ${PRODUCTNAAM}, CEDA/Npuls, 26-11-2026.`)
    expect(bewerkingRegel(msg, { datum: DATUM })).not.toContain('commit')
  })

  it('de versie van het manifest wint van /version: dat is de versie die het antwoord maakte', () => {
    expect(bewerkingRegel(antwoord({ manifest: MANIFEST }), { datum: DATUM, versie: '9.9.9' })).toContain('v2.8.0 (commit 487d8d3)')
  })

  it('koppelt een manifestregel alleen aan de bron met precies dat ID', () => {
    const ander = { bron: 'duo', dataset: 'p01', bronhash: ['aaaa'] }
    const [regel] = bronLagen(antwoord({ bronnen: [DUO_BRON], manifest: { ...MANIFEST, data_as_of: [ander] } }))
    expect(regel).toBe(`${DUO_BRON}.`)
  })

  describe('twee bestanden van één DUO-dataset', () => {
    const MD5_HBO = '11111111111111111111111111111111'
    const MD5_WO = '22222222222222222222222222222222'
    const HBO = 'DUO · Ingeschrevenen hoger onderwijs, bestand Ingeschrevenen hbo, 2023/24 (p01hoinges)'
    const HBO_VORM = 'DUO · Ingeschrevenen hoger onderwijs, bestand Ingeschrevenen hbo inclusief opleidingsvorm, 2023/24 (p01hoinges)'
    const beide = { bron: 'duo', dataset: 'p01hoinges', bronhash: [MD5_HBO, MD5_WO] }
    const metBestanden = {
      ...beide,
      bronbestanden: [
        { resource: 1, bestand: 'Ingeschrevenen hbo', md5: MD5_HBO },
        { resource: 3, bestand: 'Ingeschrevenen hbo inclusief opleidingsvorm', md5: MD5_WO },
      ],
    }

    it('noemt per bronregel precies één md5: die van haar eigen bestand', () => {
      const [hbo, vorm] = bronLagen(antwoord({ bronnen: [HBO, HBO_VORM], manifest: { ...MANIFEST, data_as_of: [metBestanden] } }))
      expect(hbo).toBe(`${HBO}, md5 ${MD5_HBO}.`)
      expect(vorm).toBe(`${HBO_VORM}, md5 ${MD5_WO}.`)
    })

    it('een ouder manifest zonder bestand per md5 koppelt niets in laag 1; laag 2 noemt alle md5\'s', () => {
      const msg = antwoord({ bronnen: [HBO, HBO_VORM], manifest: { ...MANIFEST, data_as_of: [beide] } })
      expect(bronLagen(msg)).toEqual([`${HBO}.`, `${HBO_VORM}.`])
      expect(bewerkingRegel(msg, { datum: DATUM })).toContain(`md5 ${MD5_HBO}/${MD5_WO}`)
      const nieuw = antwoord({ bronnen: [HBO, HBO_VORM], manifest: { ...MANIFEST, data_as_of: [metBestanden] } })
      expect(bewerkingRegel(nieuw, { datum: DATUM })).toContain(`md5 ${MD5_HBO}/${MD5_WO}`)
    })

    it('een bronregel die geen van de bestanden noemt krijgt geen md5', () => {
      const kaal = 'DUO · Ingeschrevenen hoger onderwijs (p01hoinges)'
      const [regel] = bronLagen(antwoord({ bronnen: [kaal], manifest: { ...MANIFEST, data_as_of: [metBestanden] } }))
      expect(regel).toBe(`${kaal}.`)
    })

    it('een dataset met één bestand: de bronregel noemt het bestand niet en krijgt toch zijn md5', () => {
      const een = { ...DUO, bronbestanden: [{ resource: 0, md5: DUO.bronhash[0] }] }
      const [regel] = bronLagen(antwoord({ bronnen: [DUO_BRON], manifest: { ...MANIFEST, data_as_of: [een] } }))
      expect(regel).toBe(`${DUO_BRON}, md5 ${DUO.bronhash[0]}.`)
    })
  })

  it('noemt in laag 2 de naam van CITATION.cff, uit dezelfde constante als het rapport', () => {
    expect(PRODUCTNAAM).toBe(citatieTitel())
    expect(bewerkingRegel(antwoord(), { datum: DATUM })).toMatch(new RegExp(`^Bewerkt met ${citatieTitel().replace('+', '\\+')}[ ,]`))
  })

  it('schrijft de datum als dd-mm-jjjj', () => {
    expect(citeerDatum(new Date(2026, 0, 5))).toBe('05-01-2026')
  })

  it('heeft niets te citeren zonder bronnen, bij een fout of zolang het antwoord loopt', () => {
    expect(citeerTekst(antwoord({ bronnen: [] }))).toBe('')
    expect(citeerbaar(antwoord())).toBe(true)
    expect(citeerbaar(antwoord({ bronnen: [] }))).toBe(false)
    expect(citeerbaar(antwoord({ bronnen: undefined }))).toBe(false)
    expect(citeerbaar(antwoord({ isError: true }))).toBe(false)
    expect(citeerbaar(antwoord({ done: false }))).toBe(false)
  })
})

describe('de knop Citeer in het antwoord (#1245)', () => {
  let root
  let container

  async function toon(msg) {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => { root.render(createElement(Message, { msg, onSend: () => {}, busy: false })) })
  }

  const knop = label => container.querySelector(`button[aria-label="${label}"]`)
  const melding = () => [...container.querySelectorAll('[role="status"][aria-live="polite"]')].map(r => r.textContent)

  beforeEach(() => {
    vergeetAppVersie()
    fetchVersion.mockReset()
    fetchVersion.mockResolvedValue({ version: '2.8.1', commit: 'abcdef12' })
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 10, 26, 12))
  })

  afterEach(() => {
    act(() => root.unmount())
    container.remove()
    vi.useRealTimers()
    delete navigator.clipboard
  })

  it('staat naast de kopieerknop en kopieert de bronvermelding', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    await toon(antwoord({ bronnen: [CBS_BRON, DUO_BRON], manifest: MANIFEST }))

    const citeer = knop('Citeer')
    expect(citeer).not.toBeNull()
    expect(citeer.getAttribute('title')).toBe('Citeer')
    // Naast de kopieerknop, in dezelfde bubbel.
    expect(knop('Kopieer').parentElement).toBe(citeer.parentElement)
    await act(async () => citeer.click())
    expect(writeText).toHaveBeenCalledWith(citeerTekst(antwoord({ bronnen: [CBS_BRON, DUO_BRON], manifest: MANIFEST }), { datum: DATUM }))
    expect(melding()).toContain('Gekopieerd')
    // Het manifest noemt de versie: geen vraag naar /version.
    expect(fetchVersion).not.toHaveBeenCalled()
  })

  it('zonder manifest: de versie uit /version, zonder commit', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    await toon(antwoord())

    await act(async () => knop('Citeer').click())
    const tekst = writeText.mock.calls[0][0]
    expect(tekst.split('\n').at(-1)).toBe(`Bewerkt met ${PRODUCTNAAM} v2.8.1, CEDA/Npuls, 26-11-2026.`)
    expect(tekst).not.toContain('abcdef12')
    expect(fetchVersion).toHaveBeenCalledTimes(1)
  })

  it('zegt "Kopiëren mislukt" zonder klembord, zoals de kopieerknop', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    await toon(antwoord({ manifest: MANIFEST }))

    await act(async () => knop('Citeer').click())
    expect(melding()).toContain('Kopiëren mislukt')
  })

  it('ontbreekt bij een vast antwoord zonder bronnen', async () => {
    await toon(antwoord({ bronnen: [], vast: true, content: 'Daar heb ik geen open data over.' }))
    expect(knop('Kopieer')).not.toBeNull()
    expect(knop('Citeer')).toBeNull()
  })
})
