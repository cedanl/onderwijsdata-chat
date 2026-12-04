import { describe, it, expect } from 'vitest'
import { conversationMarkdown } from '../conversationExport'
import { figuurBeschrijving } from '../figuurBeschrijving'
import { figuurTitel } from '../figuurTabel'

// Een staafdiagram met titel, zoals tools/plot.py hem stuurt; het label is dat van de toolstap.
const FIGUUR = {
  data: [{ type: 'bar', x: ['2023', '2024'], y: [36000, 38000], name: 'HU' }],
  layout: { title: { text: 'Studenten per jaar' }, xaxis: { title: { text: 'Jaar' } }, yaxis: { title: { text: 'Aantal' } } },
}

const SNIPPET = "import pandas as pd\ndf = pd.read_csv('https://duo.nl/p01hoinges.csv')"

const GESPREK = [
  { role: 'user', content: 'Hoeveel studenten heeft de HU?' },
  {
    role: 'assistant', content: 'De HU had **38.000** studenten.', done: true,
    tussentekst: ['We need to capture the result from previous run_analysis.'],
    controle: ['het jaar 2025 staat niet in de data'],
    tools: [
      { name: 'get_duo_data', label: 'Data opgehaald', done: true, snippet: SNIPPET },
      { name: 'query_data', label: 'Data gefilterd', done: true, status: 'empty', statusLabel: 'Filter leverde 0 rijen op', snippet: 'df[df.X == 1]' },
      { name: 'search_catalog', label: 'Catalogus doorzocht', done: true, snippet: null },
    ],
  },
  { role: 'assistant', content: '', figures: [{ label: 'Grafiek aangemaakt', json: JSON.stringify(FIGUUR) }], done: true },
  { role: 'user', content: 'En de HAN?' },
  { role: 'assistant', content: 'Er ging iets mis.', isError: true, done: true },
]

const md = opties => conversationMarkdown(GESPREK, { datum: '5 oktober 2026', ...opties })

describe('conversationMarkdown (#366)', () => {
  it('begint met de titel uit de eerste vraag en de exportdatum', () => {
    const [titel, , datum] = md().split('\n')
    expect(titel).toBe('# Hoeveel studenten heeft de HU?')
    expect(datum).toBe('Geëxporteerd uit openEDUdata+ op 5 oktober 2026.')
  })

  it('zet vraag en antwoord onder elkaar, het antwoord als markdown', () => {
    const tekst = md()
    expect(tekst).toContain('## Vraag 1\n\nHoeveel studenten heeft de HU?')
    expect(tekst).toContain('### Antwoord\n\nDe HU had **38.000** studenten.')
    expect(tekst).toContain('## Vraag 2\n\nEn de HAN?')
  })

  it('laat tekst uit de toolronden buiten het antwoord (#393)', () => {
    expect(md()).not.toContain('We need to capture')
  })

  it('geeft per stap het label en de code die hem reproduceert', () => {
    const tekst = md()
    expect(tekst).toContain('1. Data opgehaald')
    expect(tekst).toContain('```python\n' + SNIPPET + '\n```')
    expect(tekst).toContain('Catalogus doorzocht')
  })

  it('laat de snippets weg als dat gevraagd is', () => {
    const tekst = md({ snippets: false })
    expect(tekst).toContain('1. Data opgehaald')
    expect(tekst).not.toContain('```python')
  })

  it('houdt de controle van de server en de grafieken erin', () => {
    const tekst = md()
    expect(tekst).toContain('> Let op: het jaar 2025 staat niet in de data')
    expect(tekst).toContain('Grafiek: Studenten per jaar')
  })

  it('noemt een grafiek bij haar titel en daaronder haar beschrijving, niet bij het label van de stap', () => {
    const tekst = md()
    const titel = figuurTitel(FIGUUR.layout)
    const beschrijving = figuurBeschrijving(FIGUUR)
    expect(titel).toBe('Studenten per jaar')
    expect(beschrijving).toContain('Staafdiagram')
    expect(tekst).toContain(`**Grafiek: ${titel}**\n\n${beschrijving}`)
    expect(tekst).not.toContain('Grafiek aangemaakt')
  })

  it('valt bij een grafiek zonder titel terug op de beschrijving', () => {
    const zonderTitel = { ...FIGUUR, layout: { xaxis: FIGUUR.layout.xaxis } }
    const tekst = conversationMarkdown([
      { role: 'user', content: 'Vraag' },
      { role: 'assistant', content: '', figures: [{ label: 'Grafiek aangemaakt', json: JSON.stringify(zonderTitel) }], done: true },
    ], { datum: '5 oktober 2026' })
    expect(tekst).toContain(figuurBeschrijving(zonderTitel))
    expect(tekst).not.toContain('Grafiek aangemaakt')
    expect(tekst).not.toContain('**Grafiek:')
  })

  it('laat mislukte stappen en foutmeldingen standaard weg', () => {
    const tekst = md()
    expect(tekst).not.toContain('Data gefilterd')
    expect(tekst).not.toContain('Er ging iets mis.')
  })

  it('neemt ze op met de foutentoggle, met wat er misging', () => {
    const tekst = md({ fouten: true })
    expect(tekst).toContain('Data gefilterd (Filter leverde 0 rijen op)')
    expect(tekst).toContain('Er ging iets mis.')
  })

  it('nummert de stappen door zonder gat als er een wegvalt', () => {
    const stappen = md({ snippets: false }).split('\n').filter(r => /^\d+\. /.test(r))
    expect(stappen).toEqual(['1. Data opgehaald', '2. Catalogus doorzocht'])
  })
})

