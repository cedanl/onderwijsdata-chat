/**
 * Score voor de productievragen uit evaluations.json (#360, CH-28). Puur, zodat score-unit.mjs
 * hem zonder app en zonder LLM toetst.
 *
 * Eerst de poorten uit chatstream.js (geldig einde, tekst, geen fout, geen timeout): faalt er
 * één, dan is de score 0. Daarna valt elke eis apart te benoemen in `fouten`: verplichte tool,
 * dataset, term, referentiewaarde, bron, grafiek, percentage. Vóór CH-28 haalde een leeg antwoord met
 * 'Authentication rejected' 40 of 60 punten bij een grens van 30.
 *
 * Een referentiewaarde telt alleen als het eindantwoord haar bij haar jaar (en instelling, maat)
 * noemt; dat de tooluitvoer haar bevat, is een aparte uitkomst (#463, antwoord.js).
 *
 * `expected.must_call` toetst de toolaanroepen met hun argumenten (#1243, toolasserties.js): de uitslag per assertie
 * staat in `scores.must_call`, elke misser in `fouten`. De punten veranderen er niet door.
 *
 * `expected.formulier` toetst het formulier van de beurt (#1331, formulierasserties.js): de uitslag staat in
 * `scores.formulier`, elke misser in `fouten`, ook als de poorten falen of een beperking aanvaard is (het formulier komt
 * vóór het antwoord). De punten veranderen er niet door. Het formulier van het model telt voor must_call als aanroep van
 * `formulier_voorleggen`, en een beurt die op het formulier eindigt, haalt de poorten "geldig einde" en "tekst" als de
 * case het formulier verwacht (#1332, chatstream.js).
 *
 * `expected.vervolgvragen` toetst de vervolgknoppen van message_end (vervolgasserties.js): elke vervolgvraag past op
 * minstens één regex van `elk_noemt`. De uitslag staat in `scores.vervolgvragen`, elke misser in `fouten` (ook bij een
 * aanvaarde beperking); de punten veranderen er niet door.
 *
 * Een term uit `expected.must_not_mention` blijft een fout naast een aanvaarde beperking: een vastgelegde andere uitkomst
 * vervangt de data-eisen, niet een bewering die niet mag (#1723, punt 5).
 */
import { poorten } from './chatstream.js'
import { getallen, tegenspreekt, waardeInAntwoord, waardeInBron } from './antwoord.js'
import { scoreRefusal } from './refusal.js'
import { altijdFout, mustCallFouten, toetsMustCall } from './toolasserties.js'
import { formulierFouten, toetsFormulier } from './formulierasserties.js'
import { toetsVervolgvragen, vervolgvraagFouten } from './vervolgasserties.js'

/**
 * De tools die data teruggeven: een antwoord dat op een van hen rust, noemt zijn getallen niet zonder bron (stap 8). Elke
 * tool uit het toolregister (tools/schemas.py) staat hier of in GEEN_DATATOOLS in score-unit.mjs, zodat een nieuwe tool
 * bewust een kant kiest (#1471, S4: get_maat en compute_kpi ontbraken en gaven "getallen zonder datatool").
 */
export const DATATOOLS = Object.freeze([
  'get_maat', 'get_duo_data', 'get_cbs_data', 'get_rio_data', 'get_rio_instelling', 'query_data', 'run_analysis',
  'compute_kpi', 'koppel_data', 'get_uwv_vacatures', 'get_vacatures', 'get_ontstane_vacatures', 'get_roa_benchmark',
  'get_inspectieoordeel', 'get_inspectieoordeel_vo', 'get_mbo_indicatoren', 'get_rendement_mbo', 'get_accreditatie',
  'get_collegegeld', 'get_wo_personeel', 'get_bestuursfinancien', 'get_studiekeuze', 'get_kwaliteitsafspraken_mbo',
  'get_mbo_studenten_locatie', 'get_studenten_herkomst',
])

const JAARTAL = /^(?:19|20)\d{2}$/

