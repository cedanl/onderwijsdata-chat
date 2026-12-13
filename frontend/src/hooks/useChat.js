import { useState, useEffect, useRef, useCallback } from 'react'
import { chatSocket, checkSession, endSession, getToken, onTokenRefreshed } from '../auth'
import { trimHistory } from '../contextLimits'
import { zijnBronlinks } from '../bronLink'
import { endStep, stopOpenSteps } from '../toolSteps'
import { closeWithoutText, metDeeltekst, withdrawText } from '../turnTrace'
import { HERSTART, createHeartbeat, createRetry, opgevenBij, watchNetwork } from '../socketHealth'
import { vervolgvragenTekst } from '../vervolgvragen'
import { reportBlockReason } from '../reportBlockReason'
import { markeerWeggegaan } from '../weggegaan'
import { regelUit } from '../getalWacht'
import { vasteMaat } from '../vasteMaat'
import { hoofdgetalUit, metHoofdgetal } from '../eigenGetal'
import { actualiteitRegels } from '../voorbehoud'
import { aanpasTekst, planUit } from '../planState'
import { antwoordTekst, formulierTekst, formulierUit } from '../formulierState'
import { useVerbruik } from './useVerbruik'
import { preloadPlot } from '../components/LazyPlot'

// A report without report_ready after this long counts as failed (#219). Reports take
// a few minutes (#417); the server ends a report itself after GENEREER_TIMEOUT_S (8 min, #759), which
// tests/test_rapport_bronstoring.py keeps below this value, so its reason arrives before this cut-off.
export const REPORT_TIMEOUT_MS = 10 * 60 * 1000
// After this long without an end event the report progress says it takes longer than normal (#1050).
export const REPORT_SLOW_MS = 2 * 60 * 1000
// How long the toast with the reason a report cannot start stays up (#648).
export const REASON_TOAST_MS = 4000
// How long the dialog waits for the checklist of turns with data before it goes on without (#908).
export const CHECKLIST_TIMEOUT_MS = 5000

// A clarification question stays in: without it a restored choice ("2023/24") answers nothing (#109).
// An answer that was stopped or cut off by a dropped connection goes along marked `afgebroken`, even
// without text: the server then closes that turn, so the next question does not continue it (#548).
const afgebroken = m => !!(m.interrupted || m.stopped)

// Cut like the server (#789): at most maxHistory messages, the first question stays.
export function buildHistory(messages, maxHistory) {
  const history = messages
    .filter(m =>
      (m.role === 'user' || m.role === 'assistant') &&
      (m.content || afgebroken(m)) &&
      !m.isError &&
      !m.figures &&
      !m.starterQuestions &&
      // De uitkomst bij een eigen getal (#1258) komt uit code en noemt een getal van de gebruiker: niet naar het model.
      !m.verschilverklaring
    )
    .map(m => ({ role: m.role, content: m.content || '', ...(afgebroken(m) && { afgebroken: true }) }))
  return trimHistory(history, maxHistory)
}

const NO_REPORT_PROGRESS = { steps: 0, label: null }
// The checklist of turns with data for "Genereer rapport" (#908): not asked yet, or 'laden', 'klaar' (with the items) or 'fout'.
const GEEN_CHECKLIST = null
const itemsUit = ev => (Array.isArray(ev.items) ? ev.items.filter(i => Number.isInteger(i?.beurt) && typeof i.vraag === 'string') : null)

