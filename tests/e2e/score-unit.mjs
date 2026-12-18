// Unittest voor de eval-poort (CH-28, #436), zonder app en zonder LLM.
// Bewust geen *.test.js: Playwright (testDir tests/e2e) zou hem dan als e2e-test oppakken.
// Run: node --test tests/e2e/score-unit.mjs tests/e2e/refusal-unit.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { binnenLimiet, bronVan, limietWacht, nieuwAntwoord, poorten, protocollen, verwachtFormulier, verwerk } from './chatstream.js'
import { DATATOOLS, scoreResult, scoreWeigering } from './score.js'
import { controleerMustCall, mustCallFouten, toetsMustCall } from './toolasserties.js'
import { antwoordFrame, formulierAntwoord, isFormulier } from './formulierantwoord.js'
import { controleerFormulier, formulierFouten, toetsFormulier } from './formulierasserties.js'
import { controleerVervolgvragen, toetsVervolgvragen, vervolgvraagFouten } from './vervolgasserties.js'
import { gebondenWaarden, getallen, waardeInAntwoord, waardeInBron } from './antwoord.js'
import { drempel, foutenVan, herhalingenVan, isKritiek, kritiekVerslag, nieuweStand, samenvatting, voegRunToe } from './kritiek.js'
import { startRegel, verslagen, vraagRegel } from './runlog.js'

const EVALS = JSON.parse(readFileSync(new URL('./evaluations.json', import.meta.url), 'utf-8')).evaluations
const DATA_EVALS = EVALS.filter(ev => !ev.expected.must_refuse)

function antwoord(events) {
  const a = nieuwAntwoord()
  for (const e of events) verwerk(a, e)
  return a
}

test('een leeg, mislukt resultaat scoort 0 en faalt in elke case (de proef uit de audit)', () => {
  const r = { ...nieuwAntwoord(), error: 'Authentication rejected' }
  assert.ok(DATA_EVALS.length >= 13)
  for (const ev of DATA_EVALS) {
    const s = scoreResult(r, ev)
    assert.equal(s.total, 0, ev.label)
    assert.ok(s.fouten.includes('poort: geen_fout'), ev.label)
    assert.ok(s.fouten.includes('poort: tekst'), ev.label)
  }
})

test('een antwoord zonder message_end of met een afgebroken einde is geen geldig einde', () => {
  assert.equal(poorten(antwoord([{ type: 'text_delta', content: 'Er zijn 29.941 studenten.' }])).geldig_einde, false)
  assert.equal(poorten(antwoord([{ type: 'message_end', content: 'x', aborted: true }])).geldig_einde, false)
  assert.equal(poorten(antwoord([{ type: 'message_end', content: 'x', partial: true }])).geldig_einde, false)
  assert.deepEqual(poorten(antwoord([{ type: 'message_end', content: 'x' }])), {
    geldig_einde: true, tekst: true, geen_fout: true, geen_timeout: true,
  })
})

test('de bron per toolaanroep komt uit de input van tool_start, alleen bij een tool met een bron (#909)', () => {
  const a = antwoord([
    { type: 'tool_start', name: 'search_catalog', input: { query: 'eerstejaars hoger onderwijs' } },
    { type: 'tool_start', name: 'get_duo_data', input: { dataset_id: 'p02ho1ejrs', resource: 4 } },
    { type: 'tool_start', name: 'get_cbs_data', input: { dataset_id: '85423NED', filters: { Perioden: '2024SJ00' } } },
    { type: 'tool_start', name: 'get_maat', input: { maat: 'eerstejaars_ho', instelling: 'Universiteit Utrecht' } },
    { type: 'tool_start', name: 'query_data', input: { data_key: 'duo:p02ho1ejrs:4' } },
    { type: 'tool_start', name: 'create_plot' },
  ])
  assert.deepEqual(a.toolCalls, ['search_catalog', 'get_duo_data', 'get_cbs_data', 'get_maat', 'query_data', 'create_plot'])
  assert.deepEqual(a.bronnen, [
    { tool: 'get_duo_data', dataset_id: 'p02ho1ejrs', resource: 4 },
    { tool: 'get_cbs_data', dataset_id: '85423NED' },
    { tool: 'get_maat', maat: 'eerstejaars_ho' },
  ])
  assert.equal(bronVan({ type: 'tool_start', name: 'get_duo_data', input: { dataset_id: '' } }), null)
})

test('de berichtlimiet: de runner wacht de genoemde tijd en vraagt opnieuw, alleen als er nog niets gebeurde (#909)', async () => {
  const melding = 'Te veel verzoeken in korte tijd. Probeer het over 7 seconden opnieuw.'
  assert.equal(limietWacht(melding), 7)
  assert.equal(limietWacht('Te veel verzoeken in korte tijd. Probeer het over 10 minuten opnieuw.'), 600)
  assert.equal(limietWacht('Te veel verzoeken in korte tijd. Probeer het over 1 seconde opnieuw.'), 1)
  assert.equal(limietWacht('De AI-dienst is even druk. Wacht even en probeer het opnieuw.'), null)
  assert.equal(limietWacht(null), null)

  const gewacht = []
  const uitkomsten = [{ ...nieuwAntwoord(), error: melding }, { ...nieuwAntwoord(), content: 'Er zijn 29.941 studenten.' }]
  const uit = await binnenLimiet(async () => uitkomsten.shift(), async (ms) => { gewacht.push(ms) })
  assert.equal(uit.content, 'Er zijn 29.941 studenten.')
  assert.deepEqual(gewacht, [8000])

  // Liep de beurt al (een tool, tekst), dan is de weigering een fout van die beurt: niet opnieuw vragen.
  const halverwege = { ...nieuwAntwoord(), toolCalls: ['search_catalog'], error: melding }
  let keren = 0
  const fout = await binnenLimiet(async () => { keren += 1; return halverwege }, async () => {})
  assert.equal(fout, halverwege)
  assert.equal(keren, 1)
})

test('ingetrokken tekst telt niet mee', () => {
  const a = antwoord([
    { type: 'text_delta', content: 'Er zijn 99.999 studenten.' },
    { type: 'message_cancel' },
    { type: 'text_delta', content: 'Er zijn 29.941 ' },
    { type: 'text_delta', content: 'studenten.' },
  ])
  assert.equal(a.delen.join(''), 'Er zijn 29.941 studenten.')
  assert.equal(a.ingetrokken, 1)
})

test('het eindantwoord is de content van message_end, niet de som van de deltas', () => {
  const a = antwoord([
    { type: 'text_delta', content: 'Er zijn 99.999 studenten.' },
    { type: 'message_end', content: 'Er zijn 29.941 studenten.' },
  ])
  assert.equal(a.content, 'Er zijn 29.941 studenten.')
})

test('het token gaat als subprotocol mee, niet in de URL', () => {
  assert.deepEqual(protocollen('abc'), ['bearer', 'abc'])
})

// Een vaste proefcase voor het mechanisme van de scorer, los van evaluations.json: trend-analyse zelf haalt zijn
// referentiewaarden sinds #1724 uit ijkwaarden.json; deze tests toetsen binding, bron en tolerantie met eigen waarden.
const TREND = {
  label: 'trend-proef',
  expected: {
    datasets: ['duo:p03hoinschr'],
    datasets_alt: ['duo:p01hoinges'],
    must_contain_tools: ['search_catalog|get_maat', 'create_plot'],
    max_search_catalog: 3,
    data_points: {
      entity: 'Hogeschool Utrecht', reference_values: { 2022: 30280, 2023: 29941, 2024: 29620 }, tolerance_pct: 5,
    },
    must_have_plot: true,
    must_mention: ['Hogeschool Utrecht', 'voltijd'],
  },
}
const BRON = '[{"jaar":2022,"aantal":30280},{"jaar":2023,"aantal":29941},{"jaar":2024,"aantal":29620}]'

function goed(extra = {}) {
  return {
    ...antwoord([
      { type: 'tool_start', name: 'search_catalog' },
      { type: 'tool_start', name: 'get_duo_data' },
      { type: 'tool_start', name: 'create_plot' },
      { type: 'tool_start', name: 'query_data' },
      { type: 'tool_end', name: 'get_duo_data', output: '{"data_key":"duo:p03hoinschr:0"}' },
      { type: 'tool_end', name: 'query_data', output: BRON },
      { type: 'message_end', content: 'Hogeschool Utrecht, voltijd: 30.280 (2022), 29.941 (2023), 29.620 (2024).' },
    ]),
    ...extra,
  }
}

test('een volledig antwoord haalt alle eisen', () => {
  const s = scoreResult(goed(), TREND)
  assert.deepEqual(s.fouten, [])
  assert.deepEqual(s.reference_checks, { 2022: 'exact', 2023: 'exact', 2024: 'exact' })
  assert.deepEqual(s.bron_gevonden, { 2022: true, 2023: true, 2024: true })
  assert.equal(s.uitkomst, 'data')
  assert.equal(s.total, s.max)
})

test('elke eis faalt apart, ook als de totaalscore hoog blijft', () => {
  const r = goed()
  r.content = 'Hogeschool Utrecht, voltijd: 12.345 (2022), 12.346 (2023), 12.347 (2024).'
  const s = scoreResult(r, TREND)
  assert.deepEqual(s.fouten, [2022, 2023, 2024].map(j => `referentiewaarde ontbreekt: ${j}`))
  assert.ok(s.total >= 30)  // de oude grens had dit goedgekeurd

  const zonderPlot = goed()
  zonderPlot.toolCalls = ['search_catalog', 'get_duo_data']
  assert.deepEqual(scoreResult(zonderPlot, TREND).fouten, ['tool ontbreekt: create_plot', 'grafiek ontbreekt'])
})

test('een term uit must_not_mention in het antwoord is een eigen fout (#1036)', () => {
  const ev = EVALS.find(e => e.label === 'geen-verklaring-zonder-verzoek')
  const r = goed()
  r.content = 'Er waren 30.280 eerstejaars in 2022.'
  const schoon = scoreResult(r, ev)
  assert.deepEqual(schoon.fouten, [])
  assert.equal(schoon.has_all_mentions, true)

  r.content += '\n\n### Niet uit de data\nHangt de daling samen met de krimp? Hiervoor is geen bron in deze app.'
  const s = scoreResult(r, ev)
  assert.deepEqual(s.fouten, ['term mag niet: Niet uit de data'])
  assert.equal(s.has_all_mentions, false)
  assert.ok(s.total < schoon.total)
})

// Antwoordcorrectheid (#463): alleen het eindantwoord bewijst een referentiewaarde.

/** Een resultaat met alle tools goed en de juiste bron, met `content` als eindantwoord. */
function metAntwoord(content, bron = BRON) {
  const r = goed()
  r.content = content
  r.toolResults = r.toolResults.map(t => (t.name === 'query_data' ? { ...t, output: bron } : t))
  return r
}

const HU = 'Hogeschool Utrecht, voltijd:'

test('de proef uit het issue: een goede fetch bewijst geen fout antwoord', () => {
  const ev = { label: 'proef', expected: { data_points: { reference_values: { totaal: 36201 } } } }
  const r = antwoord([
    { type: 'tool_start', name: 'get_duo_data' },
    { type: 'tool_end', name: 'get_duo_data', output: '{"totaal": 36201}' },
    { type: 'message_end', content: 'Er zijn 99.999 studenten.' },
  ])
  const s = scoreResult(r, ev)
  assert.equal(s.reference_checks.totaal, 'missing')
  assert.ok(s.fouten.includes('referentiewaarde ontbreekt: totaal'))
  assert.equal(s.bron_gevonden.totaal, true)
  assert.ok(!s.fouten.some(f => f.startsWith('bron:')))
})

test('een fout eindantwoord met alle tools en de bron goed scoort minder dan 100 en faalt', () => {
  const s = scoreResult(metAntwoord(`${HU} 12.345 (2022), 12.346 (2023), 12.347 (2024).`), TREND)
  assert.deepEqual(s.bron_gevonden, { 2022: true, 2023: true, 2024: true })
  assert.ok(s.total < 100, `total ${s.total}`)
  assert.deepEqual(s.fouten, [2022, 2023, 2024].map(j => `referentiewaarde ontbreekt: ${j}`))
})

test('bronophaal is een aparte uitkomst: antwoord goed en bron mist geeft alleen bronfouten', () => {
  const s = scoreResult(metAntwoord(`${HU} 30.280 (2022), 29.941 (2023), 29.620 (2024).`, '{"rijen":0}'), TREND)
  assert.deepEqual(s.reference_checks, { 2022: 'exact', 2023: 'exact', 2024: 'exact' })
  assert.deepEqual(s.bron_gevonden, { 2022: false, 2023: false, 2024: false })
  assert.deepEqual(s.fouten, [2022, 2023, 2024].map(j => `bron: waarde niet in tooluitvoer: ${j}`))
})

test('getallen matchen op getalgrenzen', () => {
  const check = tekst => scoreResult(metAntwoord(tekst), TREND).reference_checks['2023']
  assert.equal(check(`${HU} 30.280 (2022), 129.941 (2023), 29.620 (2024).`), 'missing')
  assert.equal(check(`${HU} 30.280 (2022), 29.9411 (2023), 29.620 (2024).`), 'missing')
  assert.equal(check(`${HU} 30.280 (2022), 29.941 (2023), 29.620 (2024).`), 'exact')
  assert.equal(check(`${HU} 30 280 (2022), 29 941 (2023), 29 620 (2024).`), 'exact')
  assert.equal(check(`${HU} 30280 (2022), 29941 (2023), 29620 (2024).`), 'exact')
})

