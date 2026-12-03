/**
 * Het antwoord van het harnas op een verduidelijkingsformulier (action `clarification_form`, docs/api.md). Puur, zodat
 * score-unit.mjs het zonder netwerk toetst; gesprek.js stuurt het frame.
 *
 * Per zichtbare vraag de aanbevolen optie (anders de eerste), bij `meerdere` een lijst met de aanbevolen opties (anders
 * de eerste). Een opgegeven keuze (`keuzes`: `{ <sleutel>: <label> }`, bij `meerdere` ook een lijst labels) wint. Een
 * vraag met `alleen_bij` is alleen zichtbaar als de gekozen waarde van die andere vraag de genoemde optie is; een
 * verborgen vraag krijgt geen antwoord. De vragen komen in volgorde: `alleen_bij` verwijst naar een eerdere vraag.
 */

const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v)

/** Een bruikbare vraag: een sleutel en minstens één optie met een label. */
function geldigeVraag(v) {
  return isObject(v) && typeof v.sleutel === 'string' && v.sleutel !== ''
    && Array.isArray(v.opties) && v.opties.length > 0
    && v.opties.every(o => isObject(o) && typeof o.label === 'string')
}

/** Is `event.vragen` een niet-lege lijst van bruikbare vragen? */
export function isFormulier(event) {
  return Array.isArray(event?.vragen) && event.vragen.length > 0 && event.vragen.every(geldigeVraag)
}

/**
 * De `antwoorden` van het frame: `{ <sleutel>: { keuze } }` of bij `meerdere` `{ keuzes: [..] }`. Bij een lege of
 * ongeldige lijst `null`: het harnas rondt de beurt dan af in plaats van te hangen.
 */
export function formulierAntwoord(event, keuzes = {}) {
  if (!isFormulier(event)) return null
  const gekozen = {}
  const antwoorden = {}
  for (const v of event.vragen) {
    const bij = v.alleen_bij
    if (isObject(bij) && !(gekozen[bij.vraag] || []).includes(bij.optie)) continue
    const aanbevolen = v.opties.filter(o => o.aanbevolen).map(o => o.label)
    const opgegeven = keuzes?.[v.sleutel]
    let labels
    if (opgegeven !== undefined && opgegeven !== null) labels = Array.isArray(opgegeven) ? opgegeven : [opgegeven]
    else labels = aanbevolen.length ? aanbevolen : [v.opties[0].label]
    if (v.meerdere) {
      antwoorden[v.sleutel] = { keuzes: labels }
    } else {
      labels = labels.slice(0, 1)
      antwoorden[v.sleutel] = { keuze: labels[0] }
    }
    gekozen[v.sleutel] = labels
  }
  return antwoorden
}

/**
 * Het frame dat het harnas op een `clarification`-event terugstuurt (gesprek.js). Een formulier (`vragen`, #1335):
 * `{ action: 'clarification_form', id, antwoorden }`. Het oude formaat uit opgeslagen gesprekken (`vraag` en `opties`):
 * `{ action: 'clarification_choice', choice }` met de aanbevolen optie, anders de eerste. `null` als er niets te kiezen
 * valt: het harnas rondt de beurt dan af.
 */
export function antwoordFrame(event, keuzes = {}) {
  if (event?.vragen !== undefined) {
    const antwoorden = formulierAntwoord(event, keuzes)
    return antwoorden ? { action: 'clarification_form', id: event.id, antwoorden } : null
  }
  const opties = Array.isArray(event?.opties) ? event.opties : []
  const keuze = opties.find(o => o?.aanbevolen) || opties[0]
  return keuze ? { action: 'clarification_choice', choice: keuze.label } : null
}
