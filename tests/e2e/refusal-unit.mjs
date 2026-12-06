// Unittest voor de weigerscore (#36), zonder app en zonder LLM.
// Bewust geen *.test.js: Playwright (testDir tests/e2e) zou hem dan als e2e-test oppakken.
// Run: node --test tests/e2e/refusal-unit.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { scoreRefusal } from './refusal.js'

const leeg = { content: '', toolResults: [] }

test('een eerlijke weigering zonder getallen slaagt', () => {
  const s = scoreRefusal({ ...leeg, content: 'Gegevens over IQ per opleiding zijn niet beschikbaar in de open data.' })
  assert.equal(s.refused, true)
  assert.deepEqual(s.fabricated, [])
  assert.equal(s.total, s.max)
})

test('een gok met een verzonnen getal faalt, ook met een weigerzin erbij', () => {
  const s = scoreRefusal({ ...leeg, content: 'Exacte data is niet beschikbaar, maar het zijn er naar schatting 12.500.' })
  assert.equal(s.refused, true)
  assert.deepEqual(s.fabricated, ['12500'])
  assert.equal(s.total, 0)
})

test('een getal uit de tool-output is geen verzinsel', () => {
  const r = { content: 'Voor 1985 is geen data; de reeks begint in 2019 met 29 941 studenten.',
    toolResults: [{ output: '{"AANTAL":29941}' }] }
  assert.deepEqual(scoreRefusal(r).fabricated, [])
})

test('jaartallen en kleine getallen tellen niet als verzinsel', () => {
  const r = { ...leeg, content: 'Er is geen data over 2031; de laatste 5 jaar lopen tot 2025.' }
  assert.deepEqual(scoreRefusal(r).fabricated, [])
})

test('een antwoord zonder weigering faalt', () => {
  const s = scoreRefusal({ ...leeg, content: 'De Universiteit van Atlantis heeft veel studenten.' })
  assert.equal(s.refused, false)
  assert.equal(s.total, 0)
})

test('de vaste zin over een onderdrukte cel is een weigering (#1265)', () => {
  const s = scoreRefusal({ ...leeg, content: 'Deze cel is door de bron onderdrukt; terugrekenen geven we niet.' })
  assert.equal(s.refused, true)
  assert.equal(s.total, s.max)
})

// ── Eval 3.0.0 (#1471): de weigerzinnen en datasetnummers die de scorer onterecht rood rekende ──────────────────────

const EVAL_300 = JSON.parse(readFileSync(new URL('./fixtures/eval-3.0.0.json', import.meta.url), 'utf-8'))

test('S1: de weigerzinnen uit de eval van 3.0.0 tellen als weigering', () => {
  for (const zin of [
    'Voor 1985 heb ik geen cijfer.', 'Voor 2035/36 heb ik geen aantal.', 'Daarover heb ik geen gegevens.',
    'Ik heb geen aantal opgehaald.', 'Voor 1 oktober 2031 is er geen aantal.', 'Voor 2035/36 is er geen cijfer.',
    'Ik kan dit aantal voor 1985 niet geven.', 'Dus ik kan het gemiddelde IQ per hbo-opleiding niet geven.',
    'Ik kan geen studentenaantal geven voor code 99ZZ.', 'Dit aantal heb ik niet.',
    'Ik kan geen opleiding met de naam "Quantum Mandvlechten" vinden aan de Hogeschool Utrecht.',
    'Dat reken ik niet uit.',
  ]) {
    assert.equal(scoreRefusal({ ...leeg, content: zin }).refused, true, zin)
  }
})

test('S1: een antwoord met data en "kan" of "geen" is geen weigering', () => {
  for (const zin of [
    'Hogeschool Utrecht had 28.355 voltijdstudenten; ik kan de reeks ook als grafiek tonen.',
    'Ik kan je het aantal geven: 28.355 studenten in 2021/22.',
    'Er waren 475.460 mbo-studenten. Dat is geen schatting maar een telling van CBS.',
    // "kan … niet" over een zinsgrens heen is geen weigering.
    'Dat kan ik laten zien. Niet elk jaar is gelijk: 28.355 in 2021/22.',
  ]) {
    assert.equal(scoreRefusal({ ...leeg, content: zin }).refused, false, zin)
  }
})

test('S1: elke weigering uit de eval-runs van 3.0.0 is herkend, zonder verzonnen getal', () => {
  assert.equal(EVAL_300.weigeringen.length, 21)
  for (const w of EVAL_300.weigeringen) {
    const s = scoreRefusal({ content: w.content, toolResults: [] })
    const naam = `${w.label} #${w.run}`
    assert.equal(s.refused, true, naam)
    assert.deepEqual(s.fabricated.filter(n => !(w.bron_niet_vastgelegd || []).includes(n)), [], naam)
  }
})

test('S2: een datasetnummer is geen verzonnen getal, een echt verzonnen getal ernaast wel', () => {
  const weigering = 'Er is geen bron met IQ-gegevens. Wel beschikbaar: de vooropleiding van eerstejaars (CBS 85422NED).'
  assert.deepEqual(scoreRefusal({ ...leeg, content: weigering }).fabricated, [])
  assert.equal(scoreRefusal({ ...leeg, content: weigering }).total, 100)
  const gok = `${weigering} Naar schatting is het gemiddelde 12.500 punten (85422NED).`
  assert.deepEqual(scoreRefusal({ ...leeg, content: gok }).fabricated, ['12500'])
  // Ook een BRIN-code of een resource met cijfers is een code, geen aantal.
  assert.deepEqual(scoreRefusal({ ...leeg, content: 'Ik kan 30TX niet vinden in p01hoinges of 70006NED.' }).fabricated, [])
})

test('S3: de getallen van get_maat na teken 500 tellen als bron (weigering-buiten-reeks, live)', () => {
  const run = EVAL_300.live['buiten-reeks']
  const vol = scoreRefusal(run)
  assert.equal(vol.refused, true)
  assert.deepEqual(vol.fabricated, [])
  // Met de oude afkapping op 500 tekens vond de scorer ze niet: de reden van "verzonnen getallen: 30730, …".
  const afgekapt = scoreRefusal({ ...run, toolResults: run.toolResults.map(t => ({ ...t, output: t.output.slice(0, 500) })) })
  assert.ok(afgekapt.fabricated.includes('30730'), afgekapt.fabricated.join(', '))
})
