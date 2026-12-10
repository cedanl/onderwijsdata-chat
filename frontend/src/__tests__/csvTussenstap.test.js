// @vitest-environment jsdom
// #1543: onder een antwoord met vier tabellen stonden "Tabel 1 als CSV" t/m "Tabel 4 als CSV" in stapvolgorde; de twee
// tabellen waar de getallen van het antwoord uit kwamen stonden achteraan, en niets zei dat de andere twee tussenstappen
// waren. Nu eerst de geciteerde tabellen, in de volgorde van hun eerste citatie, dan de tussenstappen met een eigen naam
// en een eerste '#'-regel in hun CSV.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import DataExport from '../components/DataExport'
import { exportKeys, exportLabels, exportTabellen, TUSSENSTAP_REGEL } from '../dataExport'
import { metGeavanceerd } from './helpers/geavanceerd'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const stap = (name, exportKey) => ({ name, label: name, done: true, exportKey, dataKey: exportKey })

// Zoals p3 vraag 1: twee selecties op DUO, daarna twee eigen berekeningen; de tekst citeert eerst de tweede berekening.
const TOOLS = [
  stap('query_data', 'duo:p01hoinges:0:sel1'),
  stap('query_data', 'duo:p01hoinges:0:sel2'),
  stap('run_analysis', 'analyse:1'),
  stap('run_analysis', 'analyse:2'),
]
const citatie = (getal, dataKey) => ({ getal, vastgesteld: true, stap: 4, tool: 'run_analysis', data_key: dataKey })
const CITATIES = [citatie('12,4', 'analyse:2'), citatie('3.100', 'analyse:1'), citatie('12,4', 'analyse:2')]

describe('exportTabellen (#1543)', () => {
  it('zet de geciteerde tabellen voorop, in de volgorde van hun eerste citatie, dan de rest in stapvolgorde', () => {
    expect(exportTabellen(TOOLS, CITATIES)).toEqual([
      { key: 'analyse:2', onderAntwoord: true },
      { key: 'analyse:1', onderAntwoord: true },
      { key: 'duo:p01hoinges:0:sel1', onderAntwoord: false },
      { key: 'duo:p01hoinges:0:sel2', onderAntwoord: false },
    ])
  })

  it('een berekening die het antwoord citeert is het antwoord; de selectie die het script las een tussenstap', () => {
    const tools = [stap('query_data', 'sel'), stap('run_analysis', 'analyse')]
    expect(exportTabellen(tools, [citatie('5', 'analyse')])).toEqual([
      { key: 'analyse', onderAntwoord: true },
      { key: 'sel', onderAntwoord: false },
    ])
  })

  it('zonder citaties, of met citaties die geen van deze tabellen noemen: alles onder het antwoord, in stapvolgorde', () => {
    const alles = TOOLS.map(t => ({ key: t.exportKey, onderAntwoord: true }))
    expect(exportTabellen(TOOLS, null)).toEqual(alles)
    expect(exportTabellen(TOOLS, [])).toEqual(alles)
    expect(exportTabellen(TOOLS, [{ getal: '1', vastgesteld: true }, citatie('2', 'duo:p01hoinges:0')])).toEqual(alles)
  })

  it('volgt exportKeys: elke tabel één keer, een mislukte stap niet', () => {
    const tools = [...TOOLS, stap('query_data', 'analyse:1'), { ...stap('query_data', 'leeg'), status: 'empty' }]
    expect(exportTabellen(tools, CITATIES).map(t => t.key).sort()).toEqual([...exportKeys(tools)].sort())
  })
})

describe('exportLabels (#1543)', () => {
  it('telt tabellen en tussenstappen elk apart', () => {
    expect(exportLabels(exportTabellen(TOOLS, CITATIES))).toEqual([
      'Tabel 1 als CSV',
      'Tabel 2 als CSV',
      'Tussenstap 1 als CSV (niet in het antwoord)',
      'Tussenstap 2 als CSV (niet in het antwoord)',
    ])
  })

  it('houdt één tabel als "Download data als CSV"', () => {
    expect(exportLabels(exportTabellen([stap('query_data', 'a')], [citatie('1', 'a')]))).toEqual(['Download data als CSV'])
  })
})

describe('DataExport met tussenstappen (#1543)', () => {
  let root
  let container

  afterEach(() => {
    act(() => root.unmount())
    container.remove()
    vi.unstubAllGlobals()
  })

  function render(props) {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    act(() => root.render(metGeavanceerd(createElement(DataExport, { settled: true, ...props }))))
    return [...container.querySelectorAll('.data-export-btn')]
  }

  it('noemt de knoppen naar wat het antwoord gebruikte', () => {
    const knoppen = render({ tools: TOOLS, citaties: CITATIES, download: vi.fn() })
    expect(knoppen.map(k => k.textContent)).toEqual([
      'Tabel 1 als CSV',
      'Tabel 2 als CSV',
      'Tussenstap 1 als CSV (niet in het antwoord)',
      'Tussenstap 2 als CSV (niet in het antwoord)',
    ])
  })

  it('houdt zonder citaties de oude namen en volgorde', () => {
    const knoppen = render({ tools: TOOLS, download: vi.fn() })
    expect(knoppen.map(k => k.textContent)).toEqual(['Tabel 1 als CSV', 'Tabel 2 als CSV', 'Tabel 3 als CSV', 'Tabel 4 als CSV'])
  })

  it('geeft een tussenstap de extra regel boven het voorbehoud, een tabel van het antwoord niet', async () => {
    const download = vi.fn().mockResolvedValue(null)
    const voorbehoud = ['Uitgangspunt: HU, voltijd.']
    const knoppen = render({ tools: TOOLS, citaties: CITATIES, download, voorbehoud })
    await act(async () => knoppen[0].click())
    await act(async () => knoppen[2].click())
    expect(download.mock.calls).toEqual([
      ['analyse:2', voorbehoud],
      ['duo:p01hoinges:0:sel1', [TUSSENSTAP_REGEL, ...voorbehoud]],
    ])
  })

  it('de CSV van een tussenstap begint met de regel "# Tussenstap"; de andere #-regels blijven', async () => {
    const server = '\uFEFF# bron: DUO, dataset p01hoinges\nJAAR;AANTAL\n2024;1100'
    vi.stubGlobal('fetch', vi.fn(async () => new Response(server, {
      headers: { 'Content-Disposition': 'attachment; filename="x.csv"' },
    })))
    const blobs = []
    URL.createObjectURL = vi.fn(b => { blobs.push(b); return 'blob:x' })
    URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const knoppen = render({ tools: TOOLS, citaties: CITATIES, voorbehoud: ['Uitgangspunt: HU, voltijd.'] })
    await act(async () => knoppen[2].click())
    await act(async () => knoppen[0].click())
    click.mockRestore()
    const [tussenstap, tabel] = await Promise.all(blobs.map(b => b.text()))
    expect(tussenstap.replace(/^\uFEFF/, '').split('\n').slice(0, 3)).toEqual([
      '# Tussenstap: de getallen in deze tabel staan niet in het antwoord. Het Uitgangspunt hieronder hoort bij het antwoord.',
      '# Uitgangspunt: HU, voltijd.',
      '# bron: DUO, dataset p01hoinges',
    ])
    expect(tussenstap).toContain('JAAR;AANTAL\n2024;1100')
    expect(tabel).not.toContain('Tussenstap')
    expect(tabel.replace(/^\uFEFF/, '').split('\n')[0]).toBe('# Uitgangspunt: HU, voltijd.')
  })
})