// maxHistory: the server's MAX_HISTORY from /api/config (#789); without it the constant.
// geavanceerd: "Geavanceerd" staat aan (#1269). Zonder login beslist de server daarover alleen met de boolean in het
// bericht (de plankaart, #1268); met login leest hij de database en telt de boolean niet.
export function useChat({ maxHistory, geavanceerd = false } = {}) {
  const [messages, setMessages] = useState([])
  // Het plan waarop de server wacht (#1268): alleen die kaart kan nog "Klopt, ga door". Een nieuwe vraag, een nieuwe
  // verbinding of een ander gesprek maakt het leeg.
  const [openPlanId, setOpenPlanId] = useState(null)
  // Het verduidelijkingsformulier waarop de server wacht (#1306): alleen dat formulier kan nog bevestigen of, na het
  // antwoord, "Wijzig". Net als openPlanId leeg bij een nieuwe vraag, een nieuwe verbinding of een ander gesprek.
  const [openFormulierId, setOpenFormulierId] = useState(null)
  const geavanceerdRef = useRef(geavanceerd)
  useEffect(() => { geavanceerdRef.current = geavanceerd })
  const [busy, setBusy] = useState(false)
  // The stop button was pressed and the server has not ended the run yet (#1087): the button says so.
  const [stopping, setStopping] = useState(false)
  const [thinking, setThinking] = useState(false)
  // The server calls the current run slow after RUN_SLOW_S (#599); the next question starts without.
  const [slow, setSlow] = useState(false)
  const [toasts, setToasts] = useState([])
  const [connected, setConnected] = useState(false)
  // Geen eigen pogingen meer (#783): 'weg' na de laatste, 'te_veel' als de server nog een venster weigerde.
  const [opgegeven, setOpgegeven] = useState(null)
  // De server sloot de socket voor een uitrol (1012, #677): de voettekst zegt dat, tot een socket weer opent.
  const [bijwerken, setBijwerken] = useState(false)
  // De stand van het tokenbudget (#1463): uit het event `usage` en GET /api/usage; null zolang er niets te tonen is.
  const [verbruik, verbruikUitEvent] = useVerbruik(connected)
  const verbindOpnieuwRef = useRef(() => {})
  // Zet de socket over op een ververst token (#1667); het grote effect hieronder vult hem, het effect bij
  // onTokenRefreshed roept hem aan zodra de chat stil is.
  const wisselTokenRef = useRef(() => {})
  // Telt elke geslaagde verversing: een nieuwe waarde laat dat effect opnieuw kijken.
  const [tokenVerversingen, setTokenVerversingen] = useState(0)
  const [reportBusy, setReportBusy] = useState(false)
  const [reportSpec, setReportSpec] = useState(null)
  // Steps of the report run, shown while the report is being made (#339).
  const [reportProgress, setReportProgress] = useState(NO_REPORT_PROGRESS)
  // The report is past REPORT_SLOW_MS without an end event (#1050).
  const [reportSlow, setReportSlow] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [rejectedDraft, setRejectedDraft] = useState(null)
  // How many data keys the server restored for a reopened conversation (#472): its report can be made then.
  const [historyDataKeys, setHistoryDataKeys] = useState(0)
  // Onder welke antwoorden "Wijkt af van je eigen cijfer?" werkt (#1276): de hoofdgetallen die de server nu kent, en of
  // hij dat na de laatste (her)verbinding al zei (frame `hoofdgetallen`). Zie eigenGetalStatus in eigenGetal.js.
  const [hoofdgetalIds, setHoofdgetalIds] = useState(() => new Set())
  const [hoofdgetallenBekend, setHoofdgetallenBekend] = useState(false)
  const [reportChecklist, setReportChecklist] = useState(GEEN_CHECKLIST)
  const checklistTimeoutRef = useRef(null)
  const wsRef = useRef(null)
  const currentMsgRef = useRef(null)
  const reportingRef = useRef(false)
  // Asked for, but no report_generating yet: a busy or error in that window is the server refusing the report (#648).
  const reportRequestedRef = useRef(false)
  // De laatste instellingen: elke verbinding is een nieuwe serversessie en krijgt ze bij het openen (#756).
  const settingsRef = useRef(null)
  // Via a ref, so sendHistory stays the same function: a new one would send the open conversation again.
  const maxHistoryRef = useRef(maxHistory)
  useEffect(() => { maxHistoryRef.current = maxHistory })
  // Each question records the model it went out with, so a reopened conversation can resume it (#242).
  const modelRef = useRef(null)
  const idRef = useRef(0)
  const manualCloseRef = useRef(false)
  const busyRef = useRef(false)
  const lastSentRef = useRef(null)
  const currentHasTextRef = useRef(false)
  const resettingRef = useRef(false)
  const reportTimeoutRef = useRef(null)
  const reportSlowRef = useRef(null)
  // Unmounted while a report runs: neither report timer may fire into a hook that is gone (#1050).
  useEffect(() => () => {
    clearTimeout(reportTimeoutRef.current)
    clearTimeout(reportSlowRef.current)
  }, [])
  // text_delta's per animation frame bundelen (#510): 100+ fragmenten per seconde werden
  // 100+ renders, en react-markdown parset dan elke keer het hele groeiende antwoord.
  const deltaBufferRef = useRef('')
  const deltaFrameRef = useRef(null)
  // Een geplande flush annuleren én de ref leegmaken: `??=` plant anders nooit meer een frame
  // (na een StrictMode/HMR-remount of een clear() zou de tekst dan niet meer binnenkomen).
  const cancelDeltaFrame = useCallback(() => {
    if (deltaFrameRef.current === null) return
    cancelAnimationFrame(deltaFrameRef.current)
    deltaFrameRef.current = null
  }, [])
  // Het lopende antwoord mét de tekst die nog in de deltabuffer zit (#520): een verborgen tab
  // pauzeert requestAnimationFrame, dus `messages` loopt dan achter op wat al binnen is. Puur:
  // wie bewaart, leest de buffer mee zonder state-update af te wachten. Het lopende antwoord is
  // altijd het laatste bericht.
  const withBufferedText = useCallback((all) => {
    const tekst = deltaBufferRef.current
    const id = currentMsgRef.current
    if (!tekst || id === null) return all
    const i = all.findLastIndex(m => m.id === id)
    return i < 0 ? all : all.with(i, { ...all[i], content: all[i].content + tekst })
  }, [])
  // A report run that was stopped but not yet ended by the server: what it still sends is dropped.
  const reportAbandonedRef = useRef(false)
  // The same for a chat run the user left (#772), until it ends: its last events belong to the conversation left behind.
  const runVerlatenRef = useRef(false)
  // Per reason, until when its toast shows: quick taps during an outage stacked identical toasts (#648).
  const reasonToastUntilRef = useRef({})
  // De lopende sluittimers van toasts (#1052): bij unmount opgeruimd, anders doet er een nog setToasts.
  const toastTimersRef = useRef(new Set())
  const nextId = () => ++idRef.current

  // The report is over, with or without a result: no more waiting, button free again.
  const endReport = useCallback(() => {
    clearTimeout(reportTimeoutRef.current)
    reportTimeoutRef.current = null
    clearTimeout(reportSlowRef.current)
    reportSlowRef.current = null
    setReportSlow(false)
    reportingRef.current = false
    reportRequestedRef.current = false
    setReportBusy(false)
  }, [])

  // A failed report stays visible as a chat message; the button is the retry (#219).
  // Stop the report run: nothing it still sends may reach the user, until the server ends it.
  const abandonReport = useCallback(() => {
    wsRef.current?.send(JSON.stringify({ action: 'stop' }))
    reportAbandonedRef.current = true
    endReport()
    setReportSpec(null)
  }, [endReport])

  // `herstel` names the way back the server offers (#515): 'rapport' means the report can be made again.
  const failReport = useCallback((message, herstel) => {
    endReport()
    setReportSpec(null)
    setMessages(prev => [...prev, {
      id: ++idRef.current, role: 'assistant', content: message, done: true, isError: true, ...(herstel && { herstel }),
    }])
  }, [endReport])

  // `opties.actie` ({ label, onClick }) zet een knop in de toast, `opties.duur` de tijd in ms (#493).
  // `duur: null` sluit hem niet vanzelf: dat doet de aanroeper, zoals de melding van een verwijdering
  // als de bedenktijd om is (die kan stilstaan, #776). `focus`, `pauzeer`, `hervat` en `verlaat` zijn
  // voor de ToastStack. Geeft een functie terug die de toast eerder weghaalt.
  const addToast = useCallback((message, level = 'info', opties = {}) => {
    const id = nextId()
    let timer = null
    const weg = () => {
      clearTimeout(timer)
      toastTimersRef.current.delete(timer)
      setToasts(t => t.filter(x => x.id !== id))
    }
    const { focus = false, pauzeer = null, hervat = null, verlaat = null } = opties
    setToasts(t => [...t, { id, message, level, actie: opties.actie || null, focus, pauzeer, hervat, verlaat }])
    if (opties.duur !== null) {
      timer = setTimeout(weg, opties.duur || 4000)
      toastTimersRef.current.add(timer)
    }
    return weg
  }, [])

  // Een eigen effect zonder deps: het grote effect hieronder draait opnieuw bij nieuwe deps en
  // zou open toasts dan hun timer afnemen.
  useEffect(() => {
    const timers = toastTimersRef.current
    return () => {
      for (const t of timers) clearTimeout(t)
      timers.clear()
    }
  }, [])

  // The open card ends without an answer: its steps stay as the turn's trace (#398).
  const closeCurrentMsg = useCallback(() => {
    if (!currentMsgRef.current) return
    const id = currentMsgRef.current
    setMessages(prev => prev.flatMap(m => m.id !== id ? [m] : (closeWithoutText(m) ?? [])))
    currentMsgRef.current = null
  }, [])

  useEffect(() => {
    manualCloseRef.current = false

    // Resolve the target id now: React runs the state updater later, by which
    // time message_end may already have cleared currentMsgRef.
    function updateCurrentMsg(updater) {
      const id = currentMsgRef.current
      if (id === null) return
      setMessages(prev => prev.map(m => m.id === id ? updater(m) : m))
    }

    function finishStream() {
      currentMsgRef.current = null
      busyRef.current = false
      setBusy(false)
    }

    // Gebufferde deltas als één state-update toepassen. Loopt vóór elk ander event leeg,
    // zodat message_end, message_cancel en de toolstappen hun vaste volgorde houden (#510).
    function flushDeltas() {
      cancelDeltaFrame()
      const tekst = deltaBufferRef.current
      deltaBufferRef.current = ''
      if (tekst) updateCurrentMsg(m => ({ ...m, content: m.content + tekst }))
    }

    // The server refused the report it was just asked for (#648): `busy` (its previous task still ran) or `error`
    // (the request limit). Both used to leave the button on "wordt gegenereerd" until the timeout (`error` was even
    // dropped as a stream event); now the wait ends at once and the user reads why.
    function refuseReport(ev) {
      endReport()
      const tekst = ev.message || 'Het rapport kon nu niet starten. Probeer het zo opnieuw.'
      addToast(tekst, ev.type === 'error' ? 'error' : 'warning', { duur: 8000 })
    }

    // The server session is gone with its socket, and so is the answer it was writing.
    function endInterruptedTurn() {
      if (!busyRef.current) return
      if (currentMsgRef.current) {
        updateCurrentMsg(m => metDeeltekst({ ...m, done: true, interrupted: true }))
      } else {
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant', done: true, isError: true,
          content: 'De verbinding viel weg voordat er een antwoord kwam. Stel je vraag opnieuw.',
        }])
      }
      setThinking(false)
      finishStream()
    }

    const messageHandlers = {
      system_message(ev) {
        addToast(ev.message, 'warning')
      },
      toast(ev) {
        addToast(ev.message, ev.level || 'info')
      },
      run_slow() {
        if (busyRef.current) setSlow(true)
      },
      // De stand van het tokenbudget (#1462), bij het openen en na elke run.
      usage(ev) {
        verbruikUitEvent(ev)
      },
      // De hoofdgetallen die de server na een geopend gesprek terugzette uit zijn eigen bewijs (#1276).
      hoofdgetallen(ev) {
        const ids = Array.isArray(ev.ids) ? ev.ids.filter(id => typeof id === 'string' && id) : []
        setHoofdgetalIds(new Set(ids))
        setHoofdgetallenBekend(true)
      },
      history_data(ev) {
        setHistoryDataKeys(ev.data_keys || 0)
        // The server stopped the old run before it read the history frame: what comes now is this conversation's (#761).
        resettingRef.current = false
        runVerlatenRef.current = false
        setResetting(false)
      },
      // The server refused a question because a run is still going (#145): say so,
      // take the question back out of the transcript and give it back to the input.
      busy(ev) {
        addToast(ev.message, 'warning')
        const sent = lastSentRef.current
        lastSentRef.current = null
        setThinking(false)
        if (!sent) return
        // The refused question never became a run: nothing will end it, so the chat is free (#417).
        finishStream()
        setMessages(prev => prev.filter(m => m.id !== sent.id))
        if (sent.draft) setRejectedDraft(sent.content)
      },
      message_start(ev) {
        lastSentRef.current = null
        setThinking(false)
        // Every model round announces itself. A round before the last one called tools: its
        // steps belong in the same reasoning card as the next round's (#76), and what it
        // wrote on the way ('We need to capture the result…') is no answer (#393).
        if (currentMsgRef.current !== null) {
          if (currentHasTextRef.current) {
            updateCurrentMsg(m => ({ ...m, content: '', tussentekst: [...(m.tussentekst || []), m.content] }))
            currentHasTextRef.current = false
          }
          return
        }
        currentHasTextRef.current = false
        const msgId = nextId()
        currentMsgRef.current = msgId
        // Welke getallen de controle van de server toetst (#1254): die wachten tot message_end.
        const getalregel = regelUit(ev)
        setMessages(prev => [...prev, { id: msgId, role: 'assistant', content: '', tools: [], done: false, ...(getalregel && { getalregel }) }])
      },
      // The answer was withdrawn (correction or clarification): the next round writes on in
      // the same card, so the steps before and after the correction stay together (#398).
      message_cancel(ev) {
        currentHasTextRef.current = false
        updateCurrentMsg(m => withdrawText(m, ev.reden))
      },
      text_delta(ev) {
        currentHasTextRef.current = true
        setThinking(false)
        deltaBufferRef.current += ev.content
        deltaFrameRef.current ??= requestAnimationFrame(flushDeltas)
      },
      tool_start(ev) {
        setThinking(false)
        // Het model gaat een grafiek maken: Plotly laadt nu al, terwijl de server de figuur bouwt, en niet pas als
        // die binnen is. Een gesprek zonder grafiek haalt de chunk nooit op. Een mislukte voorlading is stil: de grafiek
        // probeert het zelf opnieuw en meldt dan een fout.
        if (ev.name === 'create_plot') preloadPlot().catch(() => {})
        // The arguments as sent go with the step and the stored conversation: the evidence file of the answer names
        // them (#1244), also after reopening. Only a plain object; the tool's output never goes in.
        const args = ev.input && typeof ev.input === 'object' && !Array.isArray(ev.input) ? { arguments: ev.input } : {}
        // The id of the call (#1489): its tool_end finds this step by it, also when calls of one tool end out of order.
        const id = typeof ev.id === 'string' && ev.id ? { id: ev.id } : {}
        updateCurrentMsg(m => ({
          ...m, tools: [...m.tools, { name: ev.name, label: ev.label, done: false, ...id, ...args }],
        }))
      },
      tool_end(ev) {
        // The same tool can run twice in one card: the step with this call's id, else the first open one of this name.
        updateCurrentMsg(m => ({ ...m, tools: endStep(m.tools, ev) }))
      },
      figure(ev) {
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant',
          content: '', figures: [{ label: ev.label, json: ev.figure_json }], done: true,
        }])
      },
      message_end(ev) {
        // The follow-up questions the server picked from the catalogue (#364).
        const vragen = vervolgvragenTekst(ev.vervolgvragen)
        // Dit hoofdgetal kent de server nu, in deze sessie (#1276).
        const hoofdgetal = hoofdgetalUit(ev)
        if (hoofdgetal) setHoofdgetalIds(ids => metHoofdgetal(ids, hoofdgetal.id))
        // The server sends the full text; it wins over the accumulated deltas.
        // De regel is na de controle niet meer nodig (#1254). Een gestopt antwoord (stopknop of tijdsgrens) kreeg geen
        // controle: zijn getallen blijven "…", en de regel blijft erbij voor welke dat zijn (#1618).
        updateCurrentMsg(({ getalregel, ...m }) => {
          const content = typeof ev.content === 'string' ? ev.content : m.content
          return {
            ...m,
            content,
            done: true,
            ...(ev.aborted && { stopped: true, tools: stopOpenSteps(m.tools), ...(getalregel && { getalregel }) }),
            // Stopped by the time limit, not by the stop button (#775): the reason stays with the message, with retry.
            ...(ev.timeout && { timeout: true, ...(typeof ev.stopreden === 'string' && { stopreden: ev.stopreden }) }),
            ...(ev.truncated && { truncated: true }),
            // Step budget spent: a partial answer, which another model often completes (#405).
            ...(ev.partial && { partial: true }),
            // A fixed answer from code, written by no model: no "Antwoord van <model>" under it (#565).
            ...(ev.vast === true && { vast: true }),
            // What the server's check on this answer still found wrong (#185, #187).
            ...(ev.controle?.length && { controle: ev.controle }),
            // What the check did, for the line "Wat is gecontroleerd" (#1260): counts from code, never from the model.
            ...(ev.controles && typeof ev.controles === 'object' && !Array.isArray(ev.controles) && { controles: ev.controles }),
            // "Let op: voorlopig cijfer" and an expected edition the source names itself (#1266), from code.
            ...(actualiteitRegels(ev).length && { actualiteit: actualiteitRegels(ev) }),
            // Sentences in which the model revised itself go to the reasoning card, not the answer (#412).
            ...(ev.tussentekst?.length && { tussentekst: [...(m.tussentekst || []), ...ev.tussentekst] }),
            // The numbers that passed the check, each with the step it came from (#365).
            ...(ev.citaties?.length && { citaties: ev.citaties }),
            // The sources the server derived from the steps, also when empty: they mark a data answer (#416).
            ...(Array.isArray(ev.bronnen) && { bronnen: ev.bronnen }),
            // Source line → link to its source page, from the catalogue (#621); a line without one stays text.
            ...(zijnBronlinks(ev.bronlinks) && { bronlinks: ev.bronlinks }),
            // Where the answer came from: model, versions, data version (#345). The export of the conversation shows it (#713).
            ...(ev.manifest?.model && { manifest: ev.manifest }),
            // Only get_maat behind the answer: the label "Vaste maat", set by the server from the steps (#1242).
            ...(vasteMaat(ev.vaste_maat) && { vaste_maat: vasteMaat(ev.vaste_maat) }),
            // Questions to ask next; a click puts one in the input box (#364).
            ...(vragen.length && { vervolgvragen: vragen }),
            // Precisely one main number: the answer offers "Wijkt af van je eigen cijfer?" (#1258).
            ...(hoofdgetal && { hoofdgetal }),
            // A finished turn without text would otherwise render nothing at all.
            ...(!content.trim() && !ev.aborted && { empty: true }),
          }
        })
        finishStream()
      },
      clarification(ev) {
        setThinking(false)
        closeCurrentMsg()
        // Het formulier (#1306): alle vragen in één blok, met een id waarop de server wacht. Als tekst gaat het mee in
        // de geschiedenis, zoals de server het opslaat; op het scherm staat alleen het formulier. Het oude formaat
        // (`vraag` + `opties`) blijft een losse kaart.
        const formulier = formulierUit(ev)
        if (formulier) setOpenFormulierId(formulier.id)
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant', done: true,
          ...(formulier ? { content: formulierTekst(formulier), formulier } : { content: ev.vraag, clarification: ev.opties }),
          // A card made by code, not by the model (formulier_voorleggen): no "Antwoord van <model>" under it (#1111).
          ...(ev.vast === true && { vast: true }),
        }])
        finishStream()
      },
      // De plankaart (#1268): de beurt stopt vóór het laden; de kaart komt uit code, dus zonder modellabel.
      plan(ev) {
        setThinking(false)
        closeCurrentMsg()
        const plan = planUit(ev)
        if (plan) {
          setOpenPlanId(plan.id)
          setMessages(prev => [...prev, {
            id: nextId(), role: 'assistant', content: typeof ev.tekst === 'string' ? ev.tekst : '', plan, done: true, vast: true,
          }])
        }
        finishStream()
      },
      // The explanation of a user's own number (#1258): a message from code, with its step for the export.
      verschilverklaring(ev) {
        if (typeof ev.content !== 'string' || !ev.content) return
        const stap = ev.stap && typeof ev.stap.name === 'string'
          ? [{ name: ev.stap.name, label: ev.stap.label || ev.stap.name, done: true }]
          : []
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant', content: ev.content, done: true, vast: true, verschilverklaring: true, tools: stap,
        }])
      },
      eigen_getal_fout(ev) {
        if (typeof ev.melding === 'string' && ev.melding) addToast(ev.melding, 'warning')
      },
      starter_questions(ev) {
        setThinking(false)
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant',
          content: `Hier zijn voorbeeldvragen over **${ev.label}**:`,
          starterQuestions: ev.questions, done: true,
        }])
        finishStream()
      },
      reset_done() {
        resettingRef.current = false
        runVerlatenRef.current = false
        setResetting(false)
      },
      report_generating() {
        reportingRef.current = true
        reportRequestedRef.current = false
        setReportBusy(true)
        setReportSpec(null)
      },
      report_cancelled() {
        if (reportingRef.current) endReport()
      },
      // The turns with data the report can rest on (#908). Only an answer to a request still waiting counts.
      report_checklist(ev) {
        const items = itemsUit(ev)
        clearTimeout(checklistTimeoutRef.current)
        setReportChecklist(c => (c?.status !== 'laden' ? c : items ? { status: 'klaar', items } : { status: 'fout', items: [] }))
      },
      // Not waiting any more (timed out, see generateReport): the user has been told already.
      report_ready(ev) {
        if (!reportingRef.current) return
        endReport()
        setReportSpec(ev.spec)
      },
      report_error(ev) {
        if (!reportingRef.current) return
        failReport(ev.message, ev.herstel)
      },
      error(ev) {
        setThinking(false)
        closeCurrentMsg()
        // De server kent het formulier niet meer (#1306): geen "Wijzig" meer tot een nieuw formulier.
        if (ev.formulier_verlopen === true) setOpenFormulierId(null)
        setMessages(prev => [...prev, {
          id: nextId(), role: 'assistant', content: ev.message, done: true, isError: true,
          modelafhankelijk: ev.modelafhankelijk !== false,
          // De berichtlimiet (#1670): "Opnieuw" pas als de wachttijd voorbij is.
          ...(Number.isInteger(ev.retry_after) && ev.retry_after > 0 ? { wachtTot: Date.now() + ev.retry_after * 1000 } : {}),
        }])
        busyRef.current = false
        setBusy(false)
      },
    }

    const chatStreamEvents = new Set([
      'message_start', 'message_cancel', 'text_delta', 'tool_start',
      'tool_end', 'figure', 'message_end', 'clarification', 'plan', 'starter_questions', 'error', 'run_slow',
    ])
    const reportEndEvents = new Set(['report_ready', 'report_error', 'report_cancelled'])
    const runEndEvents = new Set(['message_end', 'clarification', 'plan', 'starter_questions', 'error'])
    const reportRefusals = new Set(['busy', 'error'])

    // A silently dead connection (wifi drop) fires onclose only after the TCP timeout;
    // until then the user saw a counting pill and no melding (#489).
    const heartbeat = createHeartbeat(() => wsRef.current, connectionLost)
    const retry = createRetry(connect, {
      opgegeven: () => {
        setBijwerken(false)
        setOpgegeven('weg')
      },
    })

    // One live socket at a time (#522). A real close() is asynchronous, so the onclose of a
    // socket that was already replaced can come after its successor opened. Only the socket
    // in wsRef counts, and only until its loss has been handled.
    let opened = false
    let ended = false
    // Het token waarmee de huidige socket opende: de server toetst het vóór elke vraag opnieuw (#786).
    let socketToken = null
    const isCurrent = (ws) => wsRef.current === ws && !ended

    // Offline, heartbeat death or onclose, whichever comes first: the server session is gone
    // with its socket, and so is the answer it was writing.
    function connectionLost(ws, code) {
      if (!isCurrent(ws)) return
      ended = true
      heartbeat.stop()
      flushDeltas()
      setConnected(false)
      // De serversessie is weg, en daarmee het formulier waarop ze wachtte (#1306): geen "Wijzig" tot een nieuw formulier.
      setOpenFormulierId(null)
      endInterruptedTurn()
      if (reportingRef.current) {
        failReport('De verbinding viel weg tijdens het maken van het rapport. Probeer het opnieuw.')
      }

      if (code === 4001) {
        // Het token van deze socket geldt niet meer (#786). Is het intussen ververst (OIDC), dan geldt het nieuwe
        // misschien wel: opnieuw verbinden met dat token. Weigert de server ook dat, dan eindigt de sessie bij die socket.
        const huidig = getToken()
        if (huidig && huidig !== socketToken) {
          connect()
          return
        }
        endSession()
        return
      }

      if (manualCloseRef.current) return
      // De server wil deze verbinding niet (#783): opnieuw proberen geeft alleen een nieuwe foutmelding.
      const reden = opgevenBij(code)
      if (reden) {
        retry.reset()
        setOpgegeven(reden)
        return
      }
      // Een uitrol (#677): de app is weg tot de nieuwe pod klaar is; langer proberen, en zeggen waarom.
      if (code === HERSTART) {
        retry.herstart()
        setBijwerken(true)
      }
      // A refused handshake (expired token) closes as a bare 1006 before opening (#480).
      if (!opened) checkSession()
      retry.schedule()
    }

    function connect() {
      socketToken = getToken()
      const ws = chatSocket()
      wsRef.current = ws
      opened = false
      ended = false
      setOpgegeven(null)

      ws.onopen = () => {
        if (!isCurrent(ws)) return
        opened = true
        setConnected(true)
        setBijwerken(false)
        heartbeat.start()
        // A new connection is a new server session, so a pending reset is moot, and so is an open plan (#1268) or
        // form (#1306).
        setOpenPlanId(null)
        setOpenFormulierId(null)
        resettingRef.current = false
        runVerlatenRef.current = false
        setResetting(false)
        // Not a reset: a socket the server closes right away (1013) must not start the count over (#783).
        retry.opened()
        endReport()
        reportAbandonedRef.current = false
        setReportSpec(null)
        // A new server session knows no data keys until ChatPage sends the open conversation again (#756), and no main
        // numbers either (#1276): those come back with its answer to that frame.
        setHistoryDataKeys(0)
        setHoofdgetalIds(new Set())
        setHoofdgetallenBekend(false)
        if (settingsRef.current) ws.send(JSON.stringify({ action: 'settings', settings: settingsRef.current }))
      }

      ws.onclose = (e) => connectionLost(ws, e.code)

      ws.onmessage = (e) => {
        if (!isCurrent(ws)) return
        heartbeat.alive()
        const event = JSON.parse(e.data)
        // Alles wat geen delta is, ziet eerst de tekst die al binnen was (#510).
        if (event.type !== 'text_delta') flushDeltas()
        if (reportAbandonedRef.current) {
          if (reportEndEvents.has(event.type)) reportAbandonedRef.current = false
          if (reportEndEvents.has(event.type) || chatStreamEvents.has(event.type)) return
        }
        if (runVerlatenRef.current && chatStreamEvents.has(event.type)) {
          if (runEndEvents.has(event.type)) runVerlatenRef.current = false
          return
        }
        if (reportRequestedRef.current && reportRefusals.has(event.type)) {
          refuseReport(event)
          return
        }
        if (reportingRef.current && chatStreamEvents.has(event.type)) {
          if (event.type === 'tool_start') {
            setReportProgress(p => ({ steps: p.steps + 1, label: event.label || null }))
          }
          return
        }
        // Until reset_done, stream events belong to the run of the conversation that was just left (#337).
        if (resettingRef.current && chatStreamEvents.has(event.type)) return
        const handler = messageHandlers[event.type]
        if (handler) handler(event)
      }
    }

    // Na een geslaagde verversing (#1667) draagt de socket nog het oude token, en dat weigert de server 5 minuten later
    // vóór de volgende vraag (4001): die vraag ging dan verloren. Daarom stil overzetten op het nieuwe token, maar
    // alleen op een open socket zonder run, rapport of reset; anders kijkt het effect hieronder opnieuw als die klaar is.
    // Eerst de nieuwe socket in wsRef, dan de oude dicht: haar late onclose telt zo niet meer (#522).
    wisselTokenRef.current = () => {
      const ws = wsRef.current
      const huidig = getToken()
      if (!huidig || huidig === socketToken || !isCurrent(ws) || ws.readyState !== WebSocket.OPEN) return
      if (busyRef.current || reportingRef.current || reportRequestedRef.current || resettingRef.current) return
      heartbeat.stop()
      // Even niet verbonden: bij het openen van de nieuwe socket stuurt ChatPage het open gesprek opnieuw (#756).
      setConnected(false)
      connect()
      ws.close()
    }

    connect()

    // Offline: the melding may not wait for a socket error (#489).
    const detachNetwork = watchNetwork({ getWs: () => wsRef.current, lost: connectionLost, retry, connect })

    // "Opnieuw verbinden" (#783): de teller begint opnieuw, net als bij online. Een socket die al open is of opent, blijft.
    verbindOpnieuwRef.current = () => {
      const state = wsRef.current?.readyState
      if (state === WebSocket.OPEN || state === WebSocket.CONNECTING) return
      retry.reset()
      connect()
    }

    return () => {
      manualCloseRef.current = true
      wisselTokenRef.current = () => {}
      detachNetwork()
      heartbeat.stop()
      retry.reset()
      cancelDeltaFrame()
      wsRef.current?.close()
    }
  }, [addToast, cancelDeltaFrame, closeCurrentMsg, endReport, failReport, verbruikUitEvent])

  useEffect(() => onTokenRefreshed(() => setTokenVerversingen(n => n + 1)), [])

  // Na een verversing, en daarna bij elke stap terug naar een stille chat, kijkt wisselToken of de socket nog het oude
  // token draagt (#1667). Niet zolang er een run, rapport of reset loopt, en niet zolang de gebruiker iets ziet dat bij
  // deze serversessie hoort: een plan of formulier waarop de server wacht, een rapport of de checklist die nog laadt.
  // Een nieuwe verbinding maakt die leeg; ze wachten dus tot ze dicht zijn.
  const checklistLaadt = reportChecklist?.status === 'laden'
  useEffect(() => {
    if (!tokenVerversingen || !connected) return
    if (busy || reportBusy || resetting || reportSpec || openPlanId || openFormulierId || checklistLaadt) return
    wisselTokenRef.current()
  }, [tokenVerversingen, connected, busy, reportBusy, resetting, reportSpec, openPlanId, openFormulierId, checklistLaadt])

  // A question can go out: connected, no run, no reset and no report going (#417).
  const canSend = useCallback(() =>
    wsRef.current?.readyState === WebSocket.OPEN && !busyRef.current && !resettingRef.current && !reportingRef.current,
  [])

  // Returns whether the question went out, so the caller only clears what was typed when it did.
  const send = useCallback((content) => {
    if (!canSend()) return false
    busyRef.current = true
    setBusy(true)
    setSlow(false)
    setThinking(true)
    const id = nextId()
    lastSentRef.current = { id, content, draft: true }
    // Een nieuwe vraag: de server laat een open plan (#1268) en een open formulier (#1306) vallen.
    setOpenPlanId(null)
    setOpenFormulierId(null)
    setMessages(prev => [...prev, { id, role: 'user', content, done: true, model: modelRef.current }])
    wsRef.current.send(JSON.stringify({ action: 'message', content, ...(geavanceerdRef.current && { geavanceerd: true }) }))
    return true
  }, [canSend])

  // Zegt net als send() of de keuze wegging, zodat de kaart pas dan dichtgaat (#774).
  const sendClarification = useCallback((choice) => {
    if (!canSend()) return false
    busyRef.current = true
    setBusy(true)
    setSlow(false)
    const id = nextId()
    lastSentRef.current = { id, content: choice, draft: false }
    setMessages(prev => [...prev, { id, role: 'user', content: choice, done: true, model: modelRef.current }])
    setOpenPlanId(null)
    setOpenFormulierId(null)
    wsRef.current.send(JSON.stringify({ action: 'clarification_choice', choice, ...(geavanceerdRef.current && { geavanceerd: true }) }))
    return true
  }, [canSend])

  // "Antwoorden bevestigen" op het formulier `kaartId` (#1306): één verzoek voor het hele formulier. Het antwoord staat
  // als gebruikersbeurt in het gesprek, met de tekst die de server opslaat ("Kop: waarde" per regel). Na "Wijzig" gaat
  // hetzelfde id opnieuw weg: de server vervangt dan het vorige antwoord en knipt het gesprek erna af, en de frontend
  // doet hetzelfde. Het formulier blijft open (openFormulierId) tot een nieuwe vraag. Zegt net als send() of het wegging.
  const sendFormulier = useCallback((kaartId, formulier, antwoorden) => {
    if (!formulier?.id || formulier.id !== openFormulierId || !canSend()) return false
    busyRef.current = true
    setBusy(true)
    setSlow(false)
    setThinking(true)
    const id = nextId()
    const content = antwoordTekst(formulier, antwoorden)
    lastSentRef.current = { id, content, draft: false }
    setOpenPlanId(null)
    setMessages(prev => {
      const i = prev.findIndex(m => m.id === kaartId)
      return [
        ...(i < 0 ? prev : prev.slice(0, i + 1)),
        { id, role: 'user', content, done: true, model: modelRef.current, formulierAntwoord: antwoorden, formulierId: formulier.id },
      ]
    })
    wsRef.current.send(JSON.stringify({
      action: 'clarification_form', id: formulier.id, antwoorden, ...(geavanceerdRef.current && { geavanceerd: true }),
    }))
    return true
  }, [canSend, openFormulierId])

  // "Klopt, ga door" op de plankaart `kaartId` (#1268): de beurt gaat verder met precies dit plan. De keuze staat als
  // vraag in het gesprek, zodat een heropend gesprek haar toont; zegt net als send() of ze wegging.
  const sendPlanBevestiging = useCallback((kaartId, plan) => {
    if (!plan?.id || plan.id !== openPlanId || !canSend()) return false
    busyRef.current = true
    setBusy(true)
    setSlow(false)
    setThinking(true)
    const id = nextId()
    const content = 'Klopt, ga door'
    lastSentRef.current = { id, content, draft: false }
    setOpenPlanId(null)
    setMessages(prev => [
      ...prev.map(m => (m.id === kaartId ? { ...m, planKeuze: 'bevestigd' } : m)),
      { id, role: 'user', content, done: true, model: modelRef.current, planBevestiging: true },
    ])
    wsRef.current.send(JSON.stringify({ action: 'plan_bevestigen', id: plan.id, ...(geavanceerdRef.current && { geavanceerd: true }) }))
    return true
  }, [canSend, openPlanId])

  // "Pas aan" (#1268): het plan vervalt zonder run, en de vraag met de plankeuzes gaat terug naar het invoerveld. Ook na
  // herladen, als de server het plan niet meer kent. Geeft de tekst voor het invoerveld terug.
  const planAanpassen = useCallback((kaartId, plan) => {
    if (plan?.id && plan.id === openPlanId && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: 'plan_aanpassen', id: plan.id }))
    }
    if (plan?.id === openPlanId) setOpenPlanId(null)
    setMessages(prev => prev.map(m => (m.id === kaartId ? { ...m, planKeuze: 'aangepast' } : m)))
    return aanpasTekst(plan)
  }, [openPlanId])

  // Een eigen getal naast het hoofdgetal van een antwoord (#1258): geen run en geen model, dus ook niet bezig.
  // Zegt of het wegging; de server antwoordt met verschilverklaring of eigen_getal_fout.
  const sendEigenGetal = useCallback((id, getal) => {
    if (wsRef.current?.readyState !== WebSocket.OPEN || busyRef.current) return false
    wsRef.current.send(JSON.stringify({ action: 'eigen_getal', id, getal }))
    return true
  }, [])

  const sendSettings = useCallback((settings) => {
    if (settings.model) modelRef.current = settings.model
    settingsRef.current = settings
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: 'settings', settings }))
    }
  }, [])

  // The conversation id lets the server find the data keys this conversation saved (#472). Only on an open
  // connection: ChatPage sends the open conversation on every (re)connect itself (#756).
  // Returns whether the frame went out.
  const sendHistory = useCallback((msgs, convId = null) => {
    const history = buildHistory(msgs, maxHistoryRef.current)
    if (!history.length || wsRef.current?.readyState !== WebSocket.OPEN) return false
    wsRef.current.send(JSON.stringify({ action: 'history', messages: history, ...(convId ? { conv_id: String(convId) } : {}) }))
    // Wat de server van dit gesprek terugzet, meldt hij met `hoofdgetallen` (#1276); tot dan is het onbekend.
    setHoofdgetalIds(new Set())
    setHoofdgetallenBekend(false)
    return true
  }, [])

  const stop = useCallback(() => {
    wsRef.current?.send(JSON.stringify({ action: 'stop' }))
    setStopping(true)
  }, [])
  // Whatever ended the run (the answer, an error, a reset), the next one starts without "Stoppen…".
  useEffect(() => {
    if (!busy) setStopping(false)
  }, [busy])

  // The user leaves while an answer or a report runs (#772): it stops cleanly, as with the stop button, and is marked as
  // stopped because they left, not as a broken connection. At once, without waiting for the server: the page or the
  // conversation is about to go.
  const verlaat = useCallback(() => {
    const rapport = reportingRef.current
    if (!rapport && !busyRef.current) return
    const deeltekst = deltaBufferRef.current
    deltaBufferRef.current = ''
    cancelDeltaFrame()
    if (rapport) {
      abandonReport()
    } else {
      if (wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(JSON.stringify({ action: 'stop' }))
      runVerlatenRef.current = true
    }
    const id = nextId()
    setMessages(prev => markeerWeggegaan(prev, { rapport, id, deeltekst }))
    currentMsgRef.current = null
    lastSentRef.current = null
    busyRef.current = false
    setBusy(false)
    setThinking(false)
  }, [abandonReport, cancelDeltaFrame])

  // Every tap gives a result (#648): whether a report can start now; when it cannot, a toast says why.
  const checkReportStart = useCallback(() => {
    const reden = reportBlockReason({
      connected: wsRef.current?.readyState === WebSocket.OPEN,
      open: currentMsgRef.current !== null || busyRef.current,
      reporting: reportingRef.current,
      resetting: resettingRef.current,
    })
    if (!reden) return true
    const nu = Date.now()
    if ((reasonToastUntilRef.current[reden.key] ?? 0) <= nu) {
      reasonToastUntilRef.current[reden.key] = nu + REASON_TOAST_MS
      addToast(reden.text, 'warning', { duur: REASON_TOAST_MS })
    }
    return false
  }, [addToast])

  // Asks the server which turns with data the report can rest on, for the checklist in the dialog (#908). The answer
  // arrives as report_checklist; without one in time, or without a connection, the dialog goes on with the field alone.
  const requestReportChecklist = useCallback(() => {
    clearTimeout(checklistTimeoutRef.current)
    if (wsRef.current?.readyState !== WebSocket.OPEN) {
      setReportChecklist({ status: 'fout', items: [] })
      return
    }
    setReportChecklist({ status: 'laden', items: [] })
    wsRef.current.send(JSON.stringify({ action: 'report_checklist' }))
    checklistTimeoutRef.current = setTimeout(() => {
      setReportChecklist(c => (c?.status === 'laden' ? { status: 'fout', items: [] } : c))
    }, CHECKLIST_TIMEOUT_MS)
  }, [])

  // The report starts, or a toast says why it cannot start now. Returns whether the request went out.
  // onderzoeksvraag: the research question the user confirmed (#751); without it the server takes the first question.
  // beurten: the numbers of the turns with data the user kept (#908); without them the report rests on the whole conversation.
  // figuren: the ids of the figures from the conversation the user kept (#993); the report shows exactly those.
  // soorten: per figure id another chart type than the chat's (#996); sent only when there is one.
  // vorm: the form the user chose, kort or uitgebreid (#997); without it the server makes Uitgebreid.
  // tabellen: the ids of the tables from the conversation the user kept (#1535); sent only when there is one.
  const generateReport = useCallback((author, onderzoeksvraag, beurten, figuren, soorten, { vorm, tabellen } = {}) => {
    if (!checkReportStart()) return false
    reportingRef.current = true
    reportRequestedRef.current = true
    setReportBusy(true)
    setReportSpec(null)
    setReportProgress(NO_REPORT_PROGRESS)
    const vraag = onderzoeksvraag?.trim()
    wsRef.current.send(JSON.stringify({
      action: 'generate_report',
      author,
      ...(vraag && { onderzoeksvraag: vraag }),
      ...(Array.isArray(beurten) && { beurten }),
      ...(Array.isArray(figuren) && { figuren }),
      ...(soorten && typeof soorten === 'object' && Object.keys(soorten).length > 0 && { soorten }),
      ...(typeof vorm === 'string' && { vorm }),
      ...(Array.isArray(tabellen) && tabellen.length > 0 && { tabellen }),
    }))
    clearTimeout(reportTimeoutRef.current)
    reportTimeoutRef.current = setTimeout(() => {
      // Stop the server too: a report arriving after this message would contradict it.
      abandonReport()
      failReport(`Het rapport is na ${REPORT_TIMEOUT_MS / 60000} minuten nog niet klaar en is afgebroken. Probeer het opnieuw.`)
    }, REPORT_TIMEOUT_MS)
    clearTimeout(reportSlowRef.current)
    reportSlowRef.current = setTimeout(() => setReportSlow(true), REPORT_SLOW_MS)
    return true
  }, [abandonReport, checkReportStart, failReport])

  // The user stops the report (#339): no error, the button is free at once.
  const cancelReport = useCallback(() => {
    if (!reportingRef.current) return
    abandonReport()
    addToast('Rapport geannuleerd')
  }, [abandonReport, addToast])

  const clearRejectedDraft = useCallback(() => setRejectedDraft(null), [])

  const clearReport = useCallback(() => {
    endReport()
    setReportSpec(null)
  }, [endReport])

  const clear = useCallback(() => {
    setMessages([])
    // Nog gebufferde deltas horen bij het gesprek dat nu sluit (#510): buffer weg, frame ook.
    deltaBufferRef.current = ''
    cancelDeltaFrame()
    // The ref too: send() checks it, and a stale true refused every next question (#337).
    busyRef.current = false
    setBusy(false)
    setThinking(false)
    setHistoryDataKeys(0)
    setOpenPlanId(null)
    setOpenFormulierId(null)
    clearTimeout(checklistTimeoutRef.current)
    setReportChecklist(GEEN_CHECKLIST)
    currentMsgRef.current = null
    lastSentRef.current = null
  }, [cancelDeltaFrame])

  // "Nieuw gesprek": the server must forget the previous conversation too,
  // otherwise the next question is answered with its context (#70).
  const startNewConversation = useCallback(() => {
    clear()
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      resettingRef.current = true
      setResetting(true)
      wsRef.current.send(JSON.stringify({ action: 'reset' }))
    }
  }, [clear])

  const verbindOpnieuw = useCallback(() => verbindOpnieuwRef.current(), [])

  // Opening a saved conversation leaves the running one as "Nieuw gesprek" does (#761): the server stops the old run
  // when it reads the history frame, and until its history_data, stream events still belong to that old run. The
  // server answers only a frame with a conversation id, so only then is there a window to wait for.
  const openConversation = useCallback((msgs, convId) => {
    clear()
    if (sendHistory(msgs, convId) && convId) {
      resettingRef.current = true
      setResetting(true)
    }
  }, [clear, sendHistory])

  return { verbruik, messages, openPlanId, sendPlanBevestiging, openFormulierId, sendFormulier, planAanpassen, withBufferedText, busy, stopping, slow, rejectedDraft, clearRejectedDraft, thinking, toasts, connected, opgegeven, bijwerken, verbindOpnieuw, resetting, historyDataKeys, hoofdgetalIds, hoofdgetallenBekend, reportBusy, reportProgress, reportSlow, reportSpec, reportChecklist, send, sendClarification, sendEigenGetal, sendSettings, sendHistory, stop, verlaat, checkReportStart, requestReportChecklist, generateReport, cancelReport, clearReport, clear, startNewConversation, openConversation, addToast }
}
