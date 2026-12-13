// @vitest-environment jsdom
// #1537: jaarresultaat, diplomaresultaat en nieuwe vsv'ers van DUO's jaardocument mbo op Mijn instelling, als drie
// tegels in de rij van "Cohort". De waarden, de vergelijkingsgroep, de definities en de bron komen uit de payload
// (`jaardocument`, data/dashboards/rendement.py, zoals tests/test_dashboard_jaardocument.py ze voor ROC Midden Nederland geeft);
// de frontend schrijft er geen eigen definitie bij. Hbo en wo krijgen geen tegel.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

vi.mock('react-chartjs-2', () => ({ Bar: () => null, Line: () => null }))

import { RendementSection, rendementOndertitel, jaardocumentGroep } from '../components/dashboards/mijn-instelling/rendement-section'
import { DashboardSources } from '../components/dashboards/shared/shell'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} }

let root
let container
afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
})

function toon(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  act(() => root.render(element))
}

const DEFINITIES = {
  jaarresultaat: 'Definitie jaarresultaat uit de payload.',
  diplomaresultaat: 'Definitie diplomaresultaat uit de payload.',
  nieuwe_vsv: 'Definitie vsv uit de payload.',
}
const regels = (jaren, laatste) => jaren.map((schooljaar, i) => (i === jaren.length - 1 ? { schooljaar, ...laatste } : { schooljaar, instelling: 70, vergelijkingsgroep: 70, verschil_procentpunt: 0 }))
const JAREN = ['2022/23', '2023/24', '2024/25']
const JAARDOCUMENT = {
  instelling: { naam: 'ROC Midden Nederland', instellingscode: '25LH' },
  vergelijkingsgroep: { code: 'ROC', omschrijving: "roc's (ROC en ROCV)" },
  eenheid: 'procent; verschil = instelling min vergelijkingsgroep, in procentpunt',
  jaarresultaat: regels(JAREN, { instelling: 70.1, vergelijkingsgroep: 71.8, verschil_procentpunt: -1.7 }),
  diplomaresultaat: regels(JAREN, { instelling: 70.6, vergelijkingsgroep: 72.4, verschil_procentpunt: -1.8 }),
  nieuwe_vsv: regels(JAREN, { instelling: 6.1, vergelijkingsgroep: 6.0, verschil_procentpunt: 0.1, voorlopig: true }),
  definities: DEFINITIES,
  betekenis: 'Cijfers per instelling (BRIN).',
  bron: { naam: 'DUO, Indicatoren per instelling (jaardocument mbo)', url: 'https://duo.nl/x.xlsx', editie: 2026, peildatum: '1 oktober 2025' },
}

const MBO = {
  instelling: 'ROC Midden Nederland', gevonden: true, type: 'mbo',
  perioden: { cohorten: 'schooljaar', gediplomeerden: 'diplomajaar' },
  definitie: { naam: "Diploma's na 3 jaar per eerstejaars", termijn: 3, definitie: 'x' },
  rendement_per_jaar: { 2021: 0.832, 2022: 0.84 },
  pseudo_cohorten: [{ instroom_jaar: 2022, instroom: 5958, gediplomeerden_t3: 5005, gediplomeerden_t4: null, gediplomeerden_t5: null }],
  weggelaten: {}, peers_weggelaten: {},
  benchmark_populatie: 'mbo-instellingen in provincie Utrecht',
  jaardocument: JAARDOCUMENT,
}

const tegel = sleutel => container.querySelector(`[data-testid="jaardocument-${sleutel}"]`)