export function scoreResult(r, ev) {
  const ex = ev.expected
  // Een beurt die op het formulier eindigt, haalt de poorten als de case het formulier verwacht (#1332).
  const scores = { poorten: poorten(r, ex) }

  // 1. Tool-efficiëntie: search_catalog binnen limiet?
  const searchCount = r.toolCalls.filter(t => t === 'search_catalog').length
  const maxSearch = ex.max_search_catalog || 3
  scores.search_within_limit = searchCount <= maxSearch
  scores.search_count = searchCount
  scores.total_tools = r.toolCalls.length

  // 2. Verplichte tools aanwezig?
  scores.required_tools = {}
  // 'get_duo_data|get_maat': één van de alternatieven is genoeg (#188: de vaste maat vervangt de laadstap).
  for (const tool of (ex.must_contain_tools || [])) {
    scores.required_tools[tool] = tool.split('|').some(t => r.toolCalls.includes(t))
  }
  scores.has_all_required = Object.values(scores.required_tools).every(Boolean)
  // Met welke argumenten (#1243): per assertie de uitslag; alleen als de case must_call heeft.
  if (ex.must_call !== undefined) scores.must_call = toetsMustCall(r.aanroepen, ex.must_call)
  // Welk formulier (#1331): de vragen van het clarification-event; alleen als de case formulier heeft.
  if (ex.formulier !== undefined) scores.formulier = toetsFormulier(r.clarification, ex.formulier)
  // Welke vervolgknoppen: alleen als de case vervolgvragen heeft.
  if (ex.vervolgvragen !== undefined) scores.vervolgvragen = toetsVervolgvragen(r.vervolgvragen, ex.vervolgvragen)

  // 3. Dataset-match: worden verwachte datasets genoemd in antwoord of tool output?
  const allText = r.content + ' ' + r.toolResults.map(t => t.output).join(' ')
  const allDatasets = [...(ex.datasets || []), ...(ex.datasets_alt || [])]
  const datasetIds = allDatasets.map(d => d.split(':')[1]).filter(Boolean)
  scores.datasets_found = datasetIds.filter(id => {
    const pattern = new RegExp(id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i')
    return pattern.test(allText)
  })
  scores.dataset_match = scores.datasets_found.length > 0

  // 4. Content-kwaliteit: verplichte termen aanwezig?
  scores.mentions = {}
  for (const term of (ex.must_mention || [])) {
    scores.mentions[term] = new RegExp(term, 'i').test(r.content)
  }
  // Termen die niet in het antwoord mogen, zoals een blok "Niet uit de data" zonder verzoek (#1036).
  scores.verboden = {}
  for (const term of (ex.must_not_mention || [])) {
    scores.verboden[term] = new RegExp(term, 'i').test(r.content)
  }
  scores.has_all_mentions = Object.values(scores.mentions).every(Boolean) &&
    !Object.values(scores.verboden).some(Boolean)

  // 5. Plot aanwezig als verwacht?
  if (ex.must_have_plot) {
    scores.has_plot = r.toolCalls.includes('create_plot')
  }

  // 6. Referentiewaarden: het eindantwoord bewijst de waarde (antwoordcorrectheid), de
  //    tooluitvoer los daarvan dat de bron haar gaf (bronophaalcorrectheid).
  const dp = ex.data_points
  if (dp?.reference_values) {
    const tolerantie = (dp.tolerance_pct ?? 10) / 100
    const sleutels = Object.keys(dp.reference_values)
    const toolOutputs = r.toolResults.map(t => t.output)
    scores.reference_checks = {}
    scores.bron_gevonden = {}
    for (const [sleutel, verwacht] of Object.entries(dp.reference_values)) {
      const anderen = sleutels.filter(s => s !== sleutel).map(s => dp.reference_values[s])
      const context = { sleutel, sleutels, verwacht, anderen, entiteit: dp.entity, maat: dp.maat, tolerantie }
      scores.reference_checks[sleutel] = waardeInAntwoord(r.content, context)
      scores.bron_gevonden[sleutel] = waardeInBron(toolOutputs, verwacht, { eenheid: dp.eenheid })
    }
  }

  // 7. Percentage aanwezig als verwacht?
  if (ex.data_points?.must_be_percentage) {
    scores.has_percentage = /%/.test(r.content) || /marktaandeel|aandeel|percentage/i.test(r.content)
  }

  // 8. Hallucinatie-risico: meer dan twee getallen boven 100 zonder datatool. Een jaartal (1900-2099) of schooljaar
  //    ("2011/'12", "2021/22") is geen waarde (#1723, punt 3), een code met letters ook niet (85423NED); een getal in
  //    Nederlandse notatie ("12.500") telt als 12500.
  const dataTools = r.toolCalls.filter(t => DATATOOLS.includes(t))
  const nums = [...new Set(getallen(r.content).filter(g => g.waarde > 100 && !JAARTAL.test(g.ruw)).map(g => g.waarde))]
  scores.hallucination_risk = dataTools.length === 0 && nums.length > 2

  // 9. Timeout
  scores.timeout = !!r.timeout

  // 10. Uitkomst: 'data' als elke data-eis gehaald is, 'beperking' als het antwoord een vooraf
  //     vastgelegde andere uitkomst geeft, anders 'geen'.
  const dataFouten = dataEisFouten(scores, allDatasets.length > 0)
  scores.uitkomst_id = dataFouten.length ? aanvaardeUitkomst(r.content, ex) : null
  scores.uitkomst = !dataFouten.length ? 'data' : scores.uitkomst_id ? 'beperking' : 'geen'

  // Totaalscore (0-100): de behaalde punten naar rato van de te behalen punten
  let total = 0, maxPoints = 0

  // Zoek-efficiëntie (20 punten)
  maxPoints += 20
  if (scores.search_within_limit) total += 20
  else if (searchCount <= maxSearch + 2) total += 10

  // Verplichte tools (20 punten)
  maxPoints += 20
  if (scores.has_all_required) total += 20
  else {
    const found = Object.values(scores.required_tools).filter(Boolean).length
    const needed = Object.keys(scores.required_tools).length
    if (needed > 0) total += Math.round(20 * found / needed)
  }

  // Dataset-match (20 punten)
  maxPoints += 20
  if (scores.dataset_match) total += 20

  // Content-kwaliteit (20 punten)
  maxPoints += 20
  if (scores.has_all_mentions) total += 20
  else {
    const found = Object.values(scores.mentions).filter(Boolean).length +
      Object.values(scores.verboden).filter(gevonden => !gevonden).length
    const needed = Object.keys(scores.mentions).length + Object.keys(scores.verboden).length
    if (needed > 0) total += Math.round(20 * found / needed)
  }

  // Geen hallucinatie (10 punten)
  maxPoints += 10
  if (!scores.hallucination_risk) total += 10

  // Geen timeout (10 punten)
  maxPoints += 10
  if (!scores.timeout) total += 10

  // Antwoordcorrectheid (20 punten): elke referentiewaarde exact in het eindantwoord
  const checks = Object.values(scores.reference_checks || {})
  if (checks.length) {
    maxPoints += 20
    total += Math.round(20 * checks.filter(c => c === 'exact').length / checks.length)
  }

  scores.fouten = fouten(scores, dataFouten)
  // Een leeg, mislukt of afgebroken resultaat scoort niets, hoe zuinig het ook zocht.
  scores.total = Object.values(scores.poorten).every(Boolean) ? Math.round(100 * total / maxPoints) : 0
  scores.max = 100

  return scores
}

/** Elke eis die faalt, apart benoemd; een zachte totaalscore mag er geen verbergen. */
function fouten(scores, dataFouten) {
  const uit = Object.entries(scores.poorten).filter(([, ok]) => !ok).map(([naam]) => `poort: ${naam}`)
  // Het formulier komt vóór het antwoord (#1331): zijn missers staan er ook bij een beurt die op het formulier stopt.
  const formulier = formulierFouten(scores.formulier)
  if (uit.length) return [...uit, ...formulier]
  if (scores.hallucination_risk) uit.push('getallen zonder datatool')
  // Een verboden toolaanroep en een ongeldige assertie (#1243) vervangt geen beperking: die blijven altijd staan. Een term
  // die niet mag ook niet: "een 4 is niet het exacte aantal" is fout, ook met de markers van een beperking (#1723).
  const altijd = [
    ...mustCallFouten((scores.must_call || []).filter(altijdFout)), ...formulier, ...vervolgvraagFouten(scores.vervolgvragen),
    ...Object.entries(scores.verboden).filter(([, gevonden]) => gevonden).map(([term]) => `term mag niet: ${term}`),
  ]
  // Een vooraf vastgelegde andere uitkomst ("niet per instelling beschikbaar") vervangt de data-eisen.
  if (scores.uitkomst === 'beperking') return [...uit, ...altijd]
  return [...uit, ...dataFouten, ...altijd]
}

/** De data-eisen die falen. 'close' is geen bewijs: alleen 'exact' haalt een referentiewaarde. */
function dataEisFouten(scores, datasetsVerwacht) {
  const uit = []
  for (const [tool, ok] of Object.entries(scores.required_tools)) if (!ok) uit.push(`tool ontbreekt: ${tool}`)
  // Een aanroep die ontbreekt of te weinig voorkomt, is een data-eis; een verbod staat in fouten() (#1243).
  uit.push(...mustCallFouten((scores.must_call || []).filter(u => !altijdFout(u))))
  if (datasetsVerwacht && !scores.dataset_match) uit.push('verwachte dataset niet gebruikt')
  for (const [term, ok] of Object.entries(scores.mentions)) if (!ok) uit.push(`term ontbreekt: ${term}`)
  for (const [k, v] of Object.entries(scores.reference_checks || {})) {
    if (v !== 'exact') uit.push(`referentiewaarde ontbreekt: ${k}`)
  }
  for (const [k, ok] of Object.entries(scores.bron_gevonden || {})) {
    if (!ok) uit.push(`bron: waarde niet in tooluitvoer: ${k}`)
  }
  if (scores.has_plot === false) uit.push('grafiek ontbreekt')
  if (scores.has_percentage === false) uit.push('percentage ontbreekt')
  return uit
}

/**
 * De id van de vastgelegde andere uitkomst die het antwoord geeft, of null. Elke marker moet
 * erin staan (hoofdletterongevoelige regex, zoals must_mention), en het antwoord mag bij geen
 * referentiewaarde een ander getal noemen.
 */
function aanvaardeUitkomst(content, ex) {
  if (tegenspreekt(content, ex.data_points)) return null
  const passend = (ex.acceptable_outcomes || []).find(u =>
    u.markers?.length && u.markers.every(m => new RegExp(m, 'i').test(content)))
  return passend?.id ?? null
}

/**
 * De score van een weigering (`expected.must_refuse`, refusal.js) met de poorten, de vlag voor kleine getallen en, als de
 * case ze heeft, de toolasserties (#1243): een weigering die toch een datatool aanroept die niet mag, faalt via foutenVan (kritiek.js).
 */
export function scoreWeigering(r, ev) {
  // Met expected.kleine_getallen telt ook een getal onder 100 buiten de tooluitvoer en de vraag (#1723, punt 6).
  const opties = { kleine_getallen: ev.expected.kleine_getallen === true, vraag: ev.message || '' }
  const scores = { ...scoreRefusal(r, opties), poorten: poorten(r, ev.expected) }
  if (ev.expected.must_call !== undefined) scores.must_call = toetsMustCall(r.aanroepen, ev.expected.must_call)
  // Een term die niet mag, ook bij een weigering: de algemene vaste zin is geen weigering van deze vraag (#1471, punt 5).
  scores.verboden = Object.fromEntries((ev.expected.must_not_mention || []).map(t => [t, new RegExp(t, 'i').test(r.content || '')]))
  if (Object.values(scores.verboden).some(Boolean)) scores.total = 0
  return scores
}