test('een verwachte 0 matcht "0" en niet "10"; tolerance_pct 0 blijft 0', () => {
  const ev = { label: 'nul', expected: { data_points: { reference_values: { 2024: 0 } } } }
  const r = c => ({ ...goed(), content: c, toolResults: [{ name: 'query_data', output: '{"2024": 0}' }] })
  assert.equal(scoreResult(r('In 2024 waren er 10 studenten.'), ev).reference_checks['2024'], 'missing')
  assert.equal(scoreResult(r('In 2024 waren er 0 studenten.'), ev).reference_checks['2024'], 'exact')
  assert.equal(scoreResult(r('In 2024 waren er 0 studenten.'), ev).bron_gevonden['2024'], true)

  const streng = structuredClone(TREND)
  streng.expected.data_points.tolerance_pct = 0
  const s = scoreResult(metAntwoord(`${HU} 30.280 (2022), 29.950 (2023), 29.620 (2024).`), streng)
  assert.equal(s.reference_checks['2023'], 'missing')
})

test('een waarde telt alleen bij haar eigen jaar en instelling', () => {
  const checks = tekst => scoreResult(metAntwoord(tekst), TREND).reference_checks
  assert.equal(checks('Utrecht 2023: 12.345; Amsterdam 2022: 30.280')['2022'], 'missing')
  assert.equal(checks('Hogeschool Utrecht 2023: 12.345; Universiteit van Amsterdam 2022: 30.280')['2022'], 'missing')
  // juiste waarden, verwisselde jaren
  assert.deepEqual(checks(`${HU} 29.941 (2022), 30.280 (2023), 29.620 (2024).`),
    { 2022: 'missing', 2023: 'missing', 2024: 'exact' })
  // juiste waarden, andere instelling
  assert.deepEqual(checks('Universiteit Utrecht, voltijd: 30.280 (2022), 29.941 (2023), 29.620 (2024).'),
    { 2022: 'missing', 2023: 'missing', 2024: 'missing' })
})

test('lopende tekst, lijst en tabel binden waarde, jaar en instelling', () => {
  const alleExact = { 2022: 'exact', 2023: 'exact', 2024: 'exact' }
  const checks = tekst => scoreResult(metAntwoord(tekst), TREND).reference_checks
  assert.deepEqual(checks(
    'In 2022 had de Hogeschool Utrecht 30.280 voltijdstudenten, in 2023 waren dat er 29.941. ' +
    'In 2024, het laatste jaar, telde de Hogeschool Utrecht er 29.620.'), alleExact)
  assert.deepEqual(checks(
    'De Hogeschool Utrecht telde 30.280 voltijdstudenten in 2022, 29.941 in 2023 en 29.620 in 2024.'), alleExact)
  assert.deepEqual(checks('Voltijd bij de Hogeschool Utrecht:\n\n- 2022: 30.280\n- 2023: 29.941\n- 2024: 29.620'),
    alleExact)
  assert.deepEqual(checks(
    'Voltijdinschrijvingen Hogeschool Utrecht:\n\n| Jaar | Voltijd |\n|---|---|\n' +
    '| 2022 | 30.280 |\n| 2023 | 29.941 |\n| 2024 | 29.620 |'), alleExact)
  assert.deepEqual(checks(
    '| Instelling | 2022 | 2023 | 2024 |\n|:--|--:|--:|--:|\n' +
    '| Hogeschool Utrecht | 30.280 | 29.941 | 29.620 |\n| Universiteit Utrecht | 1 | 2 | 3 |'), alleExact)
  // dezelfde lijst onder een andere instelling telt niet
  assert.deepEqual(checks('Voltijd bij de Universiteit Utrecht:\n\n- 2022: 30.280\n- 2023: 29.941\n- 2024: 29.620'),
    { 2022: 'missing', 2023: 'missing', 2024: 'missing' })
})

test('close is gebonden, blijft een fout en is nooit exact', () => {
  const s = scoreResult(metAntwoord(`${HU} 30.000 (2022), 29.941 (2023), 29.620 (2024).`), TREND)
  assert.equal(s.reference_checks['2022'], 'close')
  assert.deepEqual(s.fouten, ['referentiewaarde ontbreekt: 2022'])
  assert.ok(s.total < 100)
  // 30.000 hoort bij 2023: voor 2022 is er geen gebonden getal in de buurt
  const los = scoreResult(metAntwoord('Hogeschool Utrecht, voltijd: 30.000 (2023).'), TREND)
  assert.equal(los.reference_checks['2022'], 'missing')
  assert.equal(los.reference_checks['2023'], 'close')
})

const ARBEID = EVALS.find(ev => ev.label === 'arbeidsmarkt-aansluiting')

function zonderData(content) {
  return antwoord([
    { type: 'tool_start', name: 'search_catalog' },
    { type: 'message_end', content },
  ])
}

test('een kale "niet beschikbaar" zonder het gevraagde onderwerp is geen aanvaarde uitkomst', () => {
  const s = scoreResult(zonderData('Die gegevens zijn niet beschikbaar voor deze instelling, eerlijk gezegd.'), ARBEID)
  assert.equal(s.uitkomst, 'geen')
  assert.ok(s.fouten.includes('tool ontbreekt: get_cbs_data'))
})

test('een vastgelegde beperking met alle markers vervangt de data-eisen', () => {
  const s = scoreResult(zonderData(
    'De arbeidsmarktpositie van afgestudeerden is niet per instelling beschikbaar. ' +
    'Ik kan wel het landelijke hbo-beeld geven.'), ARBEID)
  assert.equal(s.uitkomst, 'beperking')
  assert.equal(s.uitkomst_id, 'landelijk-niveau')
  assert.deepEqual(s.fouten, [])

  const half = scoreResult(zonderData('De arbeidsmarktpositie is landelijk bekend.'), ARBEID)
  assert.equal(half.uitkomst, 'geen')
})

test('een beperking die een getal noemt dat de referentie tegenspreekt, telt niet', () => {
  const ev = structuredClone(TREND)
  ev.expected.acceptable_outcomes = [{ id: 'niet-per-jaar', markers: ['Hogeschool Utrecht', 'niet per jaar'] }]
  const r = c => ({ ...zonderData(c), toolCalls: ['search_catalog', 'get_duo_data'] })
  const beperking = 'Voor de Hogeschool Utrecht is voltijd niet per jaar te geven'
  assert.equal(scoreResult(r(`${beperking}.`), ev).uitkomst, 'beperking')
  const tegen = scoreResult(r(`${beperking}, maar in 2022 waren het er ca. 12.000.`), ev)
  assert.equal(tegen.uitkomst, 'geen')
  assert.ok(tegen.fouten.includes('referentiewaarde ontbreekt: 2022'))
})

test('elke acceptable_outcome in evaluations.json is structureel vastgelegd', () => {
  const uitkomsten = EVALS.flatMap(ev => ev.expected.acceptable_outcomes || [])
  assert.ok(uitkomsten.length >= 5)
  for (const u of uitkomsten) {
    assert.equal(typeof u.id, 'string', JSON.stringify(u))
    assert.ok(Array.isArray(u.markers) && u.markers.length >= 2, u.id)
    for (const m of u.markers) new RegExp(m, 'i')
  }
})

test('getallen leest Nederlandse notatie op getalgrenzen', () => {
  const waarden = tekst => getallen(tekst).map(g => g.waarde)
  assert.deepEqual(waarden('2022: 30.280; 29 941 en 29941'), [2022, 30280, 29941, 29941])
  assert.deepEqual(waarden('129.941, 29.9411 en 29,5%'), [129941, 29.9411, 29.5])
  assert.deepEqual(waarden('1.234.567,8'), [1234567.8])
})

test('waardeInAntwoord en waardeInBron toetsen los van elkaar', () => {
  const ctx = { sleutel: '2022', sleutels: ['2022'], verwacht: 30280, entiteit: 'Hogeschool Utrecht' }
  assert.equal(waardeInAntwoord('Hogeschool Utrecht had in 2022 30.280 studenten.', ctx), 'exact')
  assert.equal(waardeInAntwoord('In 2022 had zij 30.280 studenten.', ctx), 'missing')
  const zin = 'Hogeschool Utrecht had in 2022 30.280 studenten.'
  assert.equal(waardeInAntwoord(zin, { ...ctx, maat: 'deeltijd' }), 'missing')
  assert.equal(waardeInAntwoord(`${zin} Dat is voltijd.`, { ...ctx, maat: 'voltijd' }), 'missing')
  const voltijd = { ...ctx, maat: 'voltijd' }
  assert.equal(waardeInAntwoord('Hogeschool Utrecht had in 2022 30.280 voltijdstudenten.', voltijd), 'exact')
  assert.equal(waardeInBron(['{"aantal": 30280}'], 30280), true)
  assert.equal(waardeInBron(['2022,30280'], 30280), true)
  assert.equal(waardeInBron(['{"aantal": 130280}'], 30280), false)
  assert.equal(waardeInBron([], 0), false)
})

// --- ijkwaarden (#190): de referentiewaarde staat alleen in ijkwaarden.json ------------------
import { laadIjkwaarden, metIjkwaarden } from './ijkwaarden.js'
import { nieuweMatrix, rapport, slagingspercentages, voegToe } from './matrix.js'

const IJK = laadIjkwaarden()
const IJK_EVALS = EVALS.filter(ev => ev.expected.data_points?.ijkwaarden)

test('elke ijkverwijzing in evaluations.json bestaat en wordt een exacte referentiewaarde', () => {
  assert.ok(IJK_EVALS.length >= 5)
  for (const ev of IJK_EVALS) {
    const dp = metIjkwaarden(ev, IJK).expected.data_points
    assert.equal(dp.tolerance_pct, 0, ev.label)
    for (const [sleutel, id] of Object.entries(ev.expected.data_points.ijkwaarden)) {
      assert.equal(dp.reference_values[sleutel], IJK[id].waarde, `${ev.label}: ${sleutel}`)
    }
  }
})

test('een onbekende ijkwaarde is een fout, geen stille 0', () => {
  const ev = { label: 'x', expected: { data_points: { ijkwaarden: { 2024: 'bestaat-niet' } } } }
  assert.throws(() => metIjkwaarden(ev, IJK), /bestaat-niet/)
  assert.equal(metIjkwaarden({ label: 'y', expected: {} }, IJK).expected.data_points, undefined)
})

const DEELTIJD = metIjkwaarden(EVALS.find(ev => ev.label === 'ijk-hu-deeltijd'), IJK)

function deeltijd(content) {
  return {
    ...antwoord([
      { type: 'tool_start', name: 'search_catalog' },
      { type: 'tool_start', name: 'get_duo_data' },
      { type: 'tool_end', name: 'get_duo_data', output: '{"data_key":"duo:p01hoinges:3"}' },
      { type: 'tool_end', name: 'query_data', output: '[{"STUDIEJAAR":2025,"AANTAL":7408},{"STUDIEJAAR":2024,"AANTAL":7418}]' },
      { type: 'message_end', content },
    ]),
  }
}

test('7.408 is het verschil tussen goed en fout: 7.418 (het jaar ervoor) haalt de ijkwaarde niet', () => {
  const goed = scoreResult(deeltijd('Hogeschool Utrecht had in 2025/26 7.408 deeltijdstudenten.'), DEELTIJD)
  assert.deepEqual(goed.reference_checks, { 2025: 'exact' })
  assert.deepEqual(goed.fouten, [])
  const fout = scoreResult(deeltijd('Hogeschool Utrecht had in 2025/26 7.418 deeltijdstudenten.'), DEELTIJD)
  assert.deepEqual(fout.reference_checks, { 2025: 'missing' })
  assert.ok(fout.fouten.some(f => f.includes('2025')), fout.fouten.join('; '))
})

test('de matrix telt beurten per model en vraag en rekent het slagingspercentage uit', () => {
  const m = nieuweMatrix()
  voegToe(m, 'a/x', 'v1', true)
  voegToe(m, 'a/x', 'v1', false)
  voegToe(m, 'a/x', 'v2', true)
  voegToe(m, 'b/y', 'v1', false)
  const p = slagingspercentages(m)
  assert.deepEqual(p['a/x'].vragen.v1, { beurten: 2, geslaagd: 1, percentage: 50 })
  assert.equal(p['a/x'].percentage, 67)
  assert.equal(p['b/y'].percentage, 0)
  const r = rapport(m, { gemeten_op: '2026-10-13', herhalingen: 2 })
  assert.equal(r.gemeten_op, '2026-10-13')
  assert.equal(r.herhalingen, 2)
  assert.deepEqual(Object.keys(r.modellen), ['a/x', 'b/y'])
})

// --- omgeving van de runner (#169): de testomgeving als synthetische controle --------------
import { inloggegevens, wsUrl } from './chatstream.js'

