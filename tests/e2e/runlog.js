/**
 * De uitslag van elke eval-run op schijf, en de verslagen daaruit na de hele run (#753).
 *
 * Playwright start na een mislukte test een nieuwe worker. Een stand in het geheugen van de spec raakte dan kwijt,
 * en `afterAll` schreef per worker een verslag met alleen de laatste vragen: het slagingspercentage, het rapportverslag
 * (#752) en de kritieke set misten zo juist de runs die faalden. Nu legt elke run één regel vast in
 * `eval_results/runs.jsonl`; `eval-setup.js` wist dat bestand vóór de run en `eval-teardown.js` bouwt de verslagen na
 * alle workers. `verslagen` is puur, zodat score-unit.mjs het zonder app en zonder LLM toetst.
 */
import { appendFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { kritiekVerslag, nieuweStand, samenvatting, voegRunToe } from './kritiek.js'
import { nieuweMatrix, rapport, voegToe } from './matrix.js'
import { rapportVerslag } from './rapportscore.js'

const __dirname = dirname(fileURLToPath(import.meta.url))
export const RESULTATEN = resolve(__dirname, '..', '..', 'eval_results')
const RUNS = resolve(RESULTATEN, 'runs.jsonl')

/**
 * De startregel van één run in de joblog (#1725): "VRAAG start <label>#<run> (<model>)". De log toont zo waar een run
 * stilstaat, ook als de vraag nooit een uitslag geeft. Elke vraag en elk rapportscenario logt hem vóór de eerste beurt.
 */
export function startRegel(label, beurt, model) {
  return `VRAAG start ${label}#${beurt} (${String(model).split('/').pop()})`
}

/**
 * De regel van één vraag-run: naast de uitslag het volle antwoord (`content`) en de volle tooluitvoer (`toolResults`, per
 * tool `name` en `output`, zoals de server haar stuurde), zonder inkorting (#1471). Puur, zodat score-unit.mjs hem toetst.
 */
export function vraagRegel({ model, ev, r, scores, fouten }) {
  return {
    soort: 'vraag', model, gebruikt: r.gebruiktModel, label: ev.label, fouten, tools: r.toolCalls, bronnen: r.bronnen,
    ...(scores.must_call && { must_call: scores.must_call }),
    content: r.content ?? '',
    toolResults: (r.toolResults || []).map(t => ({ name: t.name, output: t.output ?? '' })),
  }
}

/**
 * Eén run: { soort: 'vraag', model, gebruikt, label, fouten, tools, bronnen, must_call?, content, toolResults }
 * (vraagRegel) of { soort: 'rapport', scenario, model, fouten }. `gebruikt` is het model dat de server volgens
 * `manifest.model` gebruikte (null zonder message_end), `tools` zijn de toolnamen in volgorde, `bronnen` per aanroep
 * met een bron { tool, dataset_id?, resource?, maat? }, `must_call` de uitslag per toolassertie (#1243, toolasserties.js); elke regel krijgt `op`, het tijdstip (#909).
 */
export function legVast(run) {
  mkdirSync(RESULTATEN, { recursive: true })
  // Met het tijdstip: test volgt main, dus een deploy tijdens de run is zo aan de runs te koppelen (#909).
  appendFileSync(RUNS, JSON.stringify({ ...run, op: new Date().toISOString() }) + '\n')
}

export function wisRuns() {
  rmSync(RUNS, { force: true })
}

export function leesRuns() {
  if (!existsSync(RUNS)) return []
  return readFileSync(RUNS, 'utf-8').split('\n').filter(Boolean).map(regel => JSON.parse(regel))
}

/** De verslagen uit de runs; een soort zonder runs geeft geen verslag. */
export function verslagen(runs, evals, { herhalingen = 1, gemeten_op = new Date().toISOString().slice(0, 10) } = {}) {
  const uit = {}
  const vragen = runs.filter(r => r.soort === 'vraag')
  if (vragen.length) {
    const matrix = nieuweMatrix()
    const stand = nieuweStand()
    const perLabel = Object.fromEntries(evals.map(ev => [ev.label, ev]))
    const gebruikt = {}
    for (const r of vragen) {
      voegToe(matrix, r.model, r.label, r.fouten.length === 0)
      if (r.gebruikt) (gebruikt[r.model] ??= []).push(r.gebruikt)
      if (perLabel[r.label]) voegRunToe(stand, r.model, perLabel[r.label], r.fouten)
    }
    uit.slagingspercentage = rapport(matrix, { herhalingen, gemeten_op, gebruikt })
    uit.kritiek = kritiekVerslag(stand, evals, { herhalingen, gemeten_op })
    const toolasserties = mustCallVerslag(vragen)
    if (Object.keys(toolasserties).length) uit.must_call = { gemeten_op, herhalingen, modellen: toolasserties }
  }
  const rapporten = runs.filter(r => r.soort === 'rapport')
  if (rapporten.length) uit.rapport = rapportVerslag(rapporten, { herhalingen, gemeten_op })
  return uit
}

/**
 * Per model, vraag en toolassertie in hoeveel runs ze slaagde (#1243): { model: { label: [{ tool, args?, min_count,
 * runs, geslaagd }] } }, of { ongeldig, runs, geslaagd: 0 } bij een ongeldige assertie. Alleen vragen met must_call.
 */
export function mustCallVerslag(vragen) {
  const uit = {}
  for (const r of vragen) {
    if (!Array.isArray(r.must_call)) continue
    const cellen = ((uit[r.model] ??= {})[r.label] ??= [])
    r.must_call.forEach((u, i) => {
      const { aantal: _aantal, geslaagd, ...assertie } = u
      const cel = (cellen[i] ??= { ...assertie, runs: 0, geslaagd: 0 })
      cel.runs += 1
      if (geslaagd) cel.geslaagd += 1
    })
  }
  return uit
}

/** Schrijf elk verslag als eval_results/<soort>-<datum>.json; de regels van de kritieke set gaan naar de log. */
export function schrijfVerslagen(evals, opties = {}) {
  const alle = verslagen(leesRuns(), evals, opties)
  mkdirSync(RESULTATEN, { recursive: true })
  for (const [soort, verslag] of Object.entries(alle)) {
    writeFileSync(resolve(RESULTATEN, `${soort}-${verslag.gemeten_op}.json`), JSON.stringify(verslag, null, 2) + '\n')
  }
  return alle.kritiek ? samenvatting(alle.kritiek) : []
}
