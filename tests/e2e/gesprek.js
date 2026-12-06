/**
 * Een gesprek over één WebSocket voor de e2e-runners: de sessie van de server hoort bij de verbinding, dus een
 * vervolgvraag en een rapport erna moeten over dezelfde socket (#752). `vraag` is één beurt zoals de chat hem
 * geeft; `rapport` vraagt het rapport op zoals de app dat doet (#751), met de onderzoeksvraag erbij.
 */
import { WebSocket } from 'ws'
import { antwoordFrame } from './formulierantwoord.js'
import { figuurIdsVoor } from './rapportscore.js'
import { WS_URL, binnenLimiet, modelVanEinde, nieuwAntwoord, protocollen, verwerk } from './chatstream.js'

// Na een message_end kan nog een verduidelijkingsvraag volgen (agent/run.py sluit eerst de
// lopende tekst af); pas als die uitblijft, is het antwoord af.
export const NA_EINDE_MS = 1_000
export const VRAAG_TIMEOUT_MS = 300_000
// Zoals REPORT_TIMEOUT_MS in de app (useChat.js): daarna geldt een rapport als mislukt.
export const RAPPORT_TIMEOUT_MS = 600_000
// De figuurkeuze van de app voor het rapport: puur, in rapportscore.js (zonder ws, zodat rapport-unit.mjs hem toetst).
export { figuurIdsVoor }

/**
 * Open een gesprek met `model`; het belooft het gesprek zodra de instellingen verstuurd zijn. `instellingen` komen erbij,
 * zoals de profielinstelling van een eval (`instelling`, #1267).
 */