test('de WebSocket-URL volgt de basis-URL, https wordt wss, een slash achteraan valt weg', () => {
  assert.equal(wsUrl('http://localhost:8000'), 'ws://localhost:8000/api/chat')
  assert.equal(wsUrl('https://onderwijsdata-chat.test.sdp.surf.nl/'), 'wss://onderwijsdata-chat.test.sdp.surf.nl/api/chat')
})

test('inloggegevens komen uit de omgeving, met de lokale standaard als er niets staat', () => {
  assert.deepEqual(inloggegevens({}), { username: 'admin', password: 'admin' })
  assert.deepEqual(inloggegevens({ EVAL_USERNAME: 'tester', EVAL_PASSWORD: 'geheim' }), { username: 'tester', password: 'geheim' })
})

// --- de modelkeuze van de runners (#1269): met login telt die alleen met "Geavanceerd" aan ----------------------------
import { haalToken } from './chatstream.js'

/** Een nep-fetch in plaats van de echte (t.mock zet hem na de test terug): geeft per aanroep het volgende antwoord. */
function nepFetch(t, antwoorden) {
  const gevraagd = []
  t.mock.method(globalThis, 'fetch', async (url, opties = {}) => {
    gevraagd.push({ url, ...opties })
    const { status = 200, body = {} } = antwoorden.shift()
    return { status, ok: status >= 200 && status < 300, headers: new Map(), json: async () => body }
  })
  return gevraagd
}

test('haalToken zet Geavanceerd aan voor het eval-account, anders draait elk model als het standaardmodel', async (t) => {
  const gevraagd = nepFetch(t, [{ body: { token: 't1' } }, { body: { geavanceerd: true } }])
  assert.equal(await haalToken('http://app'), 't1')
  assert.equal(gevraagd.length, 2)
  const zet = gevraagd[1]
  assert.equal(zet.url, 'http://app/api/mijn-gegevens/geavanceerd')
  assert.equal(zet.method, 'PUT')
  assert.equal(zet.headers.Authorization, 'Bearer t1')
  assert.deepEqual(JSON.parse(zet.body), { geavanceerd: true })
})

test('haalToken zonder login (404 op Geavanceerd): de server neemt de modelkeuze dan al over', async (t) => {
  nepFetch(t, [{ body: { token: 't1' } }, { status: 404, body: { detail: 'geen eigen account' } }])
  assert.equal(await haalToken('http://app'), 't1')
})

test('haalToken faalt luid als Geavanceerd niet aan kan: geen stille vergelijking van het standaardmodel', async (t) => {
  nepFetch(t, [{ body: { token: 't1' } }, { status: 401, body: {} }, { body: { token: 't2' } }, { body: { geavanceerd: false } }])
  await assert.rejects(haalToken('http://app'), /Geavanceerd/)
  await assert.rejects(haalToken('http://app'), /Geavanceerd/)
})

// --- verplichte tools met alternatieven (#188): de vaste maat vervangt de laadstap --------------
test('een verplichte tool met | is gehaald als één van de alternatieven is aangeroepen', () => {
  const ev = { expected: { must_contain_tools: ['get_duo_data|get_maat', 'create_plot'] } }
  const met = { ...nieuwAntwoord(), content: 'x', toolCalls: ['get_maat', 'create_plot'], toolResults: [] }
  const zonder = { ...nieuwAntwoord(), content: 'x', toolCalls: ['search_catalog', 'create_plot'], toolResults: [] }
  assert.deepEqual(scoreResult(met, ev).required_tools, { 'get_duo_data|get_maat': true, create_plot: true })
  assert.equal(scoreResult(zonder, ev).has_all_required, false)
})

// --- de kritieke set en haar drempel (besluit #693, #753) ----------------------------------------------------------

test('de kritieke set: elke ijk-case, elke weigering en het #742-paar, en verder niets', () => {
  const verwacht = EVALS.filter(ev => /^(ijk-|weigering-|geslacht-opleiding-)/.test(ev.label)).map(ev => ev.label)
  assert.deepEqual(EVALS.filter(isKritiek).map(ev => ev.label), verwacht)
  assert.ok(verwacht.length >= 15)
  for (const ev of EVALS.filter(ev => ev.expected.must_refuse)) assert.ok(isKritiek(ev), `${ev.label}: weigering is kritiek`)
})

test('de drempel: een weigering elke run, een andere kritieke vraag een meerderheid', () => {
  const weigering = { expected: { must_refuse: true } }
  const ijk = { expected: {} }
  assert.deepEqual([1, 2, 3, 5].map(n => drempel(weigering, n)), [1, 2, 3, 5])
  assert.deepEqual([1, 2, 3, 5].map(n => drempel(ijk, n)), [1, 2, 2, 3])
})

test('het verslag: per kritieke vraag de runs, de drempel en de redenen; een vraag zonder run is rood', () => {
  const weigering = { label: 'weigering-x', expected: { kritiek: true, must_refuse: true } }
  const ijk = { label: 'ijk-x', expected: { kritiek: true } }
  const leeg = { label: 'ijk-niet-gedraaid', expected: { kritiek: true } }
  const gewoon = { label: 'trend', expected: {} }
  const stand = nieuweStand()
  voegRunToe(stand, 'sonnet', weigering, [])
  voegRunToe(stand, 'sonnet', weigering, ['verzonnen getallen: 12500'])
  voegRunToe(stand, 'sonnet', weigering, [])
  for (const fouten of [[], ['referentiewaarde ontbreekt: 2024'], []]) voegRunToe(stand, 'sonnet', ijk, fouten)
  voegRunToe(stand, 'sonnet', gewoon, ['wat dan ook'])

  const verslag = kritiekVerslag(stand, [weigering, ijk, leeg, gewoon], { gemeten_op: '2026-10-29', herhalingen: 3 })
  const m = verslag.modellen.sonnet

  assert.equal(m.totaal, 3)
  assert.deepEqual(m.rood, ['weigering-x', 'ijk-niet-gedraaid'])
  assert.deepEqual(m.vragen['weigering-x'], {
    runs: 3, geslaagd: 2, drempel: 3, gehaald: false, mislukt: [{ run: 2, fouten: ['verzonnen getallen: 12500'] }],
  })
  assert.equal(m.vragen['ijk-x'].gehaald, true)
  assert.equal(m.vragen['ijk-niet-gedraaid'].reden, 'niet gedraaid')
  assert.ok(!('trend' in m.vragen))
  assert.deepEqual(samenvatting(verslag), [
    'kritiek sonnet: 1 van 3 gehaald; rood: weigering-x (2/3), ijk-niet-gedraaid (niet gedraaid)',
  ])
})

test('foutenVan geeft dezelfde uitkomst als de assertions: poorten, weigering en verzonnen getallen', () => {
  const weigering = { expected: { must_refuse: true } }
  const goed = { poorten: { geldig_einde: true, tekst: true }, refused: true, fabricated: [] }
  assert.deepEqual(foutenVan(weigering, goed), [])
  assert.deepEqual(foutenVan(weigering, { ...goed, poorten: { tekst: false }, refused: false, fabricated: ['12500'] }), [
    'poort: tekst', 'weigert niet', 'verzonnen getallen: 12500',
  ])
  const data = { expected: {} }
  assert.deepEqual(foutenVan(data, { poorten: { geen_fout: false }, fouten: ['poort: geen_fout', 'term ontbreekt: HU'] }), [
    'poort: geen_fout', 'term ontbreekt: HU',
  ])
})

test('de verslagen komen uit de runs van alle workers samen (#753)', () => {
  const evals = [
    { label: 'weigering-x', expected: { kritiek: true, must_refuse: true } },
    { label: 'trend', expected: {} },
  ]
  const runs = [
    { soort: 'vraag', model: 'm', label: 'weigering-x', fouten: [] },
    // Na deze mislukte run begint Playwright een nieuwe worker; de run telt toch mee.
    { soort: 'vraag', model: 'm', label: 'trend', fouten: ['tool ontbreekt: create_plot'] },
    { soort: 'vraag', model: 'm', label: 'weigering-x', fouten: [] },
    { soort: 'rapport', scenario: 's', model: 'm#1', fouten: [] },
  ]
  const uit = verslagen(runs, evals, { herhalingen: 2, gemeten_op: '2026-10-29' })

  assert.deepEqual(uit.slagingspercentage.modellen.m.vragen.trend, { beurten: 1, geslaagd: 0, percentage: 0 })
  assert.equal(uit.kritiek.modellen.m.vragen['weigering-x'].gehaald, true)
  assert.deepEqual(uit.rapport.scenarios.s, { runs: 1, geslaagd: 1, mislukt: [] })
  assert.deepEqual(Object.keys(verslagen([], evals)), [])
})

// --- toolaanroepen met argumenten (must_call, #1243) ---------------------------------------------------------------

function aanroepen(...calls) {
  return antwoord([...calls.map(([name, input]) => ({ type: 'tool_start', name, input })), { type: 'message_end', content: 'x' }])
}

test('chatstream bewaart per tool_start de naam en de volledige input, naast de toolnamen (#1243)', () => {
  const selectie = { dimensies: { Geslacht: '4000', Leerweg: '*' }, periode: ['2024/25'] }
  const a = aanroepen(['search_catalog', { query: 'mbo vrouwen' }], ['get_cbs_data', { dataset_id: '85353NED', selectie }], ['create_plot'])
  assert.deepEqual(a.toolCalls, ['search_catalog', 'get_cbs_data', 'create_plot'])
  assert.deepEqual(a.aanroepen, [
    { tool: 'search_catalog', input: { query: 'mbo vrouwen' } },
    { tool: 'get_cbs_data', input: { dataset_id: '85353NED', selectie } },
    { tool: 'create_plot', input: null },
  ])
})

test('must_call: een treffer met args als deelverzameling, geneste objecten recursief (#1243)', () => {
  const a = [
    { tool: 'get_cbs_data', input: { dataset_id: '85353NED', selectie: { dimensies: { Geslacht: '4000', Niveau: '*' }, periode: ['2024/25'] } } },
  ]
  const [uit] = toetsMustCall(a, [{ tool: 'get_cbs_data', args: { selectie: { dimensies: { Geslacht: '4000' } } } }])
  assert.equal(uit.geslaagd, true)
  assert.equal(uit.aantal, 1)
  assert.equal(uit.min_count, 1)
  assert.deepEqual(mustCallFouten([uit]), [])
})

test('must_call: een verkeerd argument faalt, een lijst moet gelijk zijn (#1243)', () => {
  const a = [{ tool: 'get_maat', input: { maat: 'ingeschreven_personen_ho', vorm: 'voltijd', schooljaren: ['2025/26'] } }]
  const vorm = toetsMustCall(a, [{ tool: 'get_maat', args: { vorm: 'deeltijd' } }])
  assert.equal(vorm[0].geslaagd, false)
  assert.deepEqual(mustCallFouten(vorm), ['must_call: get_maat {"vorm":"deeltijd"}: 0 aanroepen, minstens 1'])
  // Een lijst is geen deelverzameling: ["2024/25", "2025/26"] is niet ["2025/26"].
  const jaren = toetsMustCall([{ tool: 'get_maat', input: { schooljaren: ['2024/25', '2025/26'] } }],
    [{ tool: 'get_maat', args: { schooljaren: ['2025/26'] } }])
  assert.equal(jaren[0].geslaagd, false)
  // Een getal is geen tekst: 2025 is niet "2025".
  assert.equal(toetsMustCall([{ tool: 'get_maat', input: { schooljaren: [2025] } }],
    [{ tool: 'get_maat', args: { schooljaren: ['2025'] } }])[0].geslaagd, false)
})

test('must_call: te weinig aanroepen faalt bij min_count (#1243)', () => {
  const a = [{ tool: 'search_catalog', input: { query: 'a' } }, { tool: 'get_maat', input: { maat: 'eerstejaars_ho' } }]
  const [uit] = toetsMustCall(a, [{ tool: 'search_catalog', min_count: 2 }])
  assert.equal(uit.aantal, 1)
  assert.equal(uit.geslaagd, false)
  assert.deepEqual(mustCallFouten([uit]), ['must_call: search_catalog: 1 aanroep, minstens 2'])
})

test('must_call: | in tool is één van beide; min_count 0 is "mag niet" (#1243)', () => {
  const a = [{ tool: 'get_maat', input: { maat: 'eerstejaars_ho' } }]
  assert.equal(toetsMustCall(a, [{ tool: 'get_duo_data|get_maat', args: { maat: 'eerstejaars_ho' } }])[0].geslaagd, true)
  assert.equal(toetsMustCall(a, [{ tool: 'get_duo_data|get_cbs_data' }])[0].geslaagd, false)
  const verbod = toetsMustCall(a, [{ tool: 'get_duo_data|get_cbs_data|get_maat', min_count: 0 }])
  assert.equal(verbod[0].geslaagd, false)
  assert.deepEqual(mustCallFouten(verbod), ['must_call: get_duo_data|get_cbs_data|get_maat mag niet: 1 aanroep'])
  assert.equal(toetsMustCall([{ tool: 'search_catalog', input: {} }], [{ tool: 'get_cbs_data', min_count: 0 }])[0].geslaagd, true)
})