// #640: a call the scope boundary refused counts as a failed step, written by its outcome only.
describe('conversationMarkdown met een geweigerde opvraag (#640)', () => {
  const gesprek = tools => [
    { role: 'user', content: 'Hoeveel leerlingen in groep 8?' },
    { role: 'assistant', content: 'De chat werkt alleen voor mbo, hbo en wo.', done: true, tools },
  ]
  const geweigerd = {
    name: 'get_cbs_data', label: 'CBS data opgehaald', done: true, status: 'buiten_scope',
    statusLabel: 'CBS-opvraag geweigerd (buiten scope)', snippet: null,
  }
  const zoeken = { name: 'search_catalog', label: 'Catalogus doorzocht', done: true, snippet: null }
  const stappen = (tools, opties) => conversationMarkdown(gesprek(tools), { datum: '20 oktober 2026', ...opties })
    .split('\n').filter(r => /^\d+\. /.test(r))

  it('laat de geweigerde stap standaard weg', () => {
    expect(stappen([zoeken, geweigerd])).toEqual(['1. Catalogus doorzocht'])
  })

  it('noemt hem met de foutentoggle alleen naar zijn uitkomst', () => {
    expect(stappen([zoeken, geweigerd], { fouten: true }))
      .toEqual(['1. Catalogus doorzocht', '2. CBS-opvraag geweigerd (buiten scope)'])
  })

  it('houdt een opgeslagen stap zonder uitkomst bij zijn oude label', () => {
    const oud = { name: 'get_cbs_data', label: 'CBS data opgehaald', done: true, snippet: null }
    expect(stappen([zoeken, oud])).toEqual(['1. Catalogus doorzocht', '2. CBS data opgehaald'])
  })
})

describe('conversationMarkdown na een correctie (#398)', () => {
  const GECORRIGEERD = [
    { role: 'user', content: 'Hoeveel eerstejaars?' },
    {
      role: 'assistant', content: 'Het zijn er 36.201.', done: true,
      vervangen: [{ tekst: 'Het zijn er 99.\nDat is veel.', naStap: 2 }],
      tools: [
        { name: 'search_catalog', label: 'Catalogus doorzocht', done: true },
        { name: 'get_duo_data', label: 'Data opgehaald', done: true },
        { name: 'compute_kpi', label: 'KPI berekend', done: true },
      ],
    },
  ]
  const tekst = conversationMarkdown(GECORRIGEERD, { datum: '6 oktober 2026', snippets: false })

  it('neemt de ingetrokken tekst op, gemarkeerd', () => {
    expect(tekst).toContain('> **Ingetrokken na controle:**\n> Het zijn er 99.\n> Dat is veel.')
    expect(tekst.indexOf('Ingetrokken')).toBeLessThan(tekst.indexOf('### Antwoord'))
  })

  it('houdt de oorspronkelijke stappen en markeert wat na de correctie kwam', () => {
    const stappen = tekst.split('\n').filter(r => /^\d+\. /.test(r))
    expect(stappen).toEqual(['1. Catalogus doorzocht', '2. Data opgehaald', '3. KPI berekend (na de correctie)'])
  })
})

