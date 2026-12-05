/**
 * Asserties op de vervolgvragen van een beurt (`expected.vervolgvragen`). Puur, zodat score-unit.mjs ze zonder app en
 * zonder LLM toetst.
 *
 * De vervolgvragen staan in message_end (`vervolgvragen`, door chatstream.js bewaard als `r.vervolgvragen`) en komen uit
 * code (agent/vervolgvragen.py), niet van het model. De vorm is `{ elk_noemt }`:
 * - `elk_noemt`: hoofdletterongevoelige regexen, zoals must_mention; elke vervolgvraag moet op minstens één ervan passen
 *   (bij een antwoord over Albeda: `["Albeda", "landelijk"]`).
 * Een beurt zonder vervolgvragen slaagt: een vraag die de afbakening zou loslaten, mag ook afvallen. Een ongeldige
 * assertie (geen object, een onbekende sleutel, geen lijst van regexen, een kapotte regex) is een fout van de run, nooit
 * een stille pass.
 */

const SLEUTELS = new Set(['elk_noemt'])

const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v)
const isLijst = v => Array.isArray(v) && v.length > 0 && v.every(s => typeof s === 'string' && s.trim() !== '')

function isRegex(patroon) {
  try {
    new RegExp(patroon, 'i')
    return true
  } catch {
    return false
  }
}

/** Wat er mis is aan een vervolgvraagassertie; leeg is geldig. */
export function controleerVervolgvragen(verwacht) {
  if (!isObject(verwacht)) return ['vervolgvragen moet een object zijn']
  const uit = Object.keys(verwacht).filter(k => !SLEUTELS.has(k)).map(k => `vervolgvragen: onbekende sleutel: ${k}`)
  if (!isLijst(verwacht.elk_noemt)) uit.push('vervolgvragen.elk_noemt moet een lijst van regexen zijn')
  else uit.push(...verwacht.elk_noemt.filter(p => !isRegex(p)).map(p => `vervolgvragen.elk_noemt: geen geldige regex: ${p}`))
  return uit
}

/**
 * De uitslag: { missers: [vraag], geslaagd }; bij een ongeldige assertie { ongeldig, geslaagd: false }. `vragen` is
 * `r.vervolgvragen` van chatstream.js (een lijst van teksten; leeg zonder vervolgvragen).
 */
export function toetsVervolgvragen(vragen, verwacht) {
  const fouten = controleerVervolgvragen(verwacht)
  if (fouten.length) return { ongeldig: fouten.join('; '), geslaagd: false }
  const patronen = verwacht.elk_noemt.map(p => new RegExp(p, 'i'))
  const missers = (Array.isArray(vragen) ? vragen : []).filter(v => typeof v !== 'string' || !patronen.some(p => p.test(v)))
  return { missers, geslaagd: missers.length === 0 }
}

/** Eén regel per misser, voor `fouten` en de log. */
export function vervolgvraagFouten(uitslag) {
  if (!uitslag || uitslag.geslaagd) return []
  if (uitslag.ongeldig) return [`vervolgvragen ongeldig: ${uitslag.ongeldig}`]
  return uitslag.missers.map(v => `vervolgvragen: noemt geen van de verwachte termen: ${v}`)
}