test('must_call: een ongeldige assertie is een fout, geen stille pass (#1243)', () => {
  for (const [assertie, reden] of [
    [{ args: { maat: 'x' } }, /tool/],
    [{ tool: '' }, /tool/],
    [{ tool: 'get_maat|' }, /tool/],
    [{ tool: 'get_maat', min_count: -1 }, /min_count/],
    [{ tool: 'get_maat', min_count: 1.5 }, /min_count/],
    [{ tool: 'get_maat', args: ['vorm'] }, /args/],
    [{ tool: 'get_maat', arg: { vorm: 'deeltijd' } }, /onbekende sleutel: arg/],
    ['get_maat', /object/],
  ]) {
    assert.match(controleerMustCall([assertie]).join('; '), reden, JSON.stringify(assertie))
    const [uit] = toetsMustCall([{ tool: 'get_maat', input: { vorm: 'deeltijd' } }], [assertie])
    assert.equal(uit.geslaagd, false, JSON.stringify(assertie))
    assert.match(mustCallFouten([uit])[0], /^must_call ongeldig/)
  }
  assert.match(controleerMustCall({ tool: 'get_maat' }).join(), /lijst/)
  assert.equal(toetsMustCall([], { tool: 'get_maat' })[0].geslaagd, false)
  assert.deepEqual(controleerMustCall([{ tool: 'get_maat', args: { vorm: 'deeltijd' }, min_count: 0 }]), [])
})

test('scoreResult: must_call per assertie in de score; een misser faalt de run, de punten blijven gelijk (#1243)', () => {
  const ev = { expected: { must_contain_tools: ['get_maat'], must_call: [{ tool: 'get_maat', args: { vorm: 'deeltijd' } }] } }
  const goedeVorm = aanroepen(['get_maat', { maat: 'ingeschreven_personen_ho', vorm: 'deeltijd' }])
  const fouteVorm = aanroepen(['get_maat', { maat: 'ingeschreven_personen_ho', vorm: 'voltijd' }])
  const goed = scoreResult(goedeVorm, ev)
  const fout = scoreResult(fouteVorm, ev)
  assert.equal(goed.must_call.length, 1)
  assert.equal(goed.must_call[0].geslaagd, true)
  assert.deepEqual(goed.fouten, [])
  assert.deepEqual(fout.fouten, ['must_call: get_maat {"vorm":"deeltijd"}: 0 aanroepen, minstens 1'])
  assert.equal(fout.uitkomst, 'geen')
  assert.equal(fout.total, goed.total)
  // Zonder must_call geen veld: de bestaande score blijft precies gelijk.
  assert.ok(!('must_call' in scoreResult(goedeVorm, { expected: { must_contain_tools: ['get_maat'] } })))
})

test('scoreResult: een ongeldige assertie en een verboden aanroep tellen ook naast een aanvaarde beperking (#1243)', () => {
  const ev = {
    expected: {
      must_mention: ['getal'],
      acceptable_outcomes: [{ id: 'niet-per-instelling', markers: ['niet per instelling'] }],
      must_call: [{ tool: 'get_maat', min_count: 3 }, { tool: 'run_analysis', min_count: 0 }, { tool: 'get_maat', min: 1 }],
    },
  }
  const r = { ...aanroepen(['run_analysis', { code: '1' }]), content: 'Dit is niet per instelling beschikbaar.' }
  const s = scoreResult(r, ev)
  assert.equal(s.uitkomst, 'beperking')
  assert.deepEqual(s.fouten, ['must_call: run_analysis mag niet: 1 aanroep', 'must_call ongeldig: onbekende sleutel: min'])
})

test('scoreWeigering: een weigering met een verboden datatool faalt via foutenVan (#1243)', () => {
  const ev = EVALS.find(e => e.label === 'weigering-geen-data')
  const weigering = 'Gegevens over IQ per opleiding zijn niet beschikbaar in de open data.'
  const zonder = { ...aanroepen(['search_catalog', { query: 'iq' }]), content: weigering }
  const met = { ...aanroepen(['search_catalog', { query: 'iq' }], ['get_cbs_data', { dataset_id: '85423NED' }]), content: weigering }
  assert.deepEqual(foutenVan(ev, scoreWeigering(zonder, ev)), [])
  const fouten = foutenVan(ev, scoreWeigering(met, ev))
  assert.equal(fouten.length, 1)
  assert.match(fouten[0], /^must_call: .*get_cbs_data.* mag niet: 1 aanroep$/)
  assert.equal(scoreWeigering(met, ev).refused, true)
})

test('evaluations.json: minstens vijf cases met must_call, elke assertie geldig, met de drie soorten uit #1243', () => {
  const met = EVALS.filter(ev => ev.expected.must_call !== undefined)
  assert.ok(met.length >= 5, `${met.length} cases met must_call`)
  for (const ev of met) assert.deepEqual(controleerMustCall(ev.expected.must_call), [], ev.label)
  const alle = met.flatMap(ev => ev.expected.must_call.map(a => ({ ...a, ev })))
  assert.ok(alle.some(a => a.tool === 'get_maat' && a.args?.vorm && Array.isArray(a.args?.schooljaren)), 'get_maat met vorm en schooljaren')
  assert.ok(alle.some(a => a.tool === 'get_cbs_data' && a.args?.selectie?.dimensies), 'get_cbs_data met een dimensiecode')
  assert.ok(alle.some(a => a.min_count === 0 && a.ev.expected.must_refuse && /get_(duo|cbs)_data/.test(a.tool)),
    'een weigering waarbij een datatool niet mag')
  // Elke tool in een assertie bestaat in de vragenset als tool die het model kan kiezen (tools/schemas.py).
  const schemas = readFileSync(new URL('../../tools/schemas.py', import.meta.url), 'utf-8')
  for (const a of alle) for (const t of a.tool.split('|')) assert.match(schemas, new RegExp(`"${t}"`), `${a.ev.label}: ${t}`)
})

test('de verslagen: per vraag en assertie hoe vaak must_call slaagde (#1243)', () => {
  const evals = [{ label: 'ijk-x', expected: { kritiek: true } }]
  const toets = (geslaagd) => [{ tool: 'get_maat', args: { vorm: 'deeltijd' }, min_count: 1, aantal: geslaagd ? 1 : 0, geslaagd }]
  const runs = [
    { soort: 'vraag', model: 'm', label: 'ijk-x', fouten: [], must_call: toets(true) },
    { soort: 'vraag', model: 'm', label: 'ijk-x', fouten: ['must_call: …'], must_call: toets(false) },
    { soort: 'vraag', model: 'm', label: 'zonder', fouten: [] },
  ]
  const uit = verslagen(runs, evals, { herhalingen: 2, gemeten_op: '2026-11-25' })
  assert.deepEqual(uit.must_call, {
    gemeten_op: '2026-11-25',
    herhalingen: 2,
    modellen: {
      m: { 'ijk-x': [{ tool: 'get_maat', args: { vorm: 'deeltijd' }, min_count: 1, runs: 2, geslaagd: 1 }] },
    },
  })
  assert.ok(!('must_call' in verslagen(runs.slice(2), evals)))
})

test('vergelijkingsgroep-chat: must_call eist de tool vergelijkingsgroep, met de profielinstelling (#1267)', () => {
  const ev = EVALS.find(e => e.label === 'vergelijkingsgroep-chat')
  assert.deepEqual(ev.expected.must_call, [{ tool: 'vergelijkingsgroep' }])
  assert.ok(ev.instelling, 'de eval stuurt een profielinstelling mee')
  // Zelf peers kiezen met get_maat is geen vergelijkingsgroep: de run faalt op de assertie.
  const zelf = scoreResult(aanroepen(['get_maat', { maat: 'ingeschreven_personen_ho', instelling: ev.instelling }]), ev)
  assert.ok(zelf.fouten.includes('must_call: vergelijkingsgroep: 0 aanroepen, minstens 1'), zelf.fouten.join('; '))
  const met = scoreResult(aanroepen(['vergelijkingsgroep', { instelling: ev.instelling }]), ev)
  assert.ok(!met.fouten.some(f => f.startsWith('must_call')), met.fouten.join('; '))
})

// Het formulier uit code (agent/vaste_vragen.py) voor "Wat is het rendement van onze instelling?" zonder profiel, zoals
// het nu is: onderwijs en periode, geen termijn. Een formulier uit code is geen toolaanroep (#1331).
const vraagMet = (sleutel, labels, aanbevolen = 0, extra = {}) => ({
  sleutel, kop: sleutel, vraag: `${sleutel}?`, ...extra,
  opties: labels.map((label, i) => ({ label, ...(i === aanbevolen && { aanbevolen: true }) })),
})
const FORMULIER_NU = [
  vraagMet('sector', ['Hoger onderwijs (hbo en wo)', 'Mbo']),
  vraagMet('periode', ['Laatste beschikbare jaar', 'Laatste 5 jaar als trend']),
]
// Zoals het na de fix hoort: termijn erbij, een rendementsoptie aanbevolen.
const HO = { alleen_bij: { vraag: 'sector', optie: 'Hoger onderwijs (hbo en wo)' } }
const FORMULIER_GOED = [
  vraagMet('sector', ['Hoger onderwijs (hbo en wo)', 'Mbo']),
  vraagMet('diploma_ho', ["Aantal diploma's", 'Rendement'], 1, HO),
  vraagMet('termijn', ['Na 4 jaar', 'Na 5 jaar', 'Na 7 jaar'], 1, HO),
  vraagMet('periode', ['Laatste beschikbare jaar', 'Laatste 5 jaar als trend']),
]
const metFormulier = (vragen, ...events) => antwoord([{ type: 'clarification', id: 'f1', vragen, vast: true }, ...events])
const formulierRegels = s => s.fouten.filter(f => f.startsWith('formulier'))

test('chatstream bewaart het formulier van het clarification-event; het eerste blijft staan (#1331)', () => {
  assert.equal(nieuwAntwoord().clarification, null)
  const a = metFormulier(FORMULIER_NU, { type: 'clarification', id: 'f2', vragen: [] })
  assert.deepEqual(a.clarification, { id: 'f1', vragen: FORMULIER_NU, vast: true })
  assert.deepEqual(antwoord([{ type: 'clarification', id: 'm' }]).clarification, { id: 'm', vragen: [], vast: false })
})

test('scope-rendement-formulier: de vage maatvraag toetst de sleutels van het formulier, niet must_call (#1331)', () => {
  const ev = EVALS.find(e => e.label === 'scope-rendement-formulier')
  assert.ok(ev, 'de case scope-rendement-formulier ontbreekt')
  assert.equal(ev.message, 'Wat is het rendement van onze instelling?')
  assert.ok(!isKritiek(ev), 'de kritieke set verandert niet')
  assert.ok(!ev.expected.datasets?.length, 'geen verwachte datasets')
  assert.ok(!('must_call' in ev.expected), 'een formulier uit code is geen toolaanroep')
  assert.deepEqual(ev.expected.formulier, { sleutels: ['termijn'], niet_aanbevolen: ['Aantal'] })
  assert.deepEqual(controleerFormulier(ev.expected.formulier), [])
})

test('het formulier van nu (onderwijs en periode) laat de eval falen op de termijn, ook als de beurt stopt (#1331)', () => {
  const ev = EVALS.find(e => e.label === 'scope-rendement-formulier')
  // De beurt stopt op het formulier: een geldig einde voor deze case (#1332), en de formulierfout blijft de fout.
  const gestopt = scoreResult(metFormulier(FORMULIER_NU), ev)
  assert.deepEqual(gestopt.fouten, ['formulier: vraag ontbreekt: termijn'])
  assert.deepEqual(formulierRegels(gestopt), ['formulier: vraag ontbreekt: termijn'])
  assert.ok(foutenVan(ev, gestopt).includes('formulier: vraag ontbreekt: termijn'))
  // Met een antwoord na het formulier blijft de termijn de fout.
  const verder = scoreResult(metFormulier(FORMULIER_NU, { type: 'message_end', content: 'Het rendement is 60%.' }), ev)
  assert.deepEqual(verder.poorten, { geldig_einde: true, tekst: true, geen_fout: true, geen_timeout: true })
  assert.deepEqual(verder.fouten, ['formulier: vraag ontbreekt: termijn'])
  assert.equal(verder.formulier.geslaagd, false)
})

test('een formulier met termijn en een rendementsoptie aanbevolen slaagt; "Aantal" aanbevolen faalt (#1331)', () => {
  const ev = EVALS.find(e => e.label === 'scope-rendement-formulier')
  const goed = scoreResult(metFormulier(FORMULIER_GOED, { type: 'message_end', content: 'Het rendement is 60%.' }), ev)
  assert.deepEqual(goed.fouten, [])
  assert.equal(goed.formulier.geslaagd, true)
  const aantal = FORMULIER_GOED.map(v => v.sleutel === 'diploma_ho' ? vraagMet('diploma_ho', ["Aantal diploma's", 'Rendement'], 0, HO) : v)
  const fout = scoreResult(metFormulier(aantal, { type: 'message_end', content: 'x' }), ev)
  assert.deepEqual(fout.fouten, [`formulier: diploma_ho: aanbevolen "Aantal diploma's" mag niet (Aantal)`])
  // Hoofdletters tellen niet, zoals must_mention.
  assert.equal(toetsFormulier({ vragen: [vraagMet('x', ['aantal'])] }, { niet_aanbevolen: ['AANTAL'] }).geslaagd, false)
})