describe('conversationMarkdown met bronnen van de server (#416)', () => {
  it('zet de bronnenlijst onder het antwoord', () => {
    const bron = 'DUO · Ingeschrevenen hoger onderwijs, 2024/25 (p01hoinges)'
    const gesprek = [
      { role: 'user', content: 'Hoeveel studenten heeft de HU?' },
      { role: 'assistant', content: 'De HU had **38.000** studenten.', done: true, bronnen: [bron] },
    ]
    expect(conversationMarkdown(gesprek, { datum: '9 oktober 2026' })).toContain(
      `### Antwoord\n\nDe HU had **38.000** studenten.\n\n**Bronnen**\n- ${bron}`,
    )
  })
})

describe('conversationMarkdown: herkomst (#713)', () => {
  const MANIFEST = {
    model: 'azure_ai/claude-sonnet-5-5', model_naam: 'Claude Sonnet 5.5', sampling: { seed_toegepast: false },
    prompt_hash: 'abc123def456', catalogus: 'bd4942907ddd', app: '2.5.0',
    data_as_of: [
      { bron: 'cbs', dataset: '85423NED', laatste_update: '2026-09-15', periodestatus: ['Voorlopig'] },
      { bron: 'duo', dataset: 'p01hoinges', herladen_op: '11-10-2026' },
    ],
  }
  const metManifest = manifest => [
    { role: 'user', content: 'Hoeveel?' },
    { role: 'assistant', content: 'Zoveel.', done: true, manifest, tools: [] },
  ]
  const export_ = manifest => conversationMarkdown(metManifest(manifest), { datum: '5 oktober 2026' })

  it('zet onder een antwoord met manifest een blok Herkomst met model, versies en dataversie', () => {
    const tekst = export_(MANIFEST)

    expect(tekst).toContain('#### Herkomst')
    expect(tekst).toContain('Verantwoording: model Claude Sonnet 5.5 · seed niet toegepast · prompt abc123def456 · catalogus bd4942907ddd · app 2.5.0')
    expect(tekst).toContain('Dataversie: CBS 85423NED (bijgewerkt 2026-09-15, status Voorlopig) · DUO p01hoinges (herladen 11-10-2026)')
  })

  it('noemt ook in de gespreksexport de commit kort na de appversie (#1123)', () => {
    expect(export_({ ...MANIFEST, commit: '7d3488aa' })).toContain('catalogus bd4942907ddd · app 2.5.0 (commit 7d3488aa)')
  })

  // #715/#717: de hashes stonden in het manifest, maar niet in de leesregel van export en rapport.
  it('noemt de inhoudshash van een CBS-tabel en de md5 van een DUO-bestand in de dataversie', () => {
    const tekst = export_({
      ...MANIFEST,
      data_as_of: [
        { bron: 'cbs', dataset: '85423NED', inhoudshash: ['3f2a9c01be77'] },
        { bron: 'duo', dataset: 'p01hoinges', bronhash: ['9e107d9d372bb6826bd81d3542a419d6'] },
      ],
    })

    expect(tekst).toContain('Dataversie: CBS 85423NED (inhoud 3f2a9c01be77) · DUO p01hoinges (md5 9e107d9d372bb6826bd81d3542a419d6)')
  })

  it('noemt de dataversie niet als er geen data achter het antwoord zit', () => {
    const tekst = export_({ ...MANIFEST, data_as_of: [] })

    expect(tekst).toContain('Verantwoording:')
    expect(tekst).not.toContain('Dataversie:')
  })

  it('heeft geen blok Herkomst zonder manifest, zoals bij een gesprek dat uit de database is teruggezet', () => {
    expect(export_(undefined)).not.toContain('Herkomst')
  })

  it('zet geen vraag- of antwoordtekst in het blok: alleen herkomst', () => {
    const blok = export_(MANIFEST).split('#### Herkomst')[1]

    expect(blok).not.toContain('Zoveel.')
    expect(blok).not.toContain('Hoeveel?')
  })
})
