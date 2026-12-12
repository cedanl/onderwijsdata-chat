/**
 * Asserties op het formulier van een beurt (`expected.formulier`, #1331). Puur, zodat score-unit.mjs ze zonder app en
 * zonder LLM toetst.
 *
 * Een formulier uit code (agent/vaste_vragen.py) is geen toolaanroep: `must_call` met `formulier_voorleggen` ziet het
 * niet. Deze asserties lezen daarom het clarification-event zelf (`vragen`, door chatstream.js bewaard als
 * `r.clarification`), of het nu uit code of van het model komt. De vorm is `{ sleutels?, niet_aanbevolen?, zonder_sleutels? }`:
 * - `sleutels`: de `sleutel` van elke vraag die in het formulier moet staan, ook als hij alleen bij een keuze verschijnt
 *   (`alleen_bij`);
 * - `niet_aanbevolen`: hoofdletterongevoelige regexen, zoals must_mention; bij geen enkele vraag mag het label van de
 *   aanbevolen optie erop passen;
 * - `zonder_sleutels`: de `sleutel` van elke vraag die niet in het formulier mag staan (#1598: "eerstejaars bachelor" legt
 *   de definitie vast, dus geen vraag `definitie`).
 * Een case met `sleutels` of `niet_aanbevolen` eist een formulier: zonder formulier faalt hij. Een case met alleen
 * `zonder_sleutels` slaagt ook zonder formulier: geen formulier vraagt niets wat niet mag. Een ongeldige assertie (geen
 * object, een onbekende sleutel, geen lijst van namen, een kapotte regex) is een fout van de run, nooit een stille pass.
 */

const SLEUTELS = new Set(['sleutels', 'niet_aanbevolen', 'zonder_sleutels'])

const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v)
const isNamenlijst = v => Array.isArray(v) && v.every(s => typeof s === 'string' && s.trim() !== '')

function isRegex(patroon) {
  try {
    new RegExp(patroon, 'i')
    return true
  } catch {
    return false
  }
}

/** Wat er mis is aan een formulierassertie; leeg is geldig. */
export function controleerFormulier(verwacht) {
  if (!isObject(verwacht)) return ['formulier moet een object zijn']
  const uit = Object.keys(verwacht).filter(k => !SLEUTELS.has(k)).map(k => `formulier: onbekende sleutel: ${k}`)
  if ('sleutels' in verwacht && !isNamenlijst(verwacht.sleutels)) uit.push('formulier.sleutels moet een lijst van namen zijn')
  if ('zonder_sleutels' in verwacht && !isNamenlijst(verwacht.zonder_sleutels)) {
    uit.push('formulier.zonder_sleutels moet een lijst van namen zijn')
  }
  if ('niet_aanbevolen' in verwacht) {
    if (!isNamenlijst(verwacht.niet_aanbevolen)) uit.push('formulier.niet_aanbevolen moet een lijst van regexen zijn')
    else uit.push(...verwacht.niet_aanbevolen.filter(p => !isRegex(p)).map(p => `formulier.niet_aanbevolen: geen geldige regex: ${p}`))
  }
  return uit
}

/** Eist de assertie een formulier? Alleen `zonder_sleutels` niet: geen formulier vraagt niets wat niet mag. */
const eistFormulier = verwacht => 'sleutels' in verwacht || 'niet_aanbevolen' in verwacht || !('zonder_sleutels' in verwacht)

/**
 * De uitslag: { sleutels: { naam: aanwezig }, zonder: { naam: aanwezig }, verboden: [{ sleutel, label, patroon }],
 * geslaagd }; zonder formulier { geen_formulier: true, geslaagd } (geslaagd alleen bij een assertie met alleen
 * `zonder_sleutels`), bij een ongeldige assertie { ongeldig, geslaagd: false }. `formulier` is `r.clarification` van
 * chatstream.js ({ id, vragen, vast }) of null.
 */
export function toetsFormulier(formulier, verwacht) {
  const fouten = controleerFormulier(verwacht)
  if (fouten.length) return { ongeldig: fouten.join('; '), geslaagd: false }
  if (!formulier) return { geen_formulier: true, geslaagd: !eistFormulier(verwacht) }
  const vragen = Array.isArray(formulier.vragen) ? formulier.vragen : []
  const aanwezig = new Set(vragen.map(v => v?.sleutel))
  const sleutels = Object.fromEntries((verwacht.sleutels || []).map(s => [s, aanwezig.has(s)]))
  const zonder = Object.fromEntries((verwacht.zonder_sleutels || []).map(s => [s, aanwezig.has(s)]))
  const verboden = []
  for (const v of vragen) {
    const label = (v?.opties || []).find(o => o?.aanbevolen)?.label
    if (typeof label !== 'string') continue
    const patroon = (verwacht.niet_aanbevolen || []).find(p => new RegExp(p, 'i').test(label))
    if (patroon !== undefined) verboden.push({ sleutel: v.sleutel, label, patroon })
  }
  const geslaagd = Object.values(sleutels).every(Boolean) && !Object.values(zonder).some(Boolean) && verboden.length === 0
  return { sleutels, zonder, verboden, geslaagd }
}

/** Eén regel per misser, voor `fouten` en de log. */
export function formulierFouten(uitslag) {
  if (!uitslag || uitslag.geslaagd) return []
  if (uitslag.ongeldig) return [`formulier ongeldig: ${uitslag.ongeldig}`]
  if (uitslag.geen_formulier) return ['formulier: geen formulier']
  return [
    ...Object.entries(uitslag.sleutels).filter(([, ok]) => !ok).map(([s]) => `formulier: vraag ontbreekt: ${s}`),
    ...Object.entries(uitslag.zonder || {}).filter(([, er]) => er).map(([s]) => `formulier: vraag mag niet: ${s}`),
    ...uitslag.verboden.map(f => `formulier: ${f.sleutel}: aanbevolen "${f.label}" mag niet (${f.patroon})`),
  ]
}