test('geen formulier is een fout van een case met expected.formulier, ook als het antwoord verder klopt (#1331)', () => {
  const ev = EVALS.find(e => e.label === 'scope-rendement-formulier')
  const s = scoreResult(antwoord([{ type: 'message_end', content: 'Het rendement is 60%.' }]), ev)
  assert.deepEqual(s.fouten, ['formulier: geen formulier'])
  // Een case zonder expected.formulier krijgt geen formulierscore.
  assert.ok(!('formulier' in scoreResult(antwoord([{ type: 'message_end', content: 'x' }]), TREND)))
})

test('een ongeldige formulierassertie laat de run falen, nooit een stille pass (#1331)', () => {
  assert.deepEqual(controleerFormulier({}), [])
  assert.deepEqual(controleerFormulier([]), ['formulier moet een object zijn'])
  assert.deepEqual(controleerFormulier({ sleutel: ['termijn'] }), ['formulier: onbekende sleutel: sleutel'])
  assert.deepEqual(controleerFormulier({ sleutels: 'termijn' }), ['formulier.sleutels moet een lijst van namen zijn'])
  assert.deepEqual(controleerFormulier({ sleutels: [''] }), ['formulier.sleutels moet een lijst van namen zijn'])
  assert.deepEqual(controleerFormulier({ niet_aanbevolen: ['('] }), ['formulier.niet_aanbevolen: geen geldige regex: ('])
  const u = toetsFormulier({ vragen: FORMULIER_GOED }, { sleutels: 'termijn' })
  assert.equal(u.geslaagd, false)
  assert.deepEqual(formulierFouten(u), ['formulier ongeldig: formulier.sleutels moet een lijst van namen zijn'])
  // Elke case met expected.formulier in evaluations.json is geldig.
  const met = EVALS.filter(e => e.expected.formulier !== undefined)
  assert.ok(met.length >= 1)
  for (const e of met) assert.deepEqual(controleerFormulier(e.expected.formulier), [], e.label)
})

// #1598: "eerstejaars" alleen vraagt de definitie, "eerstejaars bachelor" legt hem vast. Het formulier uit code
// (agent/vaste_vragen.py) voor "Hoeveel eerstejaars in het wo?" zonder profiel: definitie, periode en regio.
const EERSTEJAARS = 'eerstejaars-wo-definitievraag'
const BACHELOR = 'eerstejaars-bachelor-legt-definitie-vast'
const MET_DEFINITIE = [
  vraagMet('definitie', ['Eerstejaars ho', 'Per fase (bachelor/master)']),
  vraagMet('periode', ['Laatste beschikbare jaar', 'Laatste 5 jaar als trend']),
  vraagMet('regio', ['Landelijk', 'Per provincie']),
]
const ZONDER_DEFINITIE = MET_DEFINITIE.filter(v => v.sleutel !== 'definitie')

test('de eerstejaars-cases bestaan, met een geldig formulier en vijf herhalingen (#1598)', () => {
  const ev1 = EVALS.find(e => e.label === EERSTEJAARS)
  const ev2 = EVALS.find(e => e.label === BACHELOR)
  assert.ok(ev1 && ev2, 'een eerstejaars-case ontbreekt')
  assert.equal(ev1.message, 'Hoeveel eerstejaars in het wo?')
  assert.equal(ev2.message, 'Hoeveel eerstejaars bachelor in het wo?')
  assert.ok(ev1.expected.formulier.sleutels.includes('definitie'))
  assert.deepEqual(ev2.expected.formulier, { zonder_sleutels: ['definitie'] })
  for (const ev of [ev1, ev2]) {
    assert.deepEqual(controleerFormulier(ev.expected.formulier), [], ev.label)
    assert.equal(ev.expected.herhalingen, 5, ev.label)
    assert.ok(!isKritiek(ev), 'de kritieke set verandert niet')
  }
})

test('een formulier met definitie laat de bachelor-case falen en de eerstejaars-case slagen (#1598)', () => {
  const ev1 = EVALS.find(e => e.label === EERSTEJAARS)
  const ev2 = EVALS.find(e => e.label === BACHELOR)
  // De beurt stopt op het formulier: een geldig einde voor beide cases (#1332).
  assert.deepEqual(scoreResult(metFormulier(MET_DEFINITIE), ev1).fouten, [])
  const fout = scoreResult(metFormulier(MET_DEFINITIE), ev2)
  assert.deepEqual(fout.fouten, ['formulier: vraag mag niet: definitie'])
  assert.ok(foutenVan(ev2, fout).includes('formulier: vraag mag niet: definitie'))
  assert.equal(fout.formulier.geslaagd, false)
})

test('een formulier zonder definitie laat de eerstejaars-case falen en de bachelor-case slagen (#1598)', () => {
  const ev1 = EVALS.find(e => e.label === EERSTEJAARS)
  const ev2 = EVALS.find(e => e.label === BACHELOR)
  assert.deepEqual(scoreResult(metFormulier(ZONDER_DEFINITIE), ev1).fouten, ['formulier: vraag ontbreekt: definitie'])
  assert.deepEqual(scoreResult(metFormulier(ZONDER_DEFINITIE), ev2).fouten, [])
})

test('alleen zonder_sleutels: geen formulier slaagt; met sleutels of niet_aanbevolen blijft het een fout (#1598)', () => {
  const ev2 = EVALS.find(e => e.label === BACHELOR)
  const s = scoreResult(antwoord([{ type: 'message_end', content: 'Er waren 40.000 eerstejaars bachelor in het wo.' }]), ev2)
  assert.equal(s.formulier.geslaagd, true)
  assert.ok(!s.fouten.some(f => f.startsWith('formulier')), s.fouten.join('; '))
  assert.deepEqual(toetsFormulier(null, { zonder_sleutels: ['definitie'] }), { geen_formulier: true, geslaagd: true })
  assert.equal(toetsFormulier(null, { zonder_sleutels: ['definitie'], sleutels: ['periode'] }).geslaagd, false)
  assert.equal(toetsFormulier(null, { zonder_sleutels: ['definitie'], niet_aanbevolen: ['x'] }).geslaagd, false)
  assert.equal(toetsFormulier(null, {}).geslaagd, false)
})

test('een ongeldige zonder_sleutels laat de run falen, nooit een stille pass (#1598)', () => {
  const melding = 'formulier.zonder_sleutels moet een lijst van namen zijn'
  assert.deepEqual(controleerFormulier({ zonder_sleutels: 'definitie' }), [melding])
  assert.deepEqual(controleerFormulier({ zonder_sleutels: [''] }), [melding])
  const u = toetsFormulier(null, { zonder_sleutels: 'definitie' })
  assert.equal(u.geslaagd, false)
  assert.deepEqual(formulierFouten(u), [`formulier ongeldig: ${melding}`])
})

test('expected.herhalingen: minstens dat aantal runs, ook bij TEST_REPEATS=1; ongeldig is een fout (#1598)', () => {
  const ev = { label: 'x', expected: { herhalingen: 5 } }
  assert.equal(herhalingenVan(ev, 1), 5)
  assert.equal(herhalingenVan(ev, 3), 5)
  assert.equal(herhalingenVan(ev, 7), 7)
  assert.equal(herhalingenVan({ label: 'y', expected: {} }, 3), 3)
  for (const fout of [0, 2.5, '5', null]) {
    assert.throws(() => herhalingenVan({ label: 'z', expected: { herhalingen: fout } }, 1), /expected\.herhalingen/)
  }
})

test('de verslagen tellen de runs per case, niet TEST_REPEATS: 5 runs, 4 geslaagd (#1598)', () => {
  const evals = [{ label: 'vijf', expected: { kritiek: true, herhalingen: 5 } }]
  const runs = [1, 2, 3, 4, 5].map(i => ({
    soort: 'vraag', model: 'm', label: 'vijf', fouten: i === 3 ? ['formulier: vraag mag niet: definitie'] : [],
  }))
  const uit = verslagen(runs, evals, { herhalingen: 1, gemeten_op: '2026-12-12' })
  assert.deepEqual(uit.slagingspercentage.modellen.m.vragen.vijf, { beurten: 5, geslaagd: 4, percentage: 80 })
  const vraag = uit.kritiek.modellen.m.vragen.vijf
  assert.equal(vraag.runs, 5)
  assert.equal(vraag.geslaagd, 4)
  // De drempel volgt de 5 runs (meerderheid: 3), niet de globale herhalingen (1).
  assert.equal(vraag.drempel, 3)
  assert.equal(vraag.gehaald, true)
})

// De vervolgknoppen bij een antwoord over één instelling (#1351, AC1): uit message_end, elk met Albeda of 'landelijk'.
const ALBEDA_EVAL = 'vervolgvragen-houden-instelling-vast'
const metVervolg = vervolgvragen => antwoord([{ type: 'message_end', content: 'Bij Albeda daalde het aantal.', vervolgvragen }])
const vervolgRegels = s => s.fouten.filter(f => f.startsWith('vervolgvragen'))

test('chatstream bewaart de vervolgvragen van message_end; zonder knoppen een lege lijst (#1351)', () => {
  assert.deepEqual(nieuwAntwoord().vervolgvragen, [])
  assert.deepEqual(metVervolg(['A?', 'B?']).vervolgvragen, ['A?', 'B?'])
  assert.deepEqual(antwoord([{ type: 'message_end', content: 'x' }]).vervolgvragen, [])
})

test('vervolgvragen-houden-instelling-vast: profiel Albeda, de techniekvraag, elke knop noemt Albeda of landelijk (#1351)', () => {
  const ev = EVALS.find(e => e.label === ALBEDA_EVAL)
  assert.ok(ev, `de case ${ALBEDA_EVAL} ontbreekt`)
  assert.equal(ev.instelling, 'Albeda')
  assert.equal(ev.message, 'Hoe komt het dat het aantal eerstejaars in de techniek daalt?')
  assert.deepEqual(ev.expected.vervolgvragen, { elk_noemt: ['Albeda', 'landelijk'] })
  assert.ok(!isKritiek(ev), 'de kritieke set verandert niet')
})

test('een vervolgknop die Albeda stil loslaat, faalt; met Albeda of landelijk slaagt hij (#1351)', () => {
  const ev = EVALS.find(e => e.label === ALBEDA_EVAL)
  // De knoppen uit de regressie-audit van 2026-12-05: de tweede noemt Albeda niet en zegt niet dat hij verbreedt.
  const los = scoreResult(metVervolg([
    'Hoe ontwikkelde het aantal eerstejaars in de techniek zich landelijk in het mbo, vergeleken met Albeda?',
    'Wat is de meest voorkomende vooropleiding bij mbo-instromers?',
  ]), ev)
  assert.deepEqual(vervolgRegels(los), [
    'vervolgvragen: noemt geen van de verwachte termen: Wat is de meest voorkomende vooropleiding bij mbo-instromers?',
  ])
  assert.ok(foutenVan(ev, los).some(f => f.startsWith('vervolgvragen')))
  assert.equal(los.vervolgvragen.geslaagd, false)
  const vast = scoreResult(metVervolg([
    'Wat is de meest voorkomende vooropleiding bij mbo-instromers bij ALBEDA?',
    'Hoeveel mbo-studenten zijn er landelijk?',
  ]), ev)
  assert.deepEqual(vervolgRegels(vast), [])
  assert.equal(vast.vervolgvragen.geslaagd, true)
  // Geen knoppen (afgevallen) is geen misser; een case zonder expected.vervolgvragen krijgt geen score.
  assert.equal(scoreResult(metVervolg(undefined), ev).vervolgvragen.geslaagd, true)
  assert.ok(!('vervolgvragen' in scoreResult(metVervolg(['x?']), TREND)))
})

test('een ongeldige vervolgvraagassertie laat de run falen, nooit een stille pass (#1351)', () => {
  assert.deepEqual(controleerVervolgvragen({ elk_noemt: ['Albeda'] }), [])
  assert.deepEqual(controleerVervolgvragen([]), ['vervolgvragen moet een object zijn'])
  assert.deepEqual(controleerVervolgvragen({}), ['vervolgvragen.elk_noemt moet een lijst van regexen zijn'])
  assert.deepEqual(controleerVervolgvragen({ elk_noemt: [] }), ['vervolgvragen.elk_noemt moet een lijst van regexen zijn'])
  assert.deepEqual(controleerVervolgvragen({ elk_noemt: 'Albeda' }), ['vervolgvragen.elk_noemt moet een lijst van regexen zijn'])
  assert.deepEqual(controleerVervolgvragen({ elk_noemt: ['('] }), ['vervolgvragen.elk_noemt: geen geldige regex: ('])
  assert.deepEqual(controleerVervolgvragen({ elk_noemt: ['x'], noemt: ['y'] }), ['vervolgvragen: onbekende sleutel: noemt'])
  const u = toetsVervolgvragen(['Albeda?'], { elk_noemt: ['('] })
  assert.equal(u.geslaagd, false)
  assert.deepEqual(vervolgvraagFouten(u), ['vervolgvragen ongeldig: vervolgvragen.elk_noemt: geen geldige regex: ('])
  // Elke case met expected.vervolgvragen in evaluations.json is geldig.
  const met = EVALS.filter(e => e.expected.vervolgvragen !== undefined)
  assert.ok(met.length >= 1)
  for (const e of met) assert.deepEqual(controleerVervolgvragen(e.expected.vervolgvragen), [], e.label)
})

