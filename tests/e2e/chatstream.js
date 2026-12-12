/**
 * Het WebSocket-contract van /api/chat voor de e2e-runners (CH-28, #436). Puur waar het kan,
 * zodat score-unit.mjs het zonder app en zonder LLM toetst.
 *
 * - Het token gaat mee als subprotocol ("bearer", <token>), zoals de frontend doet; de server
 *   leest geen ?token= meer (routes/chat.py).
 * - Het antwoord is de `content` van message_end. Losse text_delta's zijn alleen een tussenstand:
 *   na message_cancel (een ingetrokken versie) tellen ze niet meer mee.
 * - Een einde met `aborted` of `partial` is geen geldig einde.
 * - Een formulier (`clarification` met `vragen`) telt als aanroep van `formulier_voorleggen` in `aanroepen`, voor
 *   must_call; niet in `toolCalls`. Een beurt die op het formulier eindigt, is een geldig einde als de eval het formulier
 *   verwacht (zie poorten).
 * - De vervolgvragen van message_end staan in `vervolgvragen`, voor expected.vervolgvragen (vervolgasserties.js).
 * - De omgeving komt uit EVAL_BASE_URL (standaard de lokale app) en de inloggegevens uit
 *   EVAL_USERNAME/EVAL_PASSWORD (standaard admin/admin): zo draait dezelfde runner tegen de
 *   testomgeving als synthetische controle, los van de modelantwoordketen (#169).
 */