describe('drie tegels van het jaardocument (#1537)', () => {
  it('staan in dezelfde rij als "Cohort", met schooljaar, waarde, de landelijke groep en het verschil', () => {
    toon(createElement(RendementSection, { data: MBO, instelling: 'ROC Midden Nederland', dark: false }))
    const rij = container.querySelector('.kpi-grid')
    const labels = [...rij.querySelectorAll('.kpi-label')].map(l => l.textContent)
    expect(labels).toEqual(['Cohort 2022/23', 'Jaarresultaat 2024/25', 'Diplomaresultaat 2024/25', "Nieuwe vsv'ers 2024/25 (voorlopig)"])
    expect(container.querySelectorAll('.kpi-grid').length).toBe(1)

    expect(tegel('jaarresultaat').querySelector('.kpi-value').textContent).toBe('70,1%')
    expect(tegel('jaarresultaat').textContent).toContain("Alle roc's (landelijk): 71,8%")
    expect(tegel('jaarresultaat').textContent).toContain('Verschil −1,7 procentpunt')
    expect(tegel('diplomaresultaat').querySelector('.kpi-value').textContent).toBe('70,6%')
    expect(tegel('diplomaresultaat').textContent).toContain("Alle roc's (landelijk): 72,4%")
    expect(tegel('nieuwe_vsv').textContent).toContain('Verschil +0,1 procentpunt')
  })

  it('de definitie en de bron uit de payload staan ingeklapt in de tegel', () => {
    toon(createElement(RendementSection, { data: MBO, instelling: 'ROC Midden Nederland', dark: false }))
    for (const [sleutel, definitie] of Object.entries(DEFINITIES)) {
      const uitleg = tegel(sleutel).querySelector('details')
      expect(uitleg.open).toBe(false)
      expect(uitleg.textContent).toContain(definitie)
      expect(uitleg.textContent).toContain('DUO, Indicatoren per instelling (jaardocument mbo), editie 2026, peildatum 1 oktober 2025')
    }
  })

  it('een andere definitie in de payload is de definitie in de tegel: de frontend schrijft er geen eigen', () => {
    const anders = { ...JAARDOCUMENT, definities: { ...DEFINITIES, jaarresultaat: 'Iets anders.' } }
    toon(createElement(RendementSection, { data: { ...MBO, jaardocument: anders }, instelling: 'X', dark: false }))
    expect(tegel('jaarresultaat').textContent).toContain('Iets anders.')
  })

  it('geen cijfer van DUO is een streepje met de reden, geen 0', () => {
    const leeg = { ...JAARDOCUMENT, nieuwe_vsv: regels(JAREN, { instelling: null, vergelijkingsgroep: 6.0, uitleg: 'geen cijfer' }) }
    toon(createElement(RendementSection, { data: { ...MBO, jaardocument: leeg }, instelling: 'X', dark: false }))
    expect(tegel('nieuwe_vsv').querySelector('.kpi-value').textContent).toBe('—')
    expect(tegel('nieuwe_vsv').textContent).toContain('DUO gaf voor dit jaar geen cijfer')
    expect(tegel('nieuwe_vsv').textContent).not.toContain('Verschil')
  })

  it('beroepscolleges vergelijken met alle beroepscolleges', () => {
    expect(jaardocumentGroep({ vergelijkingsgroep: { code: 'BER', omschrijving: 'beroepscolleges (BER en BERV)' } })).toBe('Alle beroepscolleges')
  })

  it('zonder jaardocument (DUO laadde niet) blijft alleen de tegel "Cohort"', () => {
    toon(createElement(RendementSection, { data: { ...MBO, jaardocument: undefined }, instelling: 'X', dark: false }))
    expect(container.querySelectorAll('.kpi-card').length).toBe(1)
    expect(container.textContent).not.toContain('Jaarresultaat')
  })

  it('hbo en wo: geen tegel', () => {
    toon(createElement(RendementSection, {
      data: { instelling: 'Hogeschool Utrecht', gevonden: true, type: 'ho', geen_rendement: 'Geen cohortbron.' },
      instelling: 'Hogeschool Utrecht', dark: false,
    }))
    expect(container.querySelectorAll('.kpi-card').length).toBe(0)
    expect(container.textContent).not.toContain('Jaarresultaat')
  })

  it('de tegel "Instroom" is weg: het aantal eerstejaars staat niet in de rij', () => {
    toon(createElement(RendementSection, { data: MBO, instelling: 'X', dark: false }))
    const rij = container.querySelector('.kpi-grid').textContent
    expect(rij).not.toMatch(/Instroom/)
    expect(rij.split('5.958').length - 1).toBe(1) // alleen in de onderregel van "Cohort", zoals vóór #1537
  })
})

describe('de ondertitel en het bronblok', () => {
  it('noemt het diplomaresultaat van DUO als een andere maat met een landelijke groep', () => {
    expect(rendementOndertitel(MBO)).toContain('Het jaarresultaat en diplomaresultaat van DUO ernaast zijn een andere maat')
    expect(rendementOndertitel(MBO)).toContain("alle roc's in Nederland")
    expect(rendementOndertitel({ ...MBO, jaardocument: undefined })).not.toContain('DUO')
  })

  it('het bronblok noemt de indicatoren met editie', () => {
    toon(createElement(DashboardSources, { sources: [{
      bron: 'DUO', dataset: 'duo:mbo_indicatoren', titel: 'Indicatoren per instelling (jaardocument mbo)',
      url: 'https://duo.nl/x.xlsx', editie: 2026, peilmoment: 'editie 2026', peildatum: '1 oktober 2025',
    }] }))
    expect(container.textContent).toContain('DUO — Indicatoren per instelling (jaardocument mbo) (duo:mbo_indicatoren)')
    expect(container.textContent).toContain('editie 2026')
  })
})