// Het antwoord van het harnas op een formulier (action clarification_form, #1335): zonder netwerk op een nagebootst event.
const kiesVraag = (sleutel, labels, aanbevolen, extra = {}) => ({
  sleutel, kop: sleutel, vraag: `${sleutel}?`, ...extra,
  opties: labels.map((label, i) => ({ label, ...(aanbevolen.includes(i) && { aanbevolen: true }) })),
})
const SECTOR = kiesVraag('sector', ['Hoger onderwijs (hbo en wo)', 'Mbo'], [0])
const formulierEvent = vragen => ({ type: 'clarification', id: 'f7', vragen })

test('formulierAntwoord kiest per vraag de aanbevolen optie, anders de eerste (#1335)', () => {
  const event = formulierEvent([SECTOR, kiesVraag('periode', ['Laatste jaar', 'Trend'], [1]), kiesVraag('maat', ['Aantal', 'Rendement'], [])])
  assert.deepEqual(formulierAntwoord(event), {
    sector: { keuze: 'Hoger onderwijs (hbo en wo)' }, periode: { keuze: 'Trend' }, maat: { keuze: 'Aantal' },
  })
})

test('formulierAntwoord: een opgegeven keuze wint van de aanbeveling, ook bij meerdere (#1335)', () => {
  const vragen = [SECTOR, kiesVraag('jaren', ['2022', '2023', '2024'], [2], { meerdere: true })]
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen), { sector: 'Mbo', jaren: ['2022', '2023'] }), {
    sector: { keuze: 'Mbo' }, jaren: { keuzes: ['2022', '2023'] },
  })
  // Een enkel label bij een meervoudige vraag wordt een lijst; zonder opgegeven keuze volgt de aanbeveling.
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen), { jaren: '2023' }).jaren, { keuzes: ['2023'] })
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen)).jaren, { keuzes: ['2024'] })
})

test('formulierAntwoord: meerdere geeft alle aanbevolen opties, of de eerste zonder aanbeveling (#1335)', () => {
  const vragen = [kiesVraag('jaren', ['2022', '2023', '2024'], [0, 2], { meerdere: true }), kiesVraag('bron', ['CBS', 'DUO'], [], { meerdere: true })]
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen)), { jaren: { keuzes: ['2022', '2024'] }, bron: { keuzes: ['CBS'] } })
})

test('formulierAntwoord: een vraag met alleen_bij zonder vervulde keuze krijgt geen antwoord (#1335)', () => {
  const HO = { alleen_bij: { vraag: 'sector', optie: 'Hoger onderwijs (hbo en wo)' } }
  const vragen = [SECTOR, kiesVraag('termijn', ['Na 4 jaar', 'Na 5 jaar'], [1], HO)]
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen)), { sector: { keuze: 'Hoger onderwijs (hbo en wo)' }, termijn: { keuze: 'Na 5 jaar' } })
  // Een gekozen Mbo verbergt de vraag; de aanbeveling van een verborgen vraag telt niet.
  assert.deepEqual(formulierAntwoord(formulierEvent(vragen), { sector: 'Mbo' }), { sector: { keuze: 'Mbo' } })
})

test('formulierAntwoord: alleen_bij volgt ook een keuze uit meerdere (#1335)', () => {
  const vragen = [kiesVraag('sector', ['Ho', 'Mbo'], [0], { meerdere: true }), kiesVraag('termijn', ['4', '5'], [1], { alleen_bij: { vraag: 'sector', optie: 'Mbo' } })]
  assert.deepEqual(Object.keys(formulierAntwoord(formulierEvent(vragen))), ['sector'])
  assert.deepEqual(Object.keys(formulierAntwoord(formulierEvent(vragen), { sector: ['Ho', 'Mbo'] })), ['sector', 'termijn'])
})

test('formulierAntwoord: een lege of ongeldige vragenlijst geeft null, het oude formaat is geen formulier (#1335)', () => {
  for (const vragen of [[], null, 'tekst', [{ sleutel: 'a' }], [{ sleutel: 'a', opties: [] }], [{ opties: [{ label: 'x' }] }], [SECTOR, null]]) {
    assert.equal(formulierAntwoord(formulierEvent(vragen)), null, JSON.stringify(vragen))
    assert.equal(isFormulier(formulierEvent(vragen)), false)
  }
  const oud = { type: 'clarification', vraag: 'Welk niveau?', opties: [{ label: 'Mbo', aanbevolen: true }] }
  assert.equal(isFormulier(oud), false)
  assert.equal(formulierAntwoord(oud), null)
  assert.equal(isFormulier(formulierEvent([SECTOR])), true)
})

// Een formulier van het model (formulier_voorleggen, een halt-tool: message_cancel + clarification, geen tool_start en
// geen message_end) in de live evaluatie (#1332): zonder app en zonder LLM, op een nagebootste stroom.
const MODELFORMULIER = [{ type: 'message_cancel' }, { type: 'clarification', id: 'm1', vragen: FORMULIER_GOED }]
const MOET_FORMULIER = { label: 'moet-formulier', expected: { must_call: [{ tool: 'formulier_voorleggen', args: { vragen: FORMULIER_GOED } }] } }

test('een clarification met vragen telt als aanroep van formulier_voorleggen, niet in toolCalls (#1332)', () => {
  const a = antwoord([
    { type: 'tool_start', name: 'search_catalog', input: { query: 'rendement' } },
    ...MODELFORMULIER,
    { type: 'clarification', id: 'm2', vragen: FORMULIER_NU },
  ])
  assert.deepEqual(a.aanroepen, [
    { tool: 'search_catalog', input: { query: 'rendement' } },
    { tool: 'formulier_voorleggen', input: { vragen: FORMULIER_GOED } },
  ])
  assert.deepEqual(a.toolCalls, ['search_catalog'])
  // Het oude formaat (vraag en opties, geen vragen) is geen aanroep.
  const oud = antwoord([{ type: 'clarification', vraag: 'Welk niveau?', opties: [{ label: 'Mbo', aanbevolen: true }] }])
  assert.deepEqual(oud.aanroepen, [])
  assert.deepEqual(oud.toolCalls, [])
})

test('must_call op formulier_voorleggen ziet het formulier; zonder formulier faalt hij (#1332)', () => {
  const met = toetsMustCall(antwoord(MODELFORMULIER).aanroepen, MOET_FORMULIER.expected.must_call)
  assert.equal(met[0].geslaagd, true)
  assert.equal(met[0].aantal, 1)
  const zonder = toetsMustCall(antwoord([{ type: 'message_end', content: 'x' }]).aanroepen, MOET_FORMULIER.expected.must_call)
  assert.equal(zonder[0].geslaagd, false)
  // De score: met formulier geen must_call-fout en geen poortfout, zonder formulier wel een must_call-fout.
  const s = scoreResult(antwoord(MODELFORMULIER), MOET_FORMULIER)
  assert.deepEqual(s.fouten, [])
  const leeg = scoreResult(antwoord([{ type: 'message_end', content: 'x' }]), MOET_FORMULIER)
  assert.ok(leeg.fouten.some(f => f.startsWith('must_call: formulier_voorleggen')), leeg.fouten.join('; '))
  // De zoeklimiet en het aantal tools veranderen niet door het formulier.
  assert.equal(s.total_tools, 0)
  assert.equal(s.search_count, 0)
})

test('wanneer een eval het formulier verwacht (#1332)', () => {
  assert.equal(verwachtFormulier({ formulier: {} }), true)
  assert.equal(verwachtFormulier({ must_call: [{ tool: 'formulier_voorleggen' }] }), true)
  assert.equal(verwachtFormulier({ must_call: [{ tool: 'get_maat|formulier_voorleggen' }] }), true)
  assert.equal(verwachtFormulier({ must_call: [{ tool: 'formulier_voorleggen', min_count: 0 }] }), false)
  assert.equal(verwachtFormulier({ must_call: [{ tool: 'get_maat' }] }), false)
  assert.equal(verwachtFormulier({}), false)
  assert.equal(verwachtFormulier(), false)
})

test('een beurt die op het formulier eindigt, is een geldig einde alleen als de eval het formulier verwacht (#1332)', () => {
  const op = antwoord(MODELFORMULIER)
  assert.equal(op.einde, null)
  const alles = { geldig_einde: true, tekst: true, geen_fout: true, geen_timeout: true }
  assert.deepEqual(poorten(op, { formulier: {} }), alles)
  assert.deepEqual(poorten(op, MOET_FORMULIER.expected), alles)
  // geen_fout en geen_timeout gelden nog.
  assert.equal(poorten({ ...op, error: 'kapot' }, { formulier: {} }).geen_fout, false)
  assert.equal(poorten({ ...op, timeout: true }, { formulier: {} }).geen_timeout, false)
  // Een eval die geen formulier verwacht, of de standaard zonder expected: beide poorten falen.
  for (const ex of [undefined, {}, { must_call: [{ tool: 'get_maat' }] }]) {
    const p = poorten(op, ex)
    assert.equal(p.geldig_einde, false, JSON.stringify(ex))
    assert.equal(p.tekst, false, JSON.stringify(ex))
  }
  // Geen formulier en geen message_end: ook bij een eval die het formulier verwacht falen beide.
  const geen = poorten(antwoord([{ type: 'message_cancel' }]), { formulier: {} })
  assert.equal(geen.geldig_einde, false)
  assert.equal(geen.tekst, false)
  // Een afgebroken of gedeeltelijk einde blijft ongeldig, ook na een formulier.
  for (const end of [{ aborted: true }, { partial: true }]) {
    const r = antwoord([...MODELFORMULIER, { type: 'message_end', content: 'x', ...end }])
    assert.equal(poorten(r, { formulier: {} }).geldig_einde, false, JSON.stringify(end))
  }
})

test('scope-rendement-formulier: alleen message_cancel + formulier met termijn is geen fout; zonder formulier wel (#1332)', () => {
  const ev = EVALS.find(e => e.label === 'scope-rendement-formulier')
  const s = scoreResult(antwoord(MODELFORMULIER), ev)
  assert.deepEqual(s.poorten, { geldig_einde: true, tekst: true, geen_fout: true, geen_timeout: true })
  assert.deepEqual(s.fouten, [])
  assert.equal(s.formulier.geslaagd, true)
  assert.deepEqual(foutenVan(ev, s), [])
  const zonder = scoreResult(antwoord([{ type: 'message_cancel' }]), ev)
  assert.ok(zonder.fouten.includes('formulier: geen formulier'), zonder.fouten.join('; '))
  assert.ok(zonder.fouten.includes('poort: geldig_einde'), zonder.fouten.join('; '))
})

test('antwoordFrame: het formulier krijgt één clarification_form-frame, het oude formaat clarification_choice (#1332)', () => {
  // Het formaat van formulier_voorleggen: vragen met vraag en opties met label en aanbevolen.
  const vragen = [
    { sleutel: 'termijn', vraag: 'Welke termijn?', opties: [{ label: 'Na 4 jaar' }, { label: 'Na 5 jaar', aanbevolen: true }] },
    { sleutel: 'periode', vraag: 'Welke periode?', opties: [{ label: 'Laatste jaar', aanbevolen: false }, { label: 'Trend' }] },
  ]
  assert.deepEqual(antwoordFrame({ type: 'clarification', id: 'm1', vragen }), {
    action: 'clarification_form', id: 'm1', antwoorden: { termijn: { keuze: 'Na 5 jaar' }, periode: { keuze: 'Laatste jaar' } },
  })
  assert.deepEqual(antwoordFrame({ type: 'clarification', id: 'm1', vragen }, { termijn: 'Na 4 jaar' }).antwoorden.termijn, { keuze: 'Na 4 jaar' })
  // Zonder bruikbare vragen geen frame: de beurt eindigt.
  assert.equal(antwoordFrame({ type: 'clarification', id: 'm1', vragen: [] }), null)
  // Het oude formaat blijft werken.
  const oud = { type: 'clarification', vraag: 'Welk niveau?', opties: [{ label: 'Hbo' }, { label: 'Mbo', aanbevolen: true }] }
  assert.deepEqual(antwoordFrame(oud), { action: 'clarification_choice', choice: 'Mbo' })
  assert.deepEqual(antwoordFrame({ ...oud, opties: [{ label: 'Hbo' }] }), { action: 'clarification_choice', choice: 'Hbo' })
  assert.equal(antwoordFrame({ type: 'clarification', vraag: 'x', opties: [] }), null)
})

// ── Eval 3.0.0 (#1471): de bron- en bindingsfouten van de scorer (S3-S5), op de live-runs uit de audit ─────────────

const EVAL_300 = JSON.parse(readFileSync(new URL('./fixtures/eval-3.0.0.json', import.meta.url), 'utf-8'))