export const BASE_URL = (process.env.EVAL_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

/** De WebSocket-URL van /api/chat bij een http(s)-basis: https wordt wss. */
export function wsUrl(base = BASE_URL) {
  return base.replace(/^http/, 'ws').replace(/\/+$/, '') + '/api/chat'
}

export const WS_URL = wsUrl()

/** Gebruikersnaam en wachtwoord voor /api/auth/login, uit de omgeving of de lokale standaard. */
export function inloggegevens(env = process.env) {
  return { username: env.EVAL_USERNAME || 'admin', password: env.EVAL_PASSWORD || 'admin' }
}

// De limieten van de app tegen één account (#444, #504): 30 verzoeken die het model kosten per 10 minuten, en 5
// inlogpogingen per minuut. Een eval-run stelt er meer, en na een mislukte test logt een nieuwe worker opnieuw in.
// Zonder te wachten faalde de run van 04-11 vanaf de tiende minuut op elke vraag (#909).
const MAX_WACHTRONDES = 5
// Boven een minuut noemt de melding minuten, naar boven afgerond (#1670): "over 10 minuten", "over 45 seconden".
const LIMIET = /Te veel verzoeken in korte tijd\. Probeer het over (\d+) (seconden?|minuut|minuten) opnieuw\./

/** De wachttijd in seconden uit de melding van de berichtlimiet; null bij een andere of geen melding. */
export function limietWacht(melding) {
  const m = LIMIET.exec(melding || '')
  if (!m) return null
  return m[2].startsWith('minu') ? Number(m[1]) * 60 : Number(m[1])
}

export const slaap = (ms) => new Promise(klaar => setTimeout(klaar, ms))

/**
 * Het token van /api/auth/login met de inloggegevens uit de omgeving; bij 429 eerst de Retry-After afwachten.
 * Elke runner kiest een model, dus het account krijgt daarna "Geavanceerd" aan (zie geavanceerdAan).
 */
export async function haalToken(base = BASE_URL) {
  for (let ronde = 0; ; ronde++) {
    const resp = await fetch(`${base}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(inloggegevens()),
    })
    if (resp.status !== 429 || ronde >= MAX_WACHTRONDES) {
      const token = (await resp.json()).token
      await geavanceerdAan(token, base)
      return token
    }
    const wacht = Number(resp.headers.get('retry-after')) || 60
    console.log(`  INLOGLIMIET: ${wacht} s wachten`)
    await slaap((wacht + 1) * 1000)
  }
}

/**
 * Zet "Geavanceerd" aan voor het account van dit token (#1269). Met login neemt de server de modelkeuze uit `settings`
 * alleen over als die instelling aan staat; anders draait elke vraag op het standaardmodel terwijl het verslag het
 * gekozen model noemt. Zonder login (404) neemt de server de keuze al over. Lukt het niet, dan een fout: een
 * modelvergelijking die stil het standaardmodel meet, is erger dan een rode run.
 */
export async function geavanceerdAan(token, base = BASE_URL) {
  const resp = await fetch(`${base}/api/mijn-gegevens/geavanceerd`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ geavanceerd: true }),
  })
  if (resp.status === 404) return
  const aan = resp.ok && (await resp.json()).geavanceerd === true
  if (!aan) throw new Error(`Geavanceerd aanzetten voor het eval-account mislukt (HTTP ${resp.status}): de modelkeuze telt dan niet`)
}

/**
 * Het model dat een message_end noemt (`manifest.model`, het id dat de server koos) naast het gevraagde: { gebruiktModel,
 * fout }. De server valt stil terug op het standaardmodel als het gevraagde niet in het aanbod staat
 * (`core.config.toegestaan_model`); een vergelijking die dan het gevraagde model noemt, meet het verkeerde. Een afwijking
 * is een fout ("model X niet beschikbaar, Y gebruikt"), net als een gewoon antwoord zonder `manifest.model`. Een einde
 * zonder model (afgebroken, gedeeltelijk of een tekst uit code, `vast`) draagt geen manifest en is geen fout: de
 * poorten keuren de eerste twee al af, en een tekst uit code gebruikt geen model. Zonder gevraagd model (het
 * standaardmodel) is er niets te vergelijken.
 */
export function modelVanEinde(gevraagd, event) {
  const m = event?.manifest?.model
  const gebruiktModel = typeof m === 'string' && m ? m : null
  if (!gevraagd) return { gebruiktModel, fout: null }
  if (!gebruiktModel) {
    const zonderModel = event?.aborted || event?.partial || event?.vast === true
    return { gebruiktModel, fout: zonderModel ? null : `model ${gevraagd}: message_end zonder manifest.model, het gebruikte model is onbekend` }
  }
  return { gebruiktModel, fout: gebruiktModel === gevraagd ? null : `model ${gevraagd} niet beschikbaar, ${gebruiktModel} gebruikt` }
}

/**
 * De modellen uit `modellen` die niet in het aanbod van `/api/settings/config` staan (`models[].id`); een config zonder
 * modellijst heeft geen aanbod, dus dan ontbreken ze allemaal.
 */
export function buitenAanbod(modellen, config) {
  const aanbod = new Set((Array.isArray(config?.models) ? config.models : []).map(m => m?.id))
  return modellen.filter(m => !aanbod.has(m))
}

/**
 * Stop de run vóór de eerste vraag als een model uit `modellen` (TEST_MODELS) niet in het aanbod van de server staat: de
 * server zou het stil vervangen door zijn standaardmodel. Geeft de server de config niet (geen login, 401/404), dan geen
 * vooraf-controle; de controle per beurt (modelVanEinde) blijft.
 */
export async function controleerAanbod(token, modellen, base = BASE_URL) {
  if (!modellen.length) return
  const resp = await fetch(`${base}/api/settings/config`, { headers: { Authorization: `Bearer ${token}` } })
  if (!resp.ok) {
    console.log(`  AANBOD: /api/settings/config gaf HTTP ${resp.status}; geen vooraf-controle van de modellen`)
    return
  }
  const config = await resp.json()
  const ontbreekt = buitenAanbod(modellen, config)
  if (ontbreekt.length) {
    const aanbod = (config?.models || []).map(m => m.id).join(', ') || '(leeg)'
    const standaard = config?.default_model ? ` (${config.default_model})` : ''
    throw new Error(`model ${ontbreekt.join(', ')} niet in het aanbod van de server (${aanbod}); de server zou het standaardmodel${standaard} gebruiken`)
  }
}

/**
 * Doe `verzoek` opnieuw zolang de berichtlimiet het weigert, na de wachttijd uit de melding. Alleen als er nog niets
 * gebeurde: de server weigert vóór de run, dus het gesprek kent het geweigerde verzoek niet.
 */
export async function binnenLimiet(verzoek, wachtFn = slaap) {
  for (let ronde = 0; ; ronde++) {
    const uit = await verzoek()
    const wacht = limietWacht(uit.error)
    if (wacht === null || ronde >= MAX_WACHTRONDES || uit.toolCalls?.length || uit.content) return uit
    console.log(`  BERICHTLIMIET: ${wacht} s wachten`)
    await wachtFn((wacht + 1) * 1000)
  }
}

/** De subprotocollen voor `new WebSocket(WS_URL, protocollen(token))`, zoals de frontend ze stuurt. */
export function protocollen(token) {
  return ['bearer', token]
}

export function nieuwAntwoord() {
  return {
    toolCalls: [], aanroepen: [], bronnen: [], toolResults: [], delen: [], content: '', ingetrokken: 0, einde: null, error: null,
    clarification: null, gebruiktModel: null, vervolgvragen: [],
  }
}

// De argumenten van tool_start die zeggen welke bron en dataset een tool aanspreekt (#909).
const BRONARGUMENTEN = ['dataset_id', 'resource', 'maat']

/** Welke bron een tool_start aanspreekt, als { tool, dataset_id?, resource?, maat? }; null bij een tool zonder bron. */
export function bronVan(event) {
  const input = event.input && typeof event.input === 'object' ? event.input : {}
  const gekozen = BRONARGUMENTEN.filter(k => input[k] !== undefined && input[k] !== null && input[k] !== '')
  return gekozen.length ? { tool: event.name, ...Object.fromEntries(gekozen.map(k => [k, input[k]])) } : null
}

/** Verwerk één server-event in het antwoord (muteert en geeft het terug). */
export function verwerk(a, event) {
  switch (event.type) {
    case 'tool_start': {
      a.toolCalls.push(event.name)
      // De naam en de volledige input, voor de toolasserties van must_call (#1243); null bij kapotte argumenten.
      a.aanroepen.push({ tool: event.name, input: event.input ?? null })
      const bron = bronVan(event)
      if (bron) a.bronnen.push(bron)
      break
    }
    case 'tool_end':
      // De volle uitvoer zoals de server haar stuurt (hoogstens 2000 tekens, agent/loop.py): op 500 afgekapt vielen de
      // rijen van get_maat weg en vond de bron-check waarden na teken 500 niet (#1471, S3).
      a.toolResults.push({ name: event.name, output: event.output || '' })
      break
    case 'text_delta':
      a.delen.push(event.content || '')
      break
    case 'message_cancel':
      // De versie tot nu toe is ingetrokken: wat volgt, vervangt haar.
      a.delen = []
      a.ingetrokken += 1
      break
    case 'message_end':
      a.content = typeof event.content === 'string' ? event.content : a.delen.join('')
      a.einde = event.aborted ? 'afgebroken' : event.partial ? 'gedeeltelijk' : 'geldig'
      // De vervolgknoppen uit code, voor expected.vervolgvragen (vervolgasserties.js); zonder knoppen een lege lijst.
      a.vervolgvragen = Array.isArray(event.vervolgvragen) ? event.vervolgvragen : []
      break
    case 'clarification':
      // Het formulier, uit code of van het model, voor expected.formulier (#1331). Eén formulier per vraag
      // (agent/formulier.py, MAX_RONDES); een volgend vervangt het eerste niet. Het formulier van het model is een halt-tool
      // zonder tool_start: het eerste formulier met `vragen` telt in `aanroepen` als formulier_voorleggen, zodat must_call
      // het ziet (#1332). Niet in `toolCalls`: de zoeklimiet en total_tools blijven zoals ze waren. Het oude formaat
      // (`vraag` en `opties`, zonder `vragen`) is geen aanroep.
      if (a.clarification === null && Array.isArray(event.vragen)) {
        a.aanroepen.push({ tool: 'formulier_voorleggen', input: { vragen: event.vragen } })
      }
      a.clarification ??= { id: event.id ?? null, vragen: Array.isArray(event.vragen) ? event.vragen : [], vast: event.vast === true }
      break
    case 'error':
      a.error = event.message || 'onbekende fout'
      break
  }
  return a
}

/**
 * Verwacht de eval een formulier: `expected.formulier`, of een must_call-assertie die formulier_voorleggen vraagt (ook als
 * één van `a|b`; een verbod met `min_count: 0` niet, #1332)?
 */
export function verwachtFormulier(expected = {}) {
  const mustCall = Array.isArray(expected?.must_call) ? expected.must_call : []
  return expected?.formulier !== undefined || mustCall.some(a =>
    typeof a?.tool === 'string' && a.tool.split('|').includes('formulier_voorleggen') && a.min_count !== 0)
}

/**
 * De harde eisen aan elk resultaat, vóór enige score: één zachte totaalscore verbergt ze. Een beurt die op het
 * formulier eindigt (een formulier, geen message_end) is een geldig einde zonder tekst, maar alleen als de eval het
 * formulier verwacht (`expected`, #1332); een afgebroken of gedeeltelijk einde blijft ongeldig.
 */
export function poorten(r, expected = {}) {
  const opFormulier = verwachtFormulier(expected) && !!r.clarification && r.einde === null
  return {
    geldig_einde: r.einde === 'geldig' || opFormulier,
    tekst: (r.content || '').trim() !== '' || opFormulier,
    geen_fout: !r.error,
    geen_timeout: !r.timeout,
  }
}