export function verbind(token, model, url = WS_URL, instellingen = {}) {
  return new Promise((resolve) => {
    const ws = new WebSocket(url, protocollen(token))
    let luisteraar = null
    let verbroken = null

    ws.on('message', (raw) => {
      let event
      try { event = JSON.parse(raw.toString()) } catch { return }
      luisteraar?.(event)
    })
    // Een weigering bij de handshake (4001) of een verbroken verbinding is een fout, geen leeg succes.
    ws.on('error', (err) => { verbroken ??= `verbinding: ${err.message}`; luisteraar?.({ type: 'verbroken' }) })
    ws.on('close', (code) => { verbroken ??= `verbinding gesloten (${code})`; luisteraar?.({ type: 'verbroken' }) })

    /** Wacht tot `stap` met een uitkomst afrondt; daarna luistert niemand meer. */
    function wacht(timeoutMs, stap) {
      return new Promise((klaar) => {
        let af = false
        const rond = (uitkomst) => {
          if (af) return
          af = true
          clearTimeout(timer)
          luisteraar = null
          klaar(uitkomst)
        }
        const timer = setTimeout(() => rond({ timeout: true }), timeoutMs)
        luisteraar = (event) => stap(event, rond)
        if (verbroken) luisteraar({ type: 'verbroken' })
      })
    }

    const gesprek = {
      /**
       * Eén beurt: het antwoord zoals chatstream.verwerk het opbouwt, met `gebruiktModel` (`manifest.model` van message_end);
       * noemt de server een ander model dan het gevraagde, dan krijgt de beurt een fout en `modelFout` (modelVanEinde).
       * Een verduidelijking krijgt de aanbevolen optie, een formulier in één keer (`formulieren`: alle formulieren van de beurt). `opties.formulier` (`{ <sleutel>: <label> }`)
       * wint van de aanbeveling voor die vraag. Weigert de berichtlimiet de vraag, dan volgt hij opnieuw na de wachttijd (#909).
       */
      vraag(tekst, timeoutMs = VRAAG_TIMEOUT_MS, opties = {}) {
        return binnenLimiet(() => eenVraag(tekst, timeoutMs, opties))
      },

      /** De beurten met data die de app bij "Genereer rapport" als checklist toont (#908): { items }, anders { error } of { timeout }. */
      checklist(timeoutMs = 10_000) {
        ws.send(JSON.stringify({ action: 'report_checklist' }))
        return wacht(timeoutMs, (event, rond) => {
          if (event.type === 'verbroken') return rond({ error: verbroken })
          if (event.type === 'report_checklist') return rond({ items: event.items || [] })
          if (event.type === 'error') return rond({ error: event.message || event.type })
        })
      },

      /**
       * Het rapport: { spec } bij report_ready, anders { error } of { timeout }. `beurten`: de beurten die aanstaan (#908).
       * Eerst de checklist: de figuren van de beurten die aanstaan gaan mee als `figuren`, zoals de app ze standaard
       * aanvinkt (#993, #1471); zonder figuren (of zonder checklist) gaat er geen `figuren` mee.
       * Net als een vraag opnieuw na de wachttijd van de berichtlimiet (#909).
       */
      rapport(opties = {}, timeoutMs = RAPPORT_TIMEOUT_MS) {
        return binnenLimiet(async () => {
          const lijst = await gesprek.checklist()
          const figuren = figuurIdsVoor(lijst.items, opties.beurten)
          return eenRapport({ ...opties, ...(figuren.length && { figuren }) }, timeoutMs)
        })
      },

      sluit() {
        try { ws.close() } catch {}
      },
    }

    async function eenVraag(tekst, timeoutMs, { formulier: keuzes = {} } = {}) {
      const antwoord = nieuwAntwoord()
      const formulieren = []
      let naEinde = null
      ws.send(JSON.stringify({ action: 'message', content: tekst }))
      const extra = await wacht(timeoutMs, (event, rond) => {
        if (event.type === 'verbroken') return rond(antwoord.einde ? {} : { error: antwoord.error || verbroken })
        verwerk(antwoord, event)
        if (event.type === 'clarification') {
          clearTimeout(naEinde)
          antwoord.einde = null
          // Het formulier (clarification met `vragen`, #1335): één frame met een antwoord per zichtbare vraag. Het oude
          // formaat uit opgeslagen gesprekken (`opties` en `vraag`): clarification_choice (antwoordFrame).
          const frame = antwoordFrame(event, keuzes)
          if (!frame) {
            if (event.vragen !== undefined) console.log('  CLARIFY: formulier zonder bruikbare vragen; de beurt eindigt')
            return rond({})
          }
          if (frame.action === 'clarification_form') {
            formulieren.push({ id: event.id ?? null, vragen: event.vragen })
            console.log(`  CLARIFY: formulier ${event.id ?? ''} → ${JSON.stringify(frame.antwoorden)}`)
          } else {
            console.log(`  CLARIFY: "${event.vraag}" → "${frame.choice}"`)
          }
          setTimeout(() => ws.send(JSON.stringify(frame)), 500)
          return
        }
        if (event.type === 'error') {
          console.log(`  ERROR: ${event.message}`)
          rond({})
        }
        if (event.type === 'message_end') {
          // Het model dat de server werkelijk gebruikte; wijkt het af van het gevraagde, dan faalt de beurt.
          const { gebruiktModel, fout } = modelVanEinde(model, event)
          if (gebruiktModel) antwoord.gebruiktModel = gebruiktModel
          if (fout) {
            console.log(`  MODEL: ${fout}`)
            antwoord.error = fout
            antwoord.modelFout = fout
          }
          clearTimeout(naEinde)
          naEinde = setTimeout(() => rond({}), NA_EINDE_MS)
        }
      })
      clearTimeout(naEinde)
      return { ...antwoord, formulieren, ...extra }
    }

    function eenRapport({ onderzoeksvraag, auteur = 'eval', beurten, figuren } = {}, timeoutMs) {
      const vraag = (onderzoeksvraag || '').trim()
      ws.send(JSON.stringify({
        action: 'generate_report', author: auteur, ...(vraag && { onderzoeksvraag: vraag }), ...(Array.isArray(beurten) && { beurten }),
        ...(Array.isArray(figuren) && figuren.length && { figuren }),
      }))
      return wacht(timeoutMs, (event, rond) => {
        if (event.type === 'verbroken') return rond({ error: verbroken })
        if (event.type === 'report_ready') return rond({ spec: event.spec })
        if (event.type === 'report_error') return rond({ error: event.message || 'report_error zonder melding' })
        if (event.type === 'report_cancelled') return rond({ error: 'rapport geannuleerd' })
        // Een weigering vóór de run (busy, verzoeklimiet, te lange vraag) komt als busy of error.
        if (event.type === 'busy' || event.type === 'error') return rond({ error: event.message || event.type })
      })
    }

    ws.on('open', () => {
      ws.send(JSON.stringify({ action: 'settings', settings: { ...instellingen, model } }))
      setTimeout(() => resolve(gesprek), 200)
    })
    // Gaat de verbinding meteen mis, dan meldt de eerste stap dat; het gesprek bestaat dan toch.
    ws.once('close', () => resolve(gesprek))
  })
}

/** Eén losse vraag in een eigen gesprek, zoals real-questions.spec.js die stelt; met `gebruiktModel` zoals `vraag`. */
export async function losseVraag(token, tekst, model, timeoutMs = VRAAG_TIMEOUT_MS, instellingen = {}, opties = {}) {
  const gesprek = await verbind(token, model, WS_URL, instellingen)
  try {
    return await gesprek.vraag(tekst, timeoutMs, opties)
  } finally {
    gesprek.sluit()
  }
}