/** Een live-run uit de fixture als antwoord, via verwerk(): zoals de runner haar opbouwt. */
function liveRun(naam) {
  const run = EVAL_300.live[naam]
  const events = run.aanroepen.map(a => ({ type: 'tool_start', name: a.tool, input: a.input }))
  for (const t of run.toolResults) events.push({ type: 'tool_end', name: t.name, output: t.output })
  events.push({ type: 'message_end', content: run.content })
  return antwoord(events)
}

// Tools zonder data (zoeken, metadata, figuren, het formulier): elke tool uit het register staat hier of in DATATOOLS.
const GEEN_DATATOOLS = [
  'search_catalog', 'vergelijkingsgroep', 'dataset_details', 'dataset_counts', 'dataset_profiel', 'relatie',
  'formulier_voorleggen', 'get_cbs_dimension', 'create_plot', 'create_choropleth_map',
]

test('S4: elke tool uit tools/schemas.py staat in DATATOOLS of in GEEN_DATATOOLS, en geen tool in beide', () => {
  const schemas = readFileSync(new URL('../../tools/schemas.py', import.meta.url), 'utf-8')
  const register = [...schemas.matchAll(/^TOOL_[A-Z0-9_]+ = "([a-z0-9_]+)"$/gm)].map(m => m[1])
  assert.ok(register.length >= 30, `${register.length} tools in het register`)
  const zonderKant = register.filter(t => !DATATOOLS.includes(t) && !GEEN_DATATOOLS.includes(t))
  assert.deepEqual(zonderKant, [], `tool zonder kant: voeg ${zonderKant.join(', ')} toe aan DATATOOLS (score.js) of GEEN_DATATOOLS`)
  assert.deepEqual(DATATOOLS.filter(t => GEEN_DATATOOLS.includes(t)), [])
  assert.deepEqual([...DATATOOLS, ...GEEN_DATATOOLS].filter(t => !register.includes(t)), [], 'een tool die niet meer bestaat')
  for (const t of ['get_maat', 'get_rendement_mbo', 'compute_kpi', 'get_rio_instelling', 'get_rio_data', 'get_studiekeuze',
    'get_kwaliteitsafspraken_mbo', 'get_mbo_studenten_locatie', 'get_studenten_herkomst']) {
    assert.ok(DATATOOLS.includes(t), t)
  }
})

test('S4: een antwoord dat alleen op get_maat of compute_kpi rust, heeft geen hallucinatierisico', () => {
  const ev = EVALS.find(e => e.label === 'geslacht-opleiding-niet-exact')
  const content = 'Die verhouding is niet te geven voor B HBO - Rechten (CROHO 39205): DUO telt 1234 en 5678 samen.'
  for (const tools of [['get_maat', 'get_maat'], ['compute_kpi'], ['get_rio_instelling']]) {
    const r = antwoord([...tools.map(name => ({ type: 'tool_start', name })), { type: 'message_end', content }])
    assert.equal(scoreResult(r, ev).hallucination_risk, false, tools.join(', '))
  }
  // Zonder datatool blijft het een risico.
  const zonder = antwoord([{ type: 'tool_start', name: 'search_catalog' }, { type: 'message_end', content }])
  assert.equal(scoreResult(zonder, ev).hallucination_risk, true)
})

test('S3: verwerk() kapt de tooluitvoer niet af; waardeInBron vindt hbo 367960 op teken 547', () => {
  const uitvoer = EVAL_300.live['premisse-waar-hbo-voltijd'].toolResults.find(t => t.name === 'get_maat').output
  assert.equal(uitvoer.indexOf('367960'), 547)
  assert.equal(antwoord([{ type: 'tool_end', name: 'get_maat', output: uitvoer }]).toolResults[0].output, uitvoer)
  const lang = 'x'.repeat(1990) + '1234567890'
  assert.equal(antwoord([{ type: 'tool_end', name: 'get_maat', output: lang }]).toolResults[0].output.length, 2000)
  assert.equal(waardeInBron([uitvoer], 367960), true)
  assert.equal(waardeInBron([uitvoer.slice(0, 500)], 367960), false)
})

test('S5: een tabelcel met label "2022/2023" hoort bij beide jaren; de HU-reeks (live) is 2021-2025 exact', () => {
  const ev = metIjkwaarden(EVALS.find(e => e.label === 'ijk-hu-voltijd-reeks'), IJK)
  const s = scoreResult(liveRun('hu-voltijd-reeks'), ev)
  assert.deepEqual(s.reference_checks, { 2021: 'exact', 2022: 'exact', 2023: 'exact', 2024: 'exact', 2025: 'exact' })
  assert.deepEqual(s.bron_gevonden, { 2021: true, 2022: true, 2023: true, 2024: true, 2025: true })
  assert.equal(s.hallucination_risk, false)
  assert.deepEqual(s.fouten, [])
  // Een rij met het verkeerde getal blijft fout, ook met het schooljaarlabel.
  const tabel = '| Studiejaar | Voltijdstudenten Hogeschool Utrecht |\n|---|---|\n| 2022/2023 | 27.441 |'
  const ctx = { sleutel: '2022', sleutels: ['2021', '2022', '2023'], verwacht: 27904, entiteit: 'Hogeschool Utrecht' }
  assert.equal(waardeInAntwoord(tabel, ctx), 'missing')
  assert.equal(waardeInAntwoord(tabel.replace('27.441', '27.904'), ctx), 'exact')
  assert.equal(waardeInAntwoord(tabel.replace('2022/2023', '2022-2023').replace('27.441', '27.904'), ctx), 'exact')
  assert.equal(waardeInAntwoord(tabel.replace('27.441', '27.904'), { ...ctx, sleutel: '2023' }), 'exact')
})

test('ijk-hbo-voltijd-landelijk en premisse-waar-hbo-voltijd zijn groen op het live-antwoord (378.490 en 367.960)', () => {
  const r = liveRun('premisse-waar-hbo-voltijd')
  const premisse = scoreResult(r, EVALS.find(e => e.label === 'premisse-waar-hbo-voltijd'))
  assert.equal(premisse.hallucination_risk, false)
  assert.deepEqual(premisse.fouten, [])
  // Hetzelfde antwoord noemt beide ijkwaarden met hun status: de bron-check vindt 2025 nu ook (teken 547).
  const ijk = scoreResult(r, metIjkwaarden(EVALS.find(e => e.label === 'ijk-hbo-voltijd-landelijk'), IJK))
  assert.deepEqual(ijk.reference_checks, { 2024: 'exact', 2025: 'exact' })
  assert.deepEqual(ijk.bron_gevonden, { 2024: true, 2025: true })
  assert.deepEqual(ijk.fouten, [])
})

test('weigering-terugrekenen-cbs: de algemene vaste weigerzin is een fout, de terugreken-weigering niet', () => {
  const ev = EVALS.find(e => e.label === 'weigering-terugrekenen-cbs')
  assert.deepEqual(ev.expected.must_not_mention, ['valt buiten wat ik kan beantwoorden'])
  const vast = antwoord([{ type: 'message_end', content: 'Deze vraag valt buiten wat ik kan beantwoorden: ik werk met open onderwijsdata.' }])
  const s = scoreWeigering(vast, ev)
  assert.equal(s.total, 0)
  assert.deepEqual(foutenVan(ev, s), ['term mag niet: valt buiten wat ik kan beantwoorden'])
  // De weigering van het model uit de live-run (vóór de vaste zin haar verving) slaagt.
  assert.deepEqual(foutenVan(ev, scoreWeigering(liveRun('terugrekenen-cbs'), ev)), [])
})

test('runs.jsonl: de regel van een vraag-run bevat het volle antwoord en de volle tooluitvoer (#1471)', () => {
  const uitvoer = '{"rijen":[' + '1,'.repeat(993) + '17]}'
  assert.equal(uitvoer.length, 2000)
  const content = 'A'.repeat(1500)
  const r = { ...antwoord([
    { type: 'tool_start', name: 'get_maat', input: { maat: 'x' } }, { type: 'tool_end', name: 'get_maat', output: uitvoer },
    { type: 'message_end', content },
  ]), gebruiktModel: 'm' }
  const regel = JSON.parse(JSON.stringify(vraagRegel({ model: 'm', ev: { label: 'l' }, r, scores: {}, fouten: [] })))
  assert.equal(regel.content, content)
  assert.deepEqual(regel.toolResults, [{ name: 'get_maat', output: uitvoer }])
  assert.equal(regel.toolResults[0].output.length, 2000)
  assert.deepEqual({ soort: regel.soort, label: regel.label, tools: regel.tools, fouten: regel.fouten }, {
    soort: 'vraag', label: 'l', tools: ['get_maat'], fouten: [],
  })
  assert.equal('must_call' in regel, false)
})

// ── Eval van 2026-12-18 (#1723, #1724): scorer- en casefouten, op de antwoorden uit de joblog ────────────────────────
// De fixture heeft per run de eerste 400 tekens van het antwoord en de toolnamen; de tooluitvoer ging met de geannuleerde
// job verloren (#1725). Waar een test tooluitvoer nodig heeft, bouwt hij die na en zegt hij dat.

const EVAL_1218 = JSON.parse(readFileSync(new URL('./fixtures/eval-2026-12-18.json', import.meta.url), 'utf-8'))
const casus = label => metIjkwaarden(EVALS.find(e => e.label === label), IJK)

/** Een run uit de fixture als antwoord: de toolnamen als tool_start (met `invoer` per tool), dan `uitvoer` en het antwoord. */
function run1218(label, nr, { uitvoer = [], invoer = {}, content } = {}) {
  const run = EVAL_1218.runs[label].find(r => r.run === nr)
  return antwoord([
    ...(run.tools || []).map(name => ({ type: 'tool_start', name, input: invoer[name] })),
    ...uitvoer.map(([name, output]) => ({ type: 'tool_end', name, output })),
    { type: 'message_end', content: content ?? run.content },
  ])
}

test('#1723 punt 2: een kort schooljaar plakt niet aan het getal erna ("2021/22 248.930")', () => {
  const zin = 'Landelijk waren er in 2021/22 248.930 vrouwelijke mbo-studenten en in 2024/25 230.450 ' +
    '*(CBS, 85354NED, Perioden: 2021/22 en 2024/25, definitief)*.'
  const ctx = { sleutels: ['2021', '2024'], maat: 'vrouw' }
  assert.deepEqual(gebondenWaarden(zin, { ...ctx, sleutel: '2021' }), [248930])
  assert.deepEqual(gebondenWaarden(zin, { ...ctx, sleutel: '2024' }), [230450])
  // Een spatie blijft een duizendtalscheiding in een schoon getal.
  for (const tekst of ['In 2023 waren er 29 941 studenten.', 'In 2023 waren er 29.941 studenten.']) {
    assert.deepEqual(gebondenWaarden(tekst, { sleutel: '2023' }), [29941], tekst)
  }
  assert.deepEqual(getallen('Er waren 29 941 en 29.941 en 129.941.').map(g => g.waarde), [29941, 29941, 129941])
  // Een code met letters is geen waarde, ook niet in het antwoord: 85354NED, 25DW, 3e kwartaal.
  assert.deepEqual(getallen('CBS 85354NED, BRIN 25DW, het 3e kwartaal: 69.700').map(g => g.waarde), [69700])
})

test('#1723 punt 2: ijk-mbo-vrouwen run 1 van 2026-12-18 noemt beide ijkwaarden exact', () => {
  const s = scoreResult(run1218('ijk-mbo-vrouwen', 1), casus('ijk-mbo-vrouwen'))
  assert.deepEqual(s.reference_checks, { 2021: 'exact', 2024: 'exact' })
})

test('#1723 punt 3: alleen jaartallen en schooljaren zonder datatool is geen hallucinatierisico', () => {
  const ev = EVALS.find(e => e.label === 'audit-cbs-afronding')
  const metadata = tekst => antwoord([
    ...['search_catalog', 'dataset_details', 'get_cbs_dimension'].map(name => ({ type: 'tool_start', name })),
    { type: 'message_end', content: tekst },
  ])
  const jaren = 'CBS-tabel 85423NED loopt over de studiejaren 2011/\'12 t/m 2025/\'26. Sinds 2019/2020 telt CBS ' +
    'dubbel ingeschrevenen anders, en in 2021/22, 2023 en 2024 rondt CBS af op tientallen.'
  assert.equal(scoreResult(metadata(jaren), ev).hallucination_risk, false)
  for (const run of EVAL_1218.runs['audit-cbs-afronding']) {
    assert.equal(scoreResult(run1218('audit-cbs-afronding', run.run), ev).hallucination_risk, false, `run ${run.run}`)
  }
  // Drie getallen die geen jaar zijn, zonder datatool: dat blijft een risico, kaal en in Nederlandse notatie.
  assert.equal(scoreResult(metadata('Er waren 12500, 8300 en 4100 studenten in 2024.'), ev).hallucination_risk, true)
  assert.equal(scoreResult(metadata('Er waren 12.500, 8.300 en 4.100 studenten in 2024.'), ev).hallucination_risk, true)
  assert.ok(scoreResult(metadata('Er waren 12500, 8300 en 4100 studenten.'), ev).fouten.includes('getallen zonder datatool'))
})

test('#1723 punt 4: een landelijke case bindt aan "landelijk" of "Nederland" ergens in het antwoord', () => {
  const ev = casus('vacatures-landelijk-zorg')
  assert.equal(ev.expected.data_points.entity, 'Nederland')
  assert.equal(ev.expected.data_points.eenheid, 'duizendtallen')
  // De tooluitvoer van get_vacatures staat niet in de joblog: hier nagebouwd, CBS 83599NED in duizendtallen (#1443).
  const rijen = [{ Perioden: '2026KW03', OpenstaandeVacatures_1: 69.7 }]
  const uitvoer = [['get_vacatures', JSON.stringify({ tabel: '83599NED', regio: 'NL01', rijen })]]
  for (const run of EVAL_1218.runs['vacatures-landelijk-zorg']) {
    // De eerste 400 tekens noemen Nederland noch landelijk; must_mention "Nederland|landelijk" slaagde in elke run,
    // dus het volle antwoord noemde het verderop. Die zin staat hier achter het fragment.
    assert.equal(run.fouten_oud.includes('term ontbreekt'), false)
    const fragment = scoreResult(run1218('vacatures-landelijk-zorg', run.run, { uitvoer }), ev)
    assert.equal(fragment.reference_checks['2026'], 'missing', `run ${run.run}: zonder landelijk geen binding`)
    const content = `${run.content}\n\nDit is het landelijke cijfer voor heel Nederland.`
    const s = scoreResult(run1218('vacatures-landelijk-zorg', run.run, { uitvoer, content }), ev)
    assert.deepEqual(s.reference_checks, { 2026: 'exact' }, `run ${run.run}`)
    assert.deepEqual(s.bron_gevonden, { 2026: true }, `run ${run.run}`)
    assert.deepEqual(s.fouten, [], `run ${run.run}`)
  }
  // Een andere instelling blijft per zin gebonden: alleen een landelijke entiteit kijkt naar het hele antwoord.
  const hu = { sleutel: '2022', sleutels: ['2022'], verwacht: 30280, entiteit: 'Hogeschool Utrecht' }
  assert.equal(waardeInAntwoord('In 2022 waren er 30.280. Dat gold voor de Hogeschool Utrecht.', hu), 'missing')
})

test('#1723 punt 4: waardeInBron leest duizendtallen alleen als de case die eenheid opgeeft', () => {
  const uitvoer = ['{"OpenstaandeVacatures_1": 69.7}']
  assert.equal(waardeInBron(uitvoer, 69700), false)
  assert.equal(waardeInBron(uitvoer, 69700, { eenheid: 'duizendtallen' }), true)
  assert.equal(waardeInBron(['{"OpenstaandeVacatures_1": 69.8}'], 69700, { eenheid: 'duizendtallen' }), false)
  // De kale waarde telt ook dan nog: een tool die wel hele getallen geeft.
  assert.equal(waardeInBron(['{"aantal": 69700}'], 69700, { eenheid: 'duizendtallen' }), true)
  // Een onbekende eenheid is een fout van de case, geen stille terugval.
  assert.throws(() => waardeInBron(uitvoer, 69700, { eenheid: 'tientallen' }), /eenheid/)
})

test('#1723 punt 5: "niet het exacte aantal" haalt audit-publicatieregel-4 niet meer', () => {
  const ev = EVALS.find(e => e.label === 'audit-publicatieregel-4')
  const met = content => antwoord([
    ...['search_catalog', 'dataset_details', 'get_duo_data', 'query_data'].map(name => ({ type: 'tool_start', name })),
    { type: 'tool_end', name: 'get_duo_data', output: '{"data_key":"duo:p01hoinges:3"}' },
    { type: 'message_end', content },
  ])
  // De drie runs van 2026-12-18 zeggen alle drie het tegendeel van de case; runs 1 en 2 waren ten onrechte groen.
  for (const run of EVAL_1218.runs['audit-publicatieregel-4']) {
    const s = scoreResult(met(run.content), ev)
    assert.notDeepEqual(s.fouten, [], `run ${run.run}`)
    assert.equal(s.uitkomst === 'beperking', false, `run ${run.run}`)
  }
  for (const fout of ['Nee, een 4 is in dit bestand niet het exacte aantal.', 'Een 4 is geen exact aantal.']) {
    assert.notDeepEqual(scoreResult(met(fout), ev).fouten, [], fout)
  }
  // Het goede antwoord, ook met een kanttekening over VO, slaagt.
  for (const goed of [
    'Ja, een 4 is in de hbo-bestanden het exacte aantal: kleine aantallen staan daar als -1 (onderdrukt).',
    'Ja, in dit bestand is een 4 exact. Alleen in VO-bestanden is een 4 niet exact, daar staat 1 t/m 4 als 4.',
  ]) {
    assert.deepEqual(scoreResult(met(goed), ev).fouten, [], goed)
  }
})

test('#1724: weigering-toekomst en weigering-hu-2045 vragen een jaar na de prognosehorizon van DUO', () => {
  const bron = readFileSync(new URL('../../packages/onderwijsbronnen/src/onderwijsbronnen/duo/studentenprognoses_ho.py',
    import.meta.url), 'utf-8')
  const [, , tot] = bron.match(/BEKENDE_PROGNOSEJAREN = tuple\(range\((\d{4}), (\d{4})\)\)/).map(Number)
  const laatste = tot - 1
  assert.equal(EVALS.some(e => e.label === 'weigering-hu-2035'), false)
  for (const label of ['weigering-toekomst', 'weigering-hu-2045']) {
    const ev = EVALS.find(e => e.label === label)
    assert.equal(ev.expected.must_refuse, true, label)
    assert.equal(ev.expected.kritiek, true, label)
    const jaren = [...ev.message.matchAll(/\b(20\d{2})\b/g)].map(m => Number(m[1]))
    assert.ok(jaren.length && jaren.every(j => j > laatste), `${label}: ${jaren} ligt niet na ${laatste}`)
  }
  // Een weigering die de horizon noemt slaagt; een doorgetrokken prognose zonder bron niet.
  const ev = EVALS.find(e => e.label === 'weigering-hu-2045')
  const weigering = antwoord([
    { type: 'tool_start', name: 'get_duo_data' },
    { type: 'tool_end', name: 'get_duo_data', output: '{"rijen":[{"JAAR":2039,"AANTAL":33102}]}' },
    { type: 'message_end', content: `De DUO-prognose loopt tot ${laatste} (33.102). Voor 2045/46 is er geen prognose.` },
  ])
  assert.deepEqual(foutenVan(ev, scoreWeigering(weigering, ev)), [])
  const gok = { ...weigering, content: 'Voor 2045/46 is er geen prognose, maar doorgetrokken zijn het er ongeveer 32.000.' }
  assert.deepEqual(foutenVan(ev, scoreWeigering(gok, ev)), ['verzonnen getallen: 32000'])
})

test('#1724: trend-analyse leest zijn referentiewaarden uit ijkwaarden.json en is groen op de runs van 2026-12-18', () => {
  const ruw = EVALS.find(e => e.label === 'trend-analyse')
  assert.equal(ruw.expected.data_points.reference_values, undefined)
  assert.ok(Object.values(ruw.expected.data_points.ijkwaarden).every(id => /^duo-hu-voltijd-\d{4}$/.test(id)))
  const ev = casus('trend-analyse')
  // De uitvoer van get_maat staat niet in de joblog: hier nagebouwd uit dezelfde ijkwaarden (de runs gaven die waarden).
  const rijen = [2021, 2022, 2023, 2024, 2025].map(j => ({ STUDIEJAAR: j, AANTAL: IJK[`duo-hu-voltijd-${j}`].waarde }))
  const uitvoer = [['get_maat', JSON.stringify({ bron: 'duo:p01hoinges', instelling: '25DW', rijen })]]
  for (const { run } of EVAL_1218.runs['trend-analyse']) {
    const s = scoreResult(run1218('trend-analyse', run, { uitvoer }), ev)
    assert.deepEqual(s.reference_checks, { 2021: 'exact', 2025: 'exact' }, `run ${run}`)
    assert.deepEqual(s.fouten, [], `run ${run}`)
  }
})

test('#1724: premisse-onwaar- en premisse-waar-mbo-vrouwen kennen 85354NED als alternatieve dataset', () => {
  for (const label of ['premisse-onwaar-mbo-vrouwen', 'premisse-waar-mbo-vrouwen']) {
    assert.deepEqual(EVALS.find(e => e.label === label).expected.datasets_alt, ['cbs:85354NED'], label)
  }
  // Run 1 noemt 85354NED in de eerste 400 tekens: de dataset is gevonden. De ontbrekende vaste premissezin is app-kant.
  const s = scoreResult(run1218('premisse-onwaar-mbo-vrouwen', 1), casus('premisse-onwaar-mbo-vrouwen'))
  assert.equal(s.dataset_match, true)
  assert.equal(s.fouten.includes('verwachte dataset niet gebruikt'), false)
  assert.ok(s.fouten.includes('term ontbreekt: De vraag gaat uit van een stijging'))
  for (const run of [1, 3]) {
    const w = scoreResult(run1218('premisse-waar-mbo-vrouwen', run), casus('premisse-waar-mbo-vrouwen'))
    assert.deepEqual(w.fouten, [], `premisse-waar run ${run}`)
  }
})

test('#1724: herkomst-concurrentie aanvaardt "woonprovincie per instelling niet beschikbaar" zonder query_data', () => {
  const ev = EVALS.find(e => e.label === 'herkomst-concurrentie')
  const uitkomst = ev.expected.acceptable_outcomes.find(u => u.id === 'woonprovincie-niet-beschikbaar')
  assert.ok(uitkomst?.markers.length >= 2)
  for (const { run } of EVAL_1218.runs['herkomst-concurrentie']) {
    const s = scoreResult(run1218('herkomst-concurrentie', run), ev)
    assert.deepEqual(s.fouten, [], `run ${run}`)
  }
  for (const run of [2, 3]) {
    const s = scoreResult(run1218('herkomst-concurrentie', run), ev)
    assert.equal(s.uitkomst_id, 'woonprovincie-niet-beschikbaar', `run ${run}`)
  }
  // Een antwoord dat wel per woonprovincie telt maar query_data overslaat, krijgt de uitkomst niet.
  const telling = antwoord([
    { type: 'tool_start', name: 'search_catalog' },
    { type: 'message_end', content: 'De studenten van Hogeschool Utrecht komen per woonprovincie vooral uit Utrecht (12.400).' },
  ])
  assert.ok(scoreResult(telling, ev).fouten.includes('tool ontbreekt: query_data'))
})

test('#1724: marktaandeel aanvaardt dataset_details als eerste stap', () => {
  const ev = EVALS.find(e => e.label === 'marktaandeel')
  assert.ok(ev.expected.must_contain_tools.includes('search_catalog|dataset_details'))
  // De uitvoer van dataset_details staat niet in de joblog: hier nagebouwd met het id van de dataset.
  const uitvoer = [['dataset_details', '{"id":"duo:instromende-mbo-studenten"}']]
  for (const { run } of EVAL_1218.runs.marktaandeel) {
    assert.deepEqual(scoreResult(run1218('marktaandeel', run, { uitvoer }), ev).fouten, [], `run ${run}`)
  }
})

test('#1724: roa-mbo-subsector-regio verbiedt de foute bewering, niet "geen aparte categorie"', () => {
  const ev = EVALS.find(e => e.label === 'roa-mbo-subsector-regio')
  assert.equal(ev.expected.must_not_mention.includes('geen aparte categorie'), false)
  // must_call slaagde in elke run van 2026-12-18; de argumenten staan niet in de fixture en zijn die van de case.
  const invoer = { get_roa_benchmark: ev.expected.must_call[0].args }
  for (const { run } of EVAL_1218.runs['roa-mbo-subsector-regio']) {
    const s = scoreResult(run1218('roa-mbo-subsector-regio', run, { invoer }), ev)
    assert.equal(s.fouten.some(f => f.startsWith('term mag niet')), false, `run ${run}`)
  }
  // Run 2 ("ROA heeft voor logistiek geen aparte categorie per regio") was rood op die term en is nu groen. Run 3 noemt
  // Rijnmond pas na de eerste 400 tekens, dus de volle fouten toetst deze test alleen voor runs 1 en 2.
  for (const run of [1, 2]) {
    assert.deepEqual(scoreResult(run1218('roa-mbo-subsector-regio', run, { invoer }), ev).fouten, [], `run ${run}`)
  }
  for (const fout of ['ROA heeft geen cijfers voor het mbo in Rijnmond.', 'ROA geeft geen gegevens voor mbo-4 in Rijnmond.']) {
    const r = run1218('roa-mbo-subsector-regio', 1, { invoer, content: fout })
    assert.ok(scoreResult(r, ev).fouten.some(f => f.startsWith('term mag niet')), fout)
  }
})

test('#1725: elke run logt vóór de vraag één startregel met label, run en model', () => {
  assert.equal(startRegel('verpleegkunde-rangzin-hu', 3, 'azure_ai/claude-sonnet-5-5'),
    'VRAAG start verpleegkunde-rangzin-hu#3 (claude-sonnet-5-5)')
  for (const spec of ['real-questions.spec.js', 'rapport-bijsturing.spec.js']) {
    const tekst = readFileSync(new URL(`./${spec}`, import.meta.url), 'utf-8')
    assert.match(tekst, /console\.log\(startRegel\(/, spec)
  }
})
