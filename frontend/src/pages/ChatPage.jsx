import { useRef, useEffect, useState, useCallback, useId } from 'react'
import { useChat } from '../hooks/useChat'
import { useEscape } from '../hooks/useEscape'
import { useDocumentTitle, pageTitle } from '../hooks/useDocumentTitle'
import { useMediaQuery, NARROW_SCREEN, STARTKAARTEN } from '../hooks/useMediaQuery'
import { AI_MELDING, MAX_CHAT_TURNS, MAX_HISTORY, MAX_MESSAGE_CHARS } from '../constants'
import { warnChatTurns } from '../contextLimits'
import { saveWorkbookWithSync, syncWorkbook } from '../workbooks'
import { pickModel, loadModelChoice, saveModelChoice, conversationModel } from '../modelChoice'
import { canGenerateReport, lastDataQuestion } from '../reportEligibility'
import { answerModels } from '../answerModel'
import { useGeavanceerd } from '../geavanceerd'
import { personalizeQuestion, startvragen, suggestionsFor } from '../suggestions'
import { PERSOONSGEGEVENS_WAARSCHUWING } from '../persoonsgegevens'
import { refusalReason } from '../sendBlockReason'
import { afsplitsing, appendPage, clearCurrentChat, conversationMessages, conversationRecord, HISTORY_FETCH_LIMIT, historyPage, loadConversationHistory, loadCurrentChat, newConversationId, nextPageQuery, nieuwerOpServer, persistConversationHistory, persistCurrentChat, upsertConversation } from '../conversationStore'
import { getToken, sessionEndedSince } from '../auth'
import { bijUitloggen, isOpgeslagen, noteerOpgeslagen, volgOpslag } from '../gesprekOpslag'
import { uitgesteldeVerwijdering, terugInLijst } from '../verwijderenMetUitstel'
import { haalUitWachtrij, verstuurWachtrij, verwijderGesprek, zetInWachtrij, zonderTeVerwijderen } from '../verwijderWachtrij'
import { buurVan, focusEerste, idsInDocument, kiezerMetId, neemFocusNaWissel } from '../focusNa'
import { useFocusNaRender } from '../hooks/useFocusNaRender'
import { useVoortgangsmelding } from '../hooks/useVoortgangsmelding'
import ToastStack from '../components/ToastStack'
import { isVerwijderd, markeerVerwijderd } from '../verwijderdGesprek'
import { heeftConcept, leesConcept, verplaatsConcept, wisConcept } from '../conceptOpslag'
import { fetchConversation, fetchConversations, putConversation, renameConversationApi, fetchSettingsConfig } from '../api'
import { buildReportHtml } from '../reportHtml'
import { roundSettled } from '../dataExport'
import { eigenGetalStatus } from '../eigenGetal'
import { groepeerFiguren } from '../figuurGroep'
import ConversationExport from '../components/ConversationExport'
import ChatNavActies, { GESPREKKENKNOP_ID, GESPREKKENLADE_ID } from '../components/ChatNavActies'
import VerbruikMelding from '../components/VerbruikMelding'
import ModelPicker from '../components/ModelPicker'
import DataSourcesModal from '../components/DataSourcesModal'
import PrivacyLink from '../components/PrivacyLink'
import FeedbackLink from '../components/FeedbackLink'
import { relatieveDatum } from '../relatieveDatum'
import { inVolgorde, noteerGesprek, useRecent } from '../recentBekeken'
import ConfirmModal from '../components/ConfirmModal'
import { GesprekNietBewaard, RapportNietBewaard } from '../components/NietBewaard'
import ScrollToBottom from '../components/ScrollToBottom'
import useAutoScroll from '../hooks/useAutoScroll'
import Composer from '../components/Composer'
import { GESPREK_ID } from '../components/SkipLink'
import { offersHerhaalAt, offersRetryAt } from '../components/ErrorRetry'
import RunProgress, { countRunSteps, currentRunStep, heavyRun } from '../components/RunProgress'
import ReportProgress from '../components/ReportProgress'
import OnderzoeksvraagDialoog from '../components/OnderzoeksvraagDialoog'
import { onderzoeksvraagVoorstel } from '../onderzoeksvraagVoorstel'
import { clarificationAnswer, hasOpenClarification, originalQuestion } from '../clarificationState'
import { planStatus } from '../planState'
import { formulierStatus } from '../formulierState'
import { SEARCH_LIMIT, SEARCH_MAX_CHARS, useConversationSearch } from '../hooks/useConversationSearch'
import { platteTekst } from '../platteTekst'
import { statusregel } from '../statusregel'
import { AFGEBROKEN_GETALLEN, heeftVerborgenGetallen, nietGecontroleerd, zoalsGetoond } from '../getalWacht'
import { welkomstSub } from '../functies'
import { onderwijsdata, useBronnenLijst } from '../bronnenLijst'
import { neemVoorgevuldeVraag, useVraagUitLink } from '../voorgevuldeVraag'
import { Message } from '../components/Message'
import { useBewaak, useLopendeRun } from '../runBewaking'
import { bijVertrek, eindigtWeggegaan, markeerWeggegaan } from '../weggegaan'
import { NIEUW_TABBLAD, promptLibrarySjablonen } from '../promptLibrary'
import HulpLink, { HulpTip } from '../components/HulpLink'

// De berichtweergave staat in components/ (#696); bestaande imports van Message uit deze pagina blijven werken.
export { Message } from '../components/Message'

// The answer of the last turn, which carries its follow-up questions (#364). A chart arrives as a
// message of its own after the answer (shown inside the answer, figuurGroep.js), so it does not count.
function lastAnswerIndex(messages) {
  return messages.findLastIndex(m => m.role === 'assistant' && !m.figures?.length)
}

// Announced once an answer is complete; streaming deltas would flood a screen reader. As plain text,
// so it does not read out the markdown signs (#589).
// Een gestopt, afgebroken of leeg antwoord zegt dat ook (#1386): anders klonk de halve tekst als een klaar antwoord, en
// een stop zonder tekst klonk als niets. Dezelfde zinnen als de statusregels onder het bericht (Message.jsx); die
// regels zelf zwijgen, zodat het één keer wordt voorgelezen.
// Een antwoord dat stopte vóór de controle, leest zijn getallen niet voor: zoals op het scherm "…", met de reden (#1618).
function lastAnswerText(messages) {
  const last = messages.findLast(m => m.role !== 'assistant' || m.content || statusregel(m))
  if (last?.role !== 'assistant' || !last.done) return ''
  const tekst = last.content && nietGecontroleerd(last) ? zoalsGetoond(last.content, last.getalregel ?? null) : last.content
  const verborgen = statusregel(last) && heeftVerborgenGetallen(last) ? AFGEBROKEN_GETALLEN : ''
  return [tekst ? platteTekst(tekst) : '', statusregel(last), verborgen].filter(Boolean).join(' ')
}

// Escape sluit de gesprekkenlade (#400). Stond de focus erin of op de knop, dan gaat hij terug naar de knop (#1383):
// in de gesloten (inerte) lade viel hij anders op <body>. Stond hij elders, dan blijft hij daar.
function focusTerugNaarLadeknop() {
  const knop = document.getElementById(GESPREKKENKNOP_ID)
  const actief = document.activeElement
  if (knop && actief && (actief === knop || document.getElementById(GESPREKKENLADE_ID)?.contains(actief))) knop.focus()
}

// Plekken waar de focus heen kan als het element dat hem had verdwijnt (#776).
const GESPREKSKNOP = '.history-btn[data-conv-id]'
const gespreksKnop = id => kiezerMetId('.history-btn', 'data-conv-id', id)
const NIEUW_GESPREK = '.new-chat-btn'
const GESPREK = '.chat-messages'
// Geen startkaarten (een gesprek, of een telefoon): de zijbalk laat dan geen vraag weg (#1583).
const GEEN_KAARTEN = []

export default function ChatPage({ openRapport, settings = {}, sector = null, bronnen = {}, user, feedbackEnabled = false, maxMessageChars = MAX_MESSAGE_CHARS, maxChatTurns = MAX_CHAT_TURNS, maxHistory = MAX_HISTORY, teOpenenGesprek = null, onGesprekGeopend, promptLibraryBaseUrl = '' }) {
  useDocumentTitle(pageTitle('Chat'))
  // Vóór useChat: zonder login gaat de stand van "Geavanceerd" mee in de vraag, voor de plankaart (#1268).
  const geavanceerd = useGeavanceerd()
  const { verbruik, messages, openPlanId, sendPlanBevestiging, planAanpassen, openFormulierId, sendFormulier, withBufferedText, busy, stopping, slow, rejectedDraft, clearRejectedDraft, thinking, connected, opgegeven, bijwerken, verbindOpnieuw, resetting, historyDataKeys, hoofdgetalIds, hoofdgetallenBekend, toasts, reportBusy, reportProgress, reportSlow, reportSpec, reportChecklist, send, sendClarification, sendEigenGetal, sendSettings, sendHistory, stop, verlaat, checkReportStart, requestReportChecklist, generateReport, cancelReport, clearReport, startNewConversation, openConversation: openInChat, addToast } = useChat({ maxHistory, geavanceerd })
  // Weggaan tijdens een antwoord of rapport (#772): eerst een bevestiging, dan stopt de run netjes (runBewaking.jsx).
  const bewaak = useBewaak()
  const runSoort = reportBusy ? 'rapport' : busy ? 'antwoord' : null
  // Wat de live-regio zegt terwijl een antwoord loopt (#1654): een korte zin, geen stapnamen.
  const voortgangsmelding = useVoortgangsmelding(busy)
  useLopendeRun(runSoort, verlaat)
  const runSoortRef = useRef(runSoort)
  useEffect(() => { runSoortRef.current = runSoort })
  // A question on its way into the input box, not sent: a follow-up question picked under the last
  // answer (#364), or the question behind a clarification card ("Anders formuleren", #494).
  const [prefill, setPrefill] = useState(null)
  const prefillComposer = useCallback(tekst => setPrefill({ tekst }), [])
  // "Pas vraag aan" bij een eigen vraag (#1584): de vraag in het invoerveld, niet verstuurd; staat er een ander concept,
  // dan vraagt de composer eerst of het weg mag.
  const pasVraagAan = useCallback(tekst => setPrefill({ tekst, vervangt: true }), [])
  const clearPrefill = useCallback(() => setPrefill(null), [])
  // "Opnieuw" under an error sends past the composer; when send() refuses it, the composer says why (#585).
  const [refusal, setRefusal] = useState(null)
  const clearRefusal = useCallback(() => setRefusal(null), [])
  const [models, setModels] = useState([])
  const [selectedModel, setSelectedModel] = useState('')
  const [defaultModel, setDefaultModel] = useState('')
  // De modelkeuze hoort bij "Geavanceerd" (#1269): zonder die instelling gaat elke vraag met het standaardmodel, en
  // de server houdt zich daar zelf ook aan (routes/chat.py, `_model`). De eigen keuze blijft bewaard voor later.
  const actiefModel = geavanceerd ? selectedModel : defaultModel
  const [showSources, setShowSources] = useState(false)
  const bronnenLijst = useBronnenLijst()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  useEscape(sidebarOpen, () => { focusTerugNaarLadeknop(); setSidebarOpen(false) })
  // Below the breakpoint the sidebar is a drawer: closed, it is out of reach (inert), and the
  // welcome block carries the suggestions instead, so they are never in the page twice (#341).
  const narrowScreen = useMediaQuery(NARROW_SCREEN)
  const kaartenPassen = useMediaQuery(STARTKAARTEN)
  const focusNa = useFocusNaRender()
  // Kwam de gebruiker hier met een knop die met zijn pagina verdween ("Probeer de chat →"), dan de focus naar het doel
  // dat die knop zette (#1532); via het menu of na herladen blijft hij waar hij is.
  useEffect(() => {
    const doel = neemFocusNaWissel()
    if (doel) focusEerste(...doel)
  }, [])
  const [initialChat] = useState(loadCurrentChat)
  // Uitloggen en sessie-einde wissen de opslag vóór deze pagina unmount. Een save of
  // fetch-resultaat dat React daarna nog uitvoert, mag het gesprek van de vorige
  // gebruiker niet terugschrijven (#507, zelfde race als de dashboardchat bij #498).
  const [tokenAtMount] = useState(getToken)
  const [conversationId, setConversationId] = useState(initialChat.id)
  const [restoredMessages, setRestoredMessages] = useState(initialChat.messages)
  // De titel van het gesprek dat net uit de lijst geopend is, voor de live-regio (#1530): die zegt "Gesprek geopend",
  // niet het hele laatste antwoord alsof het net binnenkwam.
  const [geopendGesprek, setGeopendGesprek] = useState(null)
  // Een gesprek in de verwijderwachtrij (#801) staat er ook in de lokale kopie niet in.
  const [conversationHistory, setConversationHistory] = useState(() => zonderTeVerwijderen(loadConversationHistory()))
  const historySearch = useConversationSearch()
  const { results: zoekResultaten, removeResult, restoreResult } = historySearch
  const [hasMoreHistory, setHasMoreHistory] = useState(false)
  const [loadingMoreHistory, setLoadingMoreHistory] = useState(false)
  // The conversation being fetched to open it (#509); one at a time.
  const [openingId, setOpeningId] = useState(null)
  // Het rapport dat de server niet kreeg, met de status van de PUT (#785): het blijft hier tot het lukt of gedownload is.
  const [rapportNietBewaard, setRapportNietBewaard] = useState(null)
  // Het gesprek waarvan de laatste PUT mislukte, met de status (#785); null zodra een PUT lukt.
  const [gesprekNietBewaard, setGesprekNietBewaard] = useState(null)
  // Het veld met de onderzoeksvraag vóór een rapport (#751).
  const [vraagVoorRapport, setVraagVoorRapport] = useState(false)
  const [pendingDelete, setPendingDelete] = useState(null)
  const messagesEndRef = useRef(null)
  const messagesContainerRef = useRef(null)
  const openChatRef = useRef(initialChat)
  // What the server has of the open conversation. A restored one only counts as saved when its last PUT
  // landed (#635): a reload during a question or a PUT while offline left it in this browser only.
  const savedJsonRef = useRef(null)
  if (savedJsonRef.current === null) {
    const json = JSON.stringify(initialChat.messages)
    savedJsonRef.current = isOpgeslagen(initialChat.id, json) ? json : ''
  }
  // Het verwijderde open gesprek (#530): geen lokale save schrijft het terug tot er een nieuw gesprek begint.
  const verwijderdRef = useRef(null)
  // The save in flight: opening another conversation waits for it.
  const savingRef = useRef(Promise.resolve())
  // Lukt een DELETE niet, dan komt het gesprek terug (#778). Via een ref: voerUit en de verwijderwachtrij bij het laden
  // (#801) zijn van de eerste render.
  const nietVerwijderdRef = useRef(null)

  // Ook de gesprekslijst kan op een vol quotum stuiten (#521). Eén melding per pagina, los
  // van die over het open gesprek; de lijst in het geheugen blijft staan, de server heeft alles.
  const lijstGemeldRef = useRef(false)
  const persistHistoryMetMelding = useCallback((list) => {
    if (persistConversationHistory(list) === 'ok' || lijstGemeldRef.current) return
    lijstGemeldRef.current = true
    addToast('De lokale opslag is vol: de gesprekslijst kan na verversen korter zijn.', 'warning')
  }, [addToast])

  // Een herstel zonder grafieken leek compleet (#521): zeg het één keer bij het openen.
  const onvolledigGemeldRef = useRef(false)
  useEffect(() => {
    if (!initialChat.onvolledig || onvolledigGemeldRef.current) return
    onvolledigGemeldRef.current = true
    addToast('Dit gesprek is niet volledig bewaard: grafieken ontbreken na verversen.', 'warning')
  }, [initialChat, addToast])

  // De serverlijst in de zijbalk; een lege server krijgt de gesprekken uit localStorage.
  const toonGesprekken = useCallback((rows, nogWeg) => {
    if (rows.length > 0) {
      const { items, hasMore } = historyPage(rows)
      const zichtbaar = zonderTeVerwijderen(items, nogWeg)
      persistHistoryMetMelding(zichtbaar)
      setConversationHistory(zichtbaar)
      setHasMoreHistory(hasMore)
    } else {
      // Conversations from before the server copy; a cached list without messages has nothing to migrate (#509).
      const local = loadConversationHistory().filter(c => Array.isArray(c.messages))
      if (local.length > 0) {
        Promise.allSettled(local.map(c =>
          putConversation(String(c.id), { title: c.title, timestamp: c.timestamp, messages: c.messages })
        ))
      }
    }
  }, [persistHistoryMetMelding])

  // Een mislukte lijst is geen lege lijst (#1622): de zijbalk zegt het, met een nieuwe poging; een lokale kopie blijft
  // eronder staan. Na het einde van de sessie geen melding (#507).
  const [gesprekkenFout, setGesprekkenFout] = useState(false)
  const gesprekkenMislukt = useCallback(() => {
    if (!sessionEndedSince(tokenAtMount)) setGesprekkenFout(true)
  }, [tokenAtMount])
  const opnieuwGesprekken = useCallback(() => {
    fetchConversations({ limit: HISTORY_FETCH_LIMIT }).then(rows => {
      if (sessionEndedSince(tokenAtMount)) return
      setGesprekkenFout(false)
      toonGesprekken(rows)
    }).catch(gesprekkenMislukt)
  }, [tokenAtMount, toonGesprekken, gesprekkenMislukt])

  // Load conversations from server on mount; migrate localStorage if server is empty.
  // Wat de server nog niet als verwijderd bevestigde (de wachtrij, #801), gaat nu opnieuw en staat tot dan niet in de
  // lijst. Lukt het weer niet, dan komt het gesprek terug op zijn plaats, met de melding en "Opnieuw proberen" van #778.
  useEffect(() => {
    let actief = true
    const rijen = fetchConversations({ limit: HISTORY_FETCH_LIMIT })
    const nogWeg = verstuurWachtrij(id => rijen.catch(() => []).then(rows => {
      if (!actief) return
      const { items } = historyPage(rows)
      const lijst = items.findIndex(c => String(c.id) === id)
      nietVerwijderdRef.current(items[lijst] ?? { id }, { lijst, zoek: -1 })
    }))
    rijen.then(rows => {
      // Het antwoord kan na uitloggen binnenkomen; dan niets meer opslaan (#507).
      if (sessionEndedSince(tokenAtMount)) return
      toonGesprekken(rows, nogWeg)
    }).catch(() => { if (actief) gesprekkenMislukt() })
    return () => { actief = false }
  }, [tokenAtMount, toonGesprekken, gesprekkenMislukt])

  // The unmount save runs after the last render, so it reads the open conversation from a ref.
  useEffect(() => {
    openChatRef.current = { id: conversationId, messages: [...restoredMessages, ...messages] }
  }, [conversationId, restoredMessages, messages])

  // Elke verbinding is een nieuwe serversessie: bij de eerste en na elke herverbinding krijgt de server het open
  // gesprek, met zijn id voor de data-keys (#472, #756). Na het effect hierboven, zodat de ref actueel is.
  useEffect(() => {
    if (!connected) return
    const { id, messages: open } = openChatRef.current
    if (open.length) sendHistory(open, id)
  }, [connected, sendHistory])

  // Een vol quotum faalde stil (#511): meld het één keer; bij de terugval zonder
  // figuren blijft de tekst behouden en weet de gebruiker wat er na verversen mist.
  const quotaGemeldRef = useRef(false)
  const persistMetMelding = useCallback((id, all) => {
    const uitkomst = persistCurrentChat(id, all)
    if (uitkomst === 'ok' || quotaGemeldRef.current) return
    quotaGemeldRef.current = true
    addToast(uitkomst === 'zonder_figuren'
      ? 'De lokale opslag is bijna vol: grafieken van dit gesprek komen na verversen niet terug.'
      : 'De lokale opslag is vol: dit gesprek wordt niet lokaal bewaard.', 'warning')
  }, [addToast])

  // Persist full visible chat so it survives browser refresh / tab close.
  // Niet per tekstfragment (#511): tijdens het streamen verandert messages honderden
  // keren en elke keer het hele gesprek serialiseren groeit mee met de gesprekslengte.
  // Opslaan gebeurt bij elk afgerond antwoord (busy false) en bij pagehide hieronder.
  useEffect(() => {
    if (busy || sessionEndedSince(tokenAtMount)) return
    const all = [...restoredMessages, ...messages]
    if (all.length && !isVerwijderd(verwijderdRef.current, conversationId, all)) persistMetMelding(conversationId, all)
  }, [busy, conversationId, messages, restoredMessages, tokenAtMount, persistMetMelding])

  // Sluit de tab tijdens het streamen, dan is dit het laatste moment om te bewaren (#520).
  // Bij pagehide is de zichtbaarheid vaak nog 'visible' (Safari/iOS), dus die check hoort
  // alleen bij visibilitychange. De deltabuffer wordt meegelezen: een verborgen tab pauzeert
  // het frame dat hem leegt.
  // Bij pagehide gaat de pagina echt weg (herladen, tabblad dicht): liep er een antwoord of rapport, dan stopte de
  // gebruiker het zelf, en dat zegt het herstel ("Gestopt omdat je wegging", #1625), niet "Verbinding verbroken".
  // Alleen verborgen (een ander tabblad) loopt de run door; die markering volgt dan niet.
  useEffect(() => {
    const opslaan = (vertrek = false) => {
      if (sessionEndedSince(tokenAtMount)) return
      const { id, messages: open } = openChatRef.current
      const all = bijVertrek(withBufferedText(open), vertrek ? runSoortRef.current : null)
      if (all.length && !isVerwijderd(verwijderdRef.current, id, all)) persistMetMelding(id, all)
      // Nog niets gevraagd, wel een concept getypt (#1623): het id blijft, zodat het concept na herladen terugkomt.
      else if (!all.length && heeftConcept(id)) persistCurrentChat(id, all)
    }
    const bijVertrekken = () => opslaan(true)
    const bijZichtbaarheid = () => {
      if (document.visibilityState === 'hidden') opslaan()
    }
    window.addEventListener('pagehide', bijVertrekken)
    document.addEventListener('visibilitychange', bijZichtbaarheid)
    return () => {
      window.removeEventListener('pagehide', bijVertrekken)
      document.removeEventListener('visibilitychange', bijZichtbaarheid)
    }
  }, [tokenAtMount, persistMetMelding, withBufferedText])

  // Een ander tabblad (of apparaat) bewaarde intussen vragen die dit tabblad niet kent; de server weigerde de opslag
  // met 409, zodat die vragen blijven staan (#760). Deze versie gaat dan verder als nieuw gesprek, met een titel
  // waaraan je de afsplitsing herkent, en een melding zegt waar het staat. Is het gesprek niet meer open (een ander
  // gesprek gekozen), dan wordt de afsplitsing toch bewaard, maar blijft het open gesprek staan.
  const afsplitsen = useCallback((id, verstuurd) => {
    const open = openChatRef.current.id === id
    const all = open ? openChatRef.current.messages : verstuurd
    const titel = loadConversationHistory().find(c => String(c.id) === String(id))?.title
    const record = afsplitsing(newConversationId(), all, titel)
    if (!record) return
    const json = JSON.stringify(all)
    if (open) {
      openChatRef.current = { id: record.id, messages: all }
      savedJsonRef.current = json
      // Het concept in het invoerveld gaat mee naar het nieuwe id (#1623).
      verplaatsConcept(id, record.id)
      setConversationId(record.id)
    }
    const lijst = upsertConversation(loadConversationHistory(), record)
    persistHistoryMetMelding(lijst)
    setConversationHistory(lijst)
    addToast(`Dit gesprek is intussen in een ander tabblad of op een ander apparaat bijgewerkt. Om niets te overschrijven staat jouw versie nu apart: "${record.title}".`, 'warning')
    savingRef.current = volgOpslag(putConversation(String(record.id), { title: record.title, timestamp: record.timestamp, messages: all }))
      .then(() => {
        if (sessionEndedSince(tokenAtMount) || !open) return
        noteerOpgeslagen(record.id, json)
      }, err => {
        // Mislukt ook deze opslag, dan gaat hij bij de volgende kans opnieuw, net als elke andere (#635).
        if (savedJsonRef.current === json) savedJsonRef.current = ''
        if (!sessionEndedSince(tokenAtMount)) setGesprekNietBewaard({ id: record.id, status: err?.status })
      })
  }, [tokenAtMount, addToast, persistHistoryMetMelding])

  // One record per conversation: each save overwrites it, and an unchanged conversation is not written again.
  // Sends the open conversation to the server and returns the updated history list, or null when
  // there is nothing new. Of the state it only sets the save status (#785), which after an unmount does nothing,
  // so the unmount save can use it too (#521).
  // A deleted open conversation also returns null until a new question (#535); savedJsonRef stays
  // as it is then, so after an undo (which resets it) the next save writes the conversation again.
  const putOpenConversation = useCallback(() => {
    if (sessionEndedSince(tokenAtMount)) return null
    const { id, messages: all } = openChatRef.current
    if (isVerwijderd(verwijderdRef.current, id, all)) return null
    const record = conversationRecord(id, all)
    const json = JSON.stringify(all)
    if (!record || json === savedJsonRef.current) return null
    // Een nieuwe vraag na het verwijderen maakt het weer een gesprek dat blijft (#535). Dan ook uit de verwijderwachtrij:
    // anders verwijderde het volgende laden wat de gebruiker er daarna nog in vroeg (#801).
    haalUitWachtrij(id)
    // A failed PUT does not count as saved (#635): the next chance (an answer, the connection back) sends it again.
    const vorige = savedJsonRef.current
    savedJsonRef.current = json
    savingRef.current = volgOpslag(putConversation(String(id), { title: record.title, timestamp: record.timestamp, messages: all }))
      .then(() => {
        if (sessionEndedSince(tokenAtMount)) return
        noteerOpgeslagen(id, json)
        setGesprekNietBewaard(prev => (prev?.id === id ? null : prev))
      }, err => {
        if (savedJsonRef.current === json) savedJsonRef.current = vorige
        // Na het uitloggen (ook een 401 die de sessie beëindigde) is er niemand meer om het te zeggen.
        if (sessionEndedSince(tokenAtMount)) return
        if (err?.status === 409) afsplitsen(id, all)
        else setGesprekNietBewaard({ id, status: err?.status })
      })
    return upsertConversation(loadConversationHistory(), record)
  }, [tokenAtMount, afsplitsen])

  // Returns the save in flight, so a caller can wait until the server has the conversation.
  const saveConversation = useCallback(() => {
    const updated = putOpenConversation()
    if (updated) {
      persistHistoryMetMelding(updated)
      setConversationHistory(updated)
    }
    return savingRef.current
  }, [putOpenConversation, persistHistoryMetMelding])

  // Save every finished answer, so closing the tab loses nothing. Also when the connection is back: a save
  // that failed offline goes again then (#635); an unchanged conversation is not sent twice.
  useEffect(() => {
    if (!busy) saveConversation()
  }, [busy, connected, saveConversation])

  // Een gesprek zonder vragen komt nergens terug: wie een ander gesprek kiest, laat zijn concept niet achter (#1623).
  const vergeetLeegConcept = useCallback(() => {
    const { id, messages: open } = openChatRef.current
    if (!open.length) wisConcept(id)
  }, [])

  const handleClear = useCallback(() => {
    vergeetLeegConcept()
    saveConversation()
    setRestoredMessages([])
    setGeopendGesprek(null)
    setSidebarOpen(false)
    clearCurrentChat()
    setConversationId(newConversationId())
    savedJsonRef.current = '[]'
    verwijderdRef.current = null
    // A new conversation starts on the user's own choice, not on the model of the one just open.
    setSelectedModel(pickModel(models, loadModelChoice(), defaultModel))
    startNewConversation()
    // Op een telefoon is de lade met de knop nu dicht en inert: de focus naar waar je een vraag typt (#776).
    focusNa('.chat-input', GESPREK)
  }, [startNewConversation, saveConversation, models, defaultModel, focusNa, vergeetLeegConcept])

  const openConversation = useCallback((conv) => {
    vergeetLeegConcept()
    setSidebarOpen(false)
    setConversationId(String(conv.id))
    const restored = conversationMessages(conv)
    savedJsonRef.current = JSON.stringify(restored)
    verwijderdRef.current = null
    setRestoredMessages(restored)
    setGeopendGesprek(conv.title || 'Gesprek')
    // A follow-up continues on the model the conversation used, not on whatever the picker showed (#242).
    setSelectedModel(current => pickModel(models, conversationModel(restored), current))
    // Leeg, naar de server, en tot zijn antwoord geen events meer van een run die nog liep (#761).
    openInChat(restored, String(conv.id))
    // Naar het gesprek zelf, niet naar het invoerveld: wie een gesprek opent wil eerst lezen, en op een telefoon
    // schoof het toetsenbord er anders overheen. De knop in de lijst was tijdens het openen uitgeschakeld (#776).
    focusNa(GESPREK)
  }, [openInChat, models, focusNa, vergeetLeegConcept])

  // The list holds no messages (#509): opening a conversation fetches it. The open conversation is
  // saved first and that save awaited, so reopening what was just asked never races its own PUT.
  const handleLoad = useCallback((conv) => {
    if (openingId) return
    setOpeningId(conv.id)
    Promise.resolve(saveConversation())
      .then(() => fetchConversation(String(conv.id)))
      .then(full => {
        if (sessionEndedSince(tokenAtMount)) return
        openConversation(full)
        noteerGesprek(full.id)
      })
      .catch(() => addToast('Gesprek openen is mislukt. Probeer het opnieuw.', 'error'))
      .finally(() => setOpeningId(null))
  }, [openingId, saveConversation, openConversation, addToast, tokenAtMount])

  // Ging het gesprek op een ander apparaat verder (#1692), dan is de lokale kopie verouderd: bij binnenkomst de
  // serverversie ophalen en die tonen als zij nieuwer is (nieuwerOpServer). Zoals openConversation, maar zonder de
  // focus te verplaatsen en met het concept in het invoerveld erbij (#1623). Niet als de gebruiker intussen typte, een
  // vraag stelde, een ander gesprek opende of er een run loopt: dan wint wat hij doet, en de opslag en zo nodig de
  // afsplitsing (#760) lossen het verschil op. Mislukt het ophalen, dan blijft de lokale kopie met een melding.
  const [serverStand, setServerStand] = useState(null)
  const modelsRef = useRef(models)
  useEffect(() => { modelsRef.current = models })
  const openInChatRef = useRef(openInChat)
  useEffect(() => { openInChatRef.current = openInChat })
  const [conceptBijStart] = useState(() => leesConcept(initialChat.id))
  useEffect(() => {
    const { id, messages: lokaal } = initialChat
    if (!lokaal.length) return
    let actief = true
    const timestamp = loadConversationHistory().find(c => String(c.id) === String(id))?.timestamp
    const ongemoeid = () => actief && !sessionEndedSince(tokenAtMount) && !runSoortRef.current &&
      openChatRef.current.id === id && openChatRef.current.messages.length === lokaal.length &&
      leesConcept(id) === conceptBijStart
    Promise.resolve().then(() => fetchConversation(String(id))).then(server => {
      if (!ongemoeid() || !nieuwerOpServer({ messages: lokaal, timestamp }, server)) return
      const restored = conversationMessages(server)
      const json = JSON.stringify(restored)
      openChatRef.current = { id, messages: restored }
      savedJsonRef.current = json
      noteerOpgeslagen(id, json)
      verwijderdRef.current = null
      setRestoredMessages(restored)
      setSelectedModel(current => pickModel(modelsRef.current, conversationModel(restored), current))
      openInChatRef.current(restored, id)
      setServerStand('bijgewerkt')
    }, err => {
      // Nog niet bewaard (404): de lokale kopie is de enige, er valt niets te melden.
      if (!actief || sessionEndedSince(tokenAtMount) || err?.status === 404) return
      if (openChatRef.current.id === id) setServerStand('verouderd')
    })
    return () => { actief = false }
  }, [initialChat, tokenAtMount, conceptBijStart])

  // Een ander of nieuw gesprek stopt een lopende run: via de bevestiging (#772).
  const laadGesprek = useCallback(conv => bewaak(() => handleLoad(conv)), [bewaak, handleLoad])
  const nieuwGesprek = useCallback(() => bewaak(handleClear), [bewaak, handleClear])

  // A conversation picked in the search palette (#602) opens here, once; App forgets it straight away.
  const handleLoadRef = useRef(handleLoad)
  useEffect(() => { handleLoadRef.current = handleLoad })
  useEffect(() => {
    if (!teOpenenGesprek) return
    onGesprekGeopend?.()
    bewaak(() => handleLoadRef.current({ id: teOpenenGesprek }))
  }, [teOpenenGesprek, onGesprekGeopend, bewaak])

  // A question from a link into the app (#709) starts a new conversation and waits in the box, unsent. The
  // conversation that was open is saved first, as with "Nieuw gesprek". A link that arrives while an answer or a
  // report is under way does not break it off: the question waits until the run is done (#806).
  const handleClearRef = useRef(handleClear)
  useEffect(() => { handleClearRef.current = handleClear })
  const vraagUitLink = useVraagUitLink()
  const runLoopt = busy || reportBusy
  useEffect(() => {
    if (runLoopt) return
    const vraag = neemVoorgevuldeVraag()
    if (!vraag) return
    if (openChatRef.current.messages.length) handleClearRef.current()
    prefillComposer(vraag)
  }, [prefillComposer, vraagUitLink, runLoopt])

  // Older conversations stay on the server until asked for (#123).
  const handleLoadMoreHistory = useCallback(() => {
    if (!conversationHistory.length) return
    setLoadingMoreHistory(true)
    fetchConversations({ limit: HISTORY_FETCH_LIMIT, ...nextPageQuery(conversationHistory) })
      .then(rows => {
        if (sessionEndedSince(tokenAtMount)) return
        const { items, hasMore } = historyPage(rows)
        setConversationHistory(current => appendPage(current, items))
        setHasMoreHistory(hasMore)
      })
      .catch(() => addToast('Oudere gesprekken laden is mislukt. Probeer het opnieuw.', 'error'))
      .finally(() => setLoadingMoreHistory(false))
  }, [conversationHistory, addToast, tokenAtMount])

  const handleDeleteConversation = useCallback((id) => {
    setPendingDelete(id)
  }, [])

  // De DELETE gaat pas na de bedenktijd (#493); de lijst zonder het gesprek staat al lokaal.
  const conversationIdRef = useRef(conversationId)
  conversationIdRef.current = conversationId
  const sluitUndoToastRef = useRef(null)
  const verwijderOpServer = useCallback((conv, plek) => {
    verwijderGesprek(conv.id).catch(() => nietVerwijderdRef.current(conv, plek))
  }, [])
  const verwijderingRef = useRef(null)
  if (!verwijderingRef.current) {
    verwijderingRef.current = uitgesteldeVerwijdering({
      voerUit: (conv, plek) => {
        sluitUndoToastRef.current?.()
        sluitUndoToastRef.current = null
        verwijderOpServer(conv, plek)
        // Het concept gaat niet mee met een verwijderd gesprek (#1623).
        wisConcept(conv.id)
        // Het open gesprek: de lokale kopie gaat nu pas weg; wat op het scherm staat blijft tot een nieuw gesprek.
        // Kwam er binnen de bedenktijd een nieuwe vraag, dan is het weer een gesprek dat bewaard blijft (#535).
        const open = String(conv.id) === conversationIdRef.current
        if (open && isVerwijderd(verwijderdRef.current, conv.id, openChatRef.current.messages)) clearCurrentChat()
      },
    })
  }

  // Terug waar het stond: in de lijst en/of in de zoekresultaten (#529); een treffer buiten de lijst blijft eruit.
  const zetTerug = useCallback((conv, { lijst, zoek }) => {
    restoreResult(conv, zoek)
    if (lijst < 0) return
    const updated = terugInLijst(loadConversationHistory(), conv, lijst)
    persistHistoryMetMelding(updated)
    setConversationHistory(updated)
  }, [restoreResult, persistHistoryMetMelding])

  // De server heeft het gesprek nog: het staat weer in de lijst, met een melding en een nieuwe poging (#778). Niet
  // na het uitloggen: de lijst van deze gebruiker is dan gewist en hoort niet terug in de browser.
  nietVerwijderdRef.current = (conv, plek) => {
    if (sessionEndedSince(tokenAtMount)) return
    zetTerug(conv, plek)
    const sluit = addToast('Gesprek verwijderen is niet gelukt. Het staat weer in de lijst.', 'error', {
      duur: 10000,
      actie: {
        label: 'Opnieuw proberen',
        onClick: () => {
          sluit()
          const zonder = loadConversationHistory().filter(c => String(c.id) !== String(conv.id))
          persistHistoryMetMelding(zonder)
          setConversationHistory(zonder)
          removeResult(conv.id)
          verwijderOpServer(conv, plek)
        },
      },
    })
  }

  const ongedaanMaken = useCallback(() => {
    const hersteld = verwijderingRef.current.ongedaan()
    sluitUndoToastRef.current?.()
    sluitUndoToastRef.current = null
    if (!hersteld) return
    haalUitWachtrij(hersteld.conv.id)
    // De focus naar het teruggezette gesprek, als het in de lijst of de zoekresultaten terugkomt (#776).
    focusNa(gespreksKnop(hersteld.conv.id), NIEUW_GESPREK)
    zetTerug(hersteld.conv, hersteld.index)
    // Was het het open gesprek, dan mag de volgende save het weer wegschrijven; de lokale kopie meteen (#530).
    if (String(hersteld.conv.id) !== conversationIdRef.current) return
    savedJsonRef.current = ''
    verwijderdRef.current = null
    if (sessionEndedSince(tokenAtMount)) return
    const { id, messages: open } = openChatRef.current
    const all = withBufferedText(open)
    if (all.length) persistMetMelding(id, all)
  }, [zetTerug, persistMetMelding, withBufferedText, tokenAtMount, focusNa])

  const confirmDeleteConversation = useCallback(() => {
    if (!pendingDelete) return
    // Nu de rij nog in de lijst staat: het gesprek dat erna komt, of anders het vorige (#776).
    const buur = buurVan(idsInDocument(GESPREKSKNOP, 'data-conv-id'), pendingDelete)
    const index = conversationHistory.findIndex(c => c.id === pendingDelete)
    // Een zoektreffer hoeft niet in de geladen lijst te staan (#529): dan komt het gesprek uit de zoekresultaten.
    const zoekIndex = zoekResultaten?.findIndex(c => String(c.id) === String(pendingDelete)) ?? -1
    const conv = conversationHistory[index] ?? zoekResultaten?.[zoekIndex]
    if (index >= 0) {
      const updated = conversationHistory.filter(c => c.id !== pendingDelete)
      persistHistoryMetMelding(updated)
      setConversationHistory(updated)
    }
    // Deleting the open conversation must not bring it back on the next save; only a new question does.
    const openVerwijderd = String(pendingDelete) === conversationId
    if (openVerwijderd) savedJsonRef.current = JSON.stringify(openChatRef.current.messages)
    setPendingDelete(null)
    // Nergens meer te vinden (de zoekresultaten ververst?): nooit stil sluiten, de gebruiker denkt dat het weg is.
    if (!conv) {
      addToast('Gesprek verwijderen is mislukt. Probeer het opnieuw.', 'error')
      return
    }
    // Al bij het bevestigen, niet pas in voerUit: zo schrijft ook een pagehide binnen de bedenktijd
    // het gesprek niet terug, in welke volgorde de listeners ook lopen (#530).
    if (openVerwijderd) verwijderdRef.current = markeerVerwijderd(conversationId, openChatRef.current.messages)
    removeResult(conv.id)
    // Het id staat vanaf nu in de wachtrij (#801): sluit de tab of stopt de browser voordat de server de DELETE
    // bevestigt, dan gaat ze bij het volgende laden alsnog. Ongedaan maken haalt het er weer uit.
    zetInWachtrij(conv.id)
    verwijderingRef.current.plan(conv, { lijst: index, zoek: zoekIndex })
    sluitUndoToastRef.current?.()
    // De focus gaat naar Ongedaan maken; zolang die focus of de muis heeft, staat de bedenktijd stil. Tab of Escape
    // zet de focus op het gesprek naast het verwijderde, en dan loopt de tijd verder (#776). De melding sluit als
    // de verwijdering doorgaat (voerUit) of ongedaan wordt gemaakt, niet op een eigen klok.
    sluitUndoToastRef.current = addToast('Gesprek verwijderd.', 'info', {
      duur: null,
      actie: { label: 'Ongedaan maken', onClick: ongedaanMaken },
      focus: true,
      pauzeer: () => verwijderingRef.current.pauzeer(),
      hervat: () => verwijderingRef.current.hervat(),
      verlaat: () => focusEerste(buur && gespreksKnop(buur), GESPREKSKNOP, NIEUW_GESPREK, '.chat-input'),
    })
  }, [pendingDelete, conversationHistory, zoekResultaten, removeResult, conversationId, addToast, ongedaanMaken, persistHistoryMetMelding])

  // Tab sluiten, weg van deze pagina of uitloggen: een lopende bedenktijd eindigt dan meteen in de DELETE. Bij het
  // uitloggen vóórdat het token weg is (#778): de unmount hieronder komt pas daarna.
  useEffect(() => {
    const nu = () => verwijderingRef.current.nu()
    window.addEventListener('pagehide', nu)
    const afmelden = bijUitloggen(nu)
    return () => {
      window.removeEventListener('pagehide', nu)
      afmelden()
      nu()
    }
  }, [])

  const handleRenameConversation = useCallback((id, newTitle) => {
    const trimmed = newTitle.trim()
    if (!trimmed) return
    const previous = conversationHistory
    const updated = previous.map(c => c.id === id ? { ...c, title: trimmed } : c)
    persistHistoryMetMelding(updated)
    setConversationHistory(updated)
    renameConversationApi(String(id), trimmed).catch(() => {
      persistHistoryMetMelding(previous)
      setConversationHistory(previous)
      addToast('Hernoemen is mislukt. Probeer het opnieuw.', 'error')
    })
  }, [conversationHistory, addToast, persistHistoryMetMelding])

  // Save conversation on unmount (navigation away); clear current-chat key since it's now in history
  useEffect(() => () => {
    // Logging out unmounts this page after App cleared the stored history;
    // saving here would write the conversation straight back.
    if (sessionEndedSince(tokenAtMount)) return
    // Weg zonder de bevestiging (de terugknop van de browser) terwijl er iets liep: ook dan gestopt omdat je wegging (#772).
    const soort = runSoortRef.current
    if (soort) {
      const { id, messages: open } = openChatRef.current
      openChatRef.current = { id, messages: markeerWeggegaan(open, { rapport: soort === 'rapport' }) }
    }
    // No toast or state here: both live in the page that is going away. A full storage
    // was already reported by the save after each finished answer (#521).
    const updated = putOpenConversation()
    if (updated) persistConversationHistory(updated)
    // Wie wegging terwijl er iets liep, vindt bij terugkeer hetzelfde gesprek terug (#772), en wie een vraag aan het
    // typen was ook, met die vraag in het invoerveld (#1623); anders begint /chat leeg.
    const { id, messages: open } = openChatRef.current
    if ((eindigtWeggegaan(open) || heeftConcept(id)) && !isVerwijderd(verwijderdRef.current, id, open)) persistCurrentChat(id, open)
    else clearCurrentChat()
  }, [putOpenConversation, tokenAtMount])

  const handleModelChange = useCallback((id) => {
    setSelectedModel(id)
    saveModelChoice(id)
  }, [])

  // Load available models once
  useEffect(() => {
    fetchSettingsConfig()
      .then(cfg => {
        const offered = cfg.models || []
        const own = pickModel(offered, loadModelChoice(), cfg.default_model || '')
        setModels(offered)
        setDefaultModel(cfg.default_model || '')
        setSelectedModel(pickModel(offered, conversationModel(initialChat.messages), own))
      })
      .catch(() => setModels([]))
  }, [initialChat])

  useEffect(() => {
    const s = chatSettings(actiefModel, settings.instelling, settings.functie)
    if (Object.keys(s).some(k => s[k])) sendSettings(s)
  }, [actiefModel, settings.instelling, settings.functie, sendSettings])

  useAutoScroll(messagesContainerRef, messages)

  // Opnieuw na een foutmelding (#333). Met een ander model gaan de instellingen eerst:
  // de server beantwoordt de vraag met het model uit zijn instellingen.
  const handleRetry = (question, modelId) => {
    if (modelId && modelId !== actiefModel) {
      handleModelChange(modelId)
      sendSettings(chatSettings(modelId, settings.instelling, settings.functie))
    }
    verstuur(question)
  }

  // De vraag achter het antwoord op index i opnieuw: na een herstart haalt alleen dat de data terug (CH-44).
  const herhaalVoor = i => {
    const vraag = questionBefore(displayMessages, i)?.content
    return vraag ? () => handleRetry(vraag) : null
  }

  // "Anders formuleren" op de kaart op index i (#494): de vraag gaat terug in de invoer, niet de deur uit.
  // Zonder vraag ervoor (een gesprek dat met de kaart begint) is er geen knop.
  const andersFormulerenVoor = i => {
    const vraag = originalQuestion(displayMessages, i)
    return vraag ? () => prefillComposer(vraag) : null
  }

  // Eerst de onderzoeksvraag (#751). Kan er nu geen rapport starten, dan zegt een melding waarom, zonder veld (#648).
  // Naast het veld vraagt de server welke beurten met data het rapport kan dragen, voor de checklist (#908).
  const handleMakeRapport = useCallback(() => {
    if (!checkReportStart()) return
    requestReportChecklist()
    setVraagVoorRapport(true)
  }, [checkReportStart, requestReportChecklist])

  // Gaat het verzoek niet de deur uit (verbinding net weg), dan blijft het veld open met de tekst erin.
  // Zonder checklist (geen keuze te maken) gaat er geen beurtenlijst mee: het rapport rust dan op het hele gesprek.
  // Met checklist gaan ook de gekozen figuren mee (#993); het rapport toont precies die, met een ander grafiektype
  // waar de gebruiker dat koos (#996).
  // De keuze uit de dialoog: de vorm (#997) altijd, de beurten, figuren en tabellen (#1535) alleen met een checklist.
  const handleGenereer = useCallback((onderzoeksvraag, { vorm, beurten, figuren, soorten, tabellen } = {}) => {
    if (!generateReport(user, onderzoeksvraag, beurten, figuren, soorten, { vorm, tabellen })) return
    setVraagVoorRapport(false)
    // De knop die het veld opende staat uit zolang het rapport loopt, dus de dialoog kan de focus niet teruggeven: die
    // viel op <body>. Nu naar Annuleer van de voortgang, anders het invoerveld (#1526).
    focusNa('.report-cancel-btn', '.chat-input')
  }, [generateReport, user, focusNa])

  // Save the generated report as a workbook when the spec arrives
  useEffect(() => {
    if (!reportSpec || sessionEndedSince(tokenAtMount)) return
    const htmlContent = buildReportHtml(reportSpec, { instelling: settings?.instelling })
    const description = `Rapport door ${reportSpec.auteur || 'onbekend'} · gemaakt op ${reportSpec.datum || ''}`
    saveWorkbookWithSync({
      title: reportSpec.title || 'Rapport',
      description,
      htmlContent,
      type: 'report',
    }).then(result => {
      if (result.ok) {
        openRapport?.(result.workbook)
      } else if (!sessionEndedSince(tokenAtMount)) {
        setRapportNietBewaard(result)
      }
      clearReport()
    })
  }, [reportSpec, settings?.instelling, openRapport, clearReport, tokenAtMount])

  // Een nieuwe poging; lukt die, dan opent het rapport zoals na een geslaagde eerste keer.
  const bewaarRapportOpnieuw = useCallback(() => {
    if (!rapportNietBewaard) return
    syncWorkbook(rapportNietBewaard.workbook).then(result => {
      if (sessionEndedSince(tokenAtMount)) return
      if (!result.ok) {
        setRapportNietBewaard(result)
        return
      }
      setRapportNietBewaard(null)
      openRapport?.(result.workbook)
    })
  }, [rapportNietBewaard, openRapport, tokenAtMount])

  const displayMessages = [...restoredMessages, ...messages]
  // Een grafiek staat in de bubbel van zijn antwoord, niet als bericht eronder (#610).
  const rijen = groepeerFiguren(displayMessages)
  const vervolgIndex = lastAnswerIndex(displayMessages)
  const modelLabels = answerModels(displayMessages, models)
  const hasMessages = displayMessages.length > 0
  // Op desktop staan in een lege chat voorbeeldvragen als kaarten onder het welkom (#1583): in de dichte categorieën
  // van de zijbalk vond een nieuwe gebruiker ze niet. Op een telefoon blijven de categorieën in het midden staan.
  const startkaarten = !hasMessages && (!narrowScreen || kaartenPassen)
    ? startvragen(sector, { profiel: Boolean(settings.instelling?.trim()) })
    : GEEN_KAARTEN
  const userTurnCount = displayMessages.filter(m => m.role === 'user' && !m.isError).length
  // Per bericht het nummer van de laatste vraag ervoor (#1534): een tabel in een antwoord noemt het in zijn naam.
  const vraagNummers = displayMessages.reduce((nummers, m, i) => {
    nummers.push((nummers[i - 1] ?? 0) + (m.role === 'user' && !m.formulierAntwoord ? 1 : 0))
    return nummers
  }, [])
  // Both limits come from the server via /api/config (#789); the banners count questions, not messages.
  const atContextLimit = userTurnCount >= maxChatTurns
  const nearContextLimit = userTurnCount >= warnChatTurns(maxChatTurns)

  // Alles wat buiten de composer om een vraag verstuurt (suggesties, voorbeeldvragen, opnieuw sturen, "Ga verder",
  // "Stel de laatste vraag opnieuw", "Opnieuw" bij een fout) gaat hierlangs (#774): dezelfde voorwaarden als de
  // composer, en een weigering staat onder het invoerveld met dezelfde reden (#585). Geeft terug of de vraag wegging.
  // In de open lade op een telefoon ligt het invoerveld onder de lade: de reden dan als melding erboven (die ligt
  // boven de lade), niet ook nog onder het invoerveld, anders hoort een schermlezer hem twee keer.
  const weiger = useCallback(() => {
    if (!(narrowScreen && sidebarOpen)) return setRefusal({})
    addToast(refusalReason({ connected, busy, resetting, reporting: reportBusy, atContextLimit }).text, 'warning')
  }, [narrowScreen, sidebarOpen, addToast, connected, busy, resetting, reportBusy, atContextLimit])
  const verstuur = useCallback((content) => {
    if (!atContextLimit && send(content)) return true
    weiger()
    return false
  }, [atContextLimit, send, weiger])
  // Een verduidelijking maakt een al gestelde vraag af: geen nieuwe vraag, dus geen weigering op de limiet van
  // maxChatTurns vragen. Anders kwam de laatste vraag van een volle chat nooit af.
  const verstuurKeuze = useCallback((keuze) => {
    if (sendClarification(keuze)) return true
    weiger()
    return false
  }, [sendClarification, weiger])
  // De plankaart (#1268): "Klopt, ga door" maakt een gestelde vraag af, zoals een verduidelijking; "Pas aan" zet de vraag
  // met de plankeuzes in het invoerveld en verstuurt niets.
  const verstuurPlan = useCallback((msg) => {
    if (sendPlanBevestiging(msg.id, msg.plan)) return true
    weiger()
    return false
  }, [sendPlanBevestiging, weiger])
  const pasPlanAan = useCallback((msg) => prefillComposer(planAanpassen(msg.id, msg.plan)), [planAanpassen, prefillComposer])
  // Het verduidelijkingsformulier (#1306) maakt net als een kaart een gestelde vraag af: geen weigering op de limiet.
  const verstuurFormulier = useCallback((msg, antwoorden) => {
    if (sendFormulier(msg.id, msg.formulier, antwoorden)) return true
    weiger()
    return false
  }, [sendFormulier, weiger])
  const reportState = canGenerateReport(messages, restoredMessages, historyDataKeys)

  // Op een telefoon staat de knop onder het laatste antwoord, in de berichten (#596); op desktop in de statusrij.
  // Zonder verbinding of tijdens een nieuw gesprek ziet de knop er uit als niet beschikbaar, maar een tik komt
  // nog aan: checkReportStart zegt dan waarom het rapport nu niet start (#648). Alleen een lopend rapport zet hem uit.
  const rapportKnop = reportState === 'ready' && (
    <button type="button" className="make-rapport-btn" onClick={handleMakeRapport} disabled={reportBusy}
      aria-disabled={!connected || resetting || undefined}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 14, height: 14 }}>
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <line x1="16" y1="13" x2="8" y2="13" /><line x1="16" y1="17" x2="8" y2="17" /><polyline points="10 9 9 9 8 9" />
      </svg>
      {reportBusy ? 'Rapport wordt gemaakt…' : 'Maak rapport'}
    </button>
  )

  // A conversation with a question counts as opened in this browser (#603), also a new one.
  useEffect(() => { if (hasMessages) noteerGesprek(conversationId) }, [hasMessages, conversationId])
  const recent = useRecent()
  const gaVerder = inVolgorde(recent.gesprekken, conversationHistory).find(c => String(c.id) !== conversationId)

  return (
    <>
      <ToastStack toasts={toasts} />
      {vraagVoorRapport && (
        <OnderzoeksvraagDialoog voorstel={aan => onderzoeksvraagVoorstel(displayMessages, reportChecklist?.items, aan)} max={maxMessageChars}
          checklist={reportChecklist} functie={settings?.functie} onGenereer={handleGenereer}
          onClose={() => setVraagVoorRapport(false)} />
      )}
      <div className="chat-layout">
        {/* Sidebar overlay (mobile) */}
        {sidebarOpen && (
          <div className="sidebar-overlay" onClick={() => setSidebarOpen(false)} aria-hidden="true" />
        )}

        {/* Sidebar */}
        <aside id={GESPREKKENLADE_ID} className={`chat-sidebar${sidebarOpen ? ' open' : ''}`} aria-label="Gesprekken en suggesties" inert={narrowScreen && !sidebarOpen}>
          <button type="button" className="new-chat-btn" onClick={nieuwGesprek}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 14, height: 14 }}>
              <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            Nieuw gesprek
          </button>
          {/* Op een telefoon staat de modelkeuze hier, niet in het invoerkader (#596). */}
          {narrowScreen && geavanceerd && models.length > 0 && (
            <div className="sidebar-model">
              <h2 className="sidebar-section-title">Model</h2>
              <ModelPicker models={models} value={selectedModel} onChange={handleModelChange} />
            </div>
          )}
          <div style={{ marginTop: 20 }}>
            <h2 className="sidebar-section-title" style={{ marginBottom: 10 }}>Voorbeeldvragen</h2>
            {/* Wat als kaart in het midden staat, niet nog eens hier: geen vraag twee keer in beeld (#1583). */}
            <SuggestedQuestions onSend={verstuur} busy={busy} instelling={settings.instelling} sector={sector} bronnen={bronnen} zonder={startkaarten.map(k => k.vraag)} />
            {/* Alleen in de lege chat, en op een telefoon niet hier maar in het welkomstblok: nooit twee keer (#1324). De
                regel naar de veelgestelde vragen (#1697) staat er steeds direct onder, ook zonder Prompt Library-adres. */}
            {!narrowScreen && !hasMessages && <><PromptLibraryTip baseUrl={promptLibraryBaseUrl} /><HulpTip /></>}
          </div>
          <ConversationHistory
            history={conversationHistory}
            hasMore={hasMoreHistory}
            loadingMore={loadingMoreHistory}
            openingId={openingId}
            onLoadMore={handleLoadMoreHistory}
            onLoad={laadGesprek}
            onDelete={handleDeleteConversation}
            onRename={handleRenameConversation}
            search={historySearch}
            activeId={conversationId}
            laadFout={gesprekkenFout}
            onOpnieuw={opnieuwGesprekken}
          />
        </aside>

        {/* Main */}
        <div className="chat-main">
          <h1 className="sr-only" tabIndex={-1}>Chat</h1>
          {/* Op een telefoon staan de knoppen van de chat in de navbar, geen tweede balk eronder (#596). */}
          <ChatNavActies
            sidebarOpen={sidebarOpen}
            onToggleSidebar={() => setSidebarOpen(o => !o)}
            exportMessages={hasMessages ? displayMessages : null}
            feedback={feedbackEnabled}
            aanbieder={models.find(m => m.id === actiefModel)?.provider}
            verbruik={verbruik}
            vragenInGesprek={userTurnCount}
            maxVragen={maxChatTurns}
          />

          {/* Alleen antwoorden uit deze sessie (`messages`): een geopend of bij het laden teruggezet gesprek las anders zijn
              laatste antwoord voor alsof het net binnenkwam (#1530). Daarvoor één korte zin, tot er een vraag bij komt.
              Tijdens een antwoord een korte voortgangszin, rustig herhaald (#1654). */}
          <div className="sr-only" aria-live="polite">
            {busy ? voortgangsmelding : lastAnswerText(messages) || (geopendGesprek && !messages.length ? `Gesprek geopend: ${geopendGesprek}` : '')}
          </div>
          <div className="chat-messages" id={GESPREK_ID} ref={messagesContainerRef} role="region" aria-label="Gesprek" tabIndex={-1}>
            {!hasMessages && (
              <WelcomeScreen instelling={settings.instelling} functie={settings.functie}>
                {/* The conversation this browser opened last (#603), only if it is one of this account. */}
                {gaVerder && (
                  <button type="button" className="ga-verder-chip" onClick={() => laadGesprek(gaVerder)} disabled={!!openingId}>
                    Ga verder met <span className="ga-verder-titel">{gaVerder.title}</span>
                  </button>
                )}
                {startkaarten.length > 0 && (
                  <>
                    <Startkaarten kaarten={startkaarten} onSend={verstuur} busy={busy} instelling={settings.instelling} />
                    {/* Op 1024 px is de zijbalk een lade: de verwijzing staat dan hier, zoals op een telefoon (#1324). */}
                    {narrowScreen && <><PromptLibraryTip baseUrl={promptLibraryBaseUrl} /><HulpTip /></>}
                  </>
                )}
                {/* On phones and tablets the sidebar is a drawer; without this, nobody finds the suggestions. */}
                {narrowScreen && startkaarten.length === 0 && (
                  <div className="chat-welcome-suggestions">
                    <SuggestedQuestions onSend={verstuur} busy={busy} instelling={settings.instelling} sector={sector} bronnen={bronnen} />
                    <PromptLibraryTip baseUrl={promptLibraryBaseUrl} />
                    <HulpTip />
                  </div>
                )}
              </WelcomeScreen>
            )}
            {restoredMessages.length > 0 && messages.length === 0 && (
              <div className="restored-banner">
                {hasOpenClarification(restoredMessages)
                  ? 'Ingeladen gesprek — kies een optie of stel een nieuwe vraag om door te gaan'
                  : 'Ingeladen gesprek — stel een nieuwe vraag om door te gaan'}
              </div>
            )}
            {/* Kort, en als status: wie het gesprek bij binnenkomst ziet veranderen of verouderd ziet, weet waarom (#1692). */}
            {serverStand && conversationId === initialChat.id && messages.length === 0 && (
              <p className="restored-banner" role="status">
                {serverStand === 'verouderd'
                  ? <><span>Mogelijk niet de nieuwste versie</span>: de server was niet bereikbaar om dit gesprek te vergelijken.</>
                  : 'Bijgewerkt met de nieuwste versie van de server.'}
              </p>
            )}
            {rijen.map(({ msg, index: i, figures, laatsteId }) => (
              <Message
                key={msg.id} msg={msg} figures={figures} verbinding={connected} gesprekId={conversationId}
                vraag={msg.role === 'assistant' ? questionBefore(displayMessages, i)?.content ?? null : null}
                vraagNummer={vraagNummers[i] || null}
                onClarification={verstuurKeuze} onSend={verstuur} busy={busy}
                onVervolgvraag={i === vervolgIndex && !atContextLimit ? prefillComposer : null}
                onAanpassen={reportBusy || atContextLimit ? null : pasVraagAan}
                onEigenGetal={sendEigenGetal}
                eigenGetal={msg.hoofdgetal ? eigenGetalStatus(msg.hoofdgetal.id, hoofdgetalIds, hoofdgetallenBekend) : null}
                clarification={msg.clarification ? clarificationAnswer(displayMessages, i) : null}
                onAndersFormuleren={msg.clarification && !atContextLimit ? andersFormulerenVoor(i) : null}
                formulier={msg.formulier ? formulierStatus(displayMessages, i, openFormulierId) : null}
                onFormulier={msg.formulier ? antwoorden => verstuurFormulier(msg, antwoorden) : null}
                planStatus={msg.plan ? planStatus(displayMessages, i, openPlanId) : null}
                onPlanBevestig={msg.plan ? () => verstuurPlan(msg) : null}
                onPlanAanpassen={msg.plan ? () => pasPlanAan(msg) : null}
                settings={settings} modelLabel={modelLabels[laatsteId] ?? modelLabels[msg.id]}
                settled={roundSettled(displayMessages, i, busy)}
                herhaal={msg.role === 'assistant' && offersHerhaalAt(displayMessages, i) ? herhaalVoor(i) : null}
                retry={offersRetryAt(displayMessages, i) ? {
                  question: questionBefore(displayMessages, i),
                  // Zonder Geavanceerd geen "Opnieuw met <ander model>" (#1269): de server zou het niet laten gelden.
                  models: geavanceerd ? models : [], selectedModel: actiefModel, onRetry: handleRetry,
                  modelafhankelijk: msg.modelafhankelijk !== false,
                  // Een geweigerd rapport opnieuw (#515), alleen als er nu een rapport kan komen.
                  herstel: msg.herstel, onRapport: reportState === 'ready' ? handleMakeRapport : null,
                  reportBusy,
                  // Boven de berichtlimiet pas na de wachttijd (#1670).
                  wachtTot: msg.wachtTot ?? null,
                } : null}
              />
            ))}
            {thinking && (
              <div className="message assistant">
                <div className="message-avatar" aria-hidden="true">AI</div>
                <div className="message-body">
                  <div className="message-bubble message-bubble-assistant">
                    <div className="ai-thinking">
                      <div className="ai-thinking-dots"><span /><span /><span /></div>
                      <span className="ai-thinking-label">AI denkt na...</span>
                    </div>
                  </div>
                </div>
              </div>
            )}
            {narrowScreen && hasMessages && !busy && rapportKnop && (
              <div className="chat-rapport-rij">{rapportKnop}</div>
            )}
            <div ref={messagesEndRef} />
            {/* Only a filled chat needs it; on the welcome screen it covered a suggestion (#592). */}
            {hasMessages && <ScrollToBottom sentinelRef={messagesEndRef} scrollContainerRef={messagesContainerRef} />}
          </div>

          <div className="chat-input-area">
            {/* Het tokenbudget (#1463): vanaf 80% een waarschuwing, op 100% de melding van de server. */}
            <VerbruikMelding verbruik={verbruik} />
            {atContextLimit && (
              <div className="context-limit-banner context-limit-banner--full">
                Chat is vol ({maxChatTurns} vragen). Begin een nieuw gesprek om door te gaan.
              </div>
            )}
            {!atContextLimit && nearContextLimit && (
              <div className="context-limit-banner context-limit-banner--warn">
                Chat raakt vol ({userTurnCount}/{maxChatTurns} vragen). Overweeg een nieuw gesprek te starten.
              </div>
            )}
            {/* Eén vaste statusrij (#594): tijdens een antwoord de voortgang, daarna de acties, op dezelfde
                hoogte. Onder de berichten zakte de voortgang bij elke stap mee met de redeneerkaart, en de
                acties die na het antwoord terugkwamen duwden het invoerveld 50 px omhoog, net toen je begon te
                lezen. De acties staan op één compacte rij (#527). */}
            {hasMessages && (
              <div className="chat-statusrij">
                {busy ? (
                  <RunProgress busy={busy} steps={countRunSteps(messages)} stepLabel={currentRunStep(messages)} heavy={heavyRun(messages)} slow={slow} />
                ) : !narrowScreen && (
                  <div className="chat-actions">
                    <ConversationExport messages={displayMessages} />
                    {rapportKnop}
                  </div>
                )}
              </div>
            )}
            {gesprekNietBewaard?.id === conversationId && (
              <GesprekNietBewaard status={gesprekNietBewaard.status} onOpnieuw={saveConversation} />
            )}
            {rapportNietBewaard && (
              <RapportNietBewaard workbook={rapportNietBewaard.workbook} status={rapportNietBewaard.status}
                onOpnieuw={bewaarRapportOpnieuw} />
            )}
            {/* Outside the button's conditions: whatever the chat does, the wait and its way out stay until the report ends (#417). */}
            <ReportProgress busy={reportBusy} progress={reportProgress} slow={reportSlow} onCancel={cancelReport} />
            {/* Geen recept om de data uit te herladen: dan is de laatste datavraag opnieuw stellen de enige
                weg, met één klik in plaats van zelf een vraag verzinnen (#551). */}
            {hasMessages && !busy && reportState === 'needs_reload' && (
              <p className="report-reload-hint">
                De data van dit gesprek is niet meer geladen. Stel een vraag om haar opnieuw te laden, dan kun je een rapport maken.
                {lastDataQuestion(restoredMessages) && (
                  <button type="button" className="message-continue" disabled={reportBusy}
                    onClick={() => verstuur(lastDataQuestion(restoredMessages))}>
                    Stel de laatste vraag opnieuw
                  </button>
                )}
              </p>
            )}
            <Composer
              compact={narrowScreen}
              hasMessages={hasMessages}
              connected={connected}
              opgegeven={opgegeven}
              bijwerken={bijwerken}
              onVerbindOpnieuw={verbindOpnieuw}
              busy={busy}
              stopping={stopping}
              resetting={resetting}
              reportBusy={reportBusy}
              atContextLimit={atContextLimit}
              models={models}
              selectedModel={selectedModel}
              onModelChange={handleModelChange}
              onStop={stop}
              onSubmit={send}
              max={maxMessageChars}
              rejectedDraft={rejectedDraft}
              clearRejectedDraft={clearRejectedDraft}
              prefill={prefill}
              clearPrefill={clearPrefill}
              refusal={refusal}
              clearRefusal={clearRefusal}
              verbruik={verbruik}
              vragenInGesprek={userTurnCount}
              maxVragen={maxChatTurns}
              gesprekId={conversationId}
              sector={sector}
              instelling={settings.instelling}
            />
            {!narrowScreen && <p className="chat-disclaimer">openEDUdata+ gebruikt <button type="button" className="disclaimer-link" onClick={() => setShowSources(true)}>{onderwijsdata(bronnenLijst)}</button>. Controleer altijd de bronnen bij beleidsbeslissingen. {PERSOONSGEGEVENS_WAARSCHUWING} <PrivacyLink className="disclaimer-link" /> · <HulpLink />{feedbackEnabled && <> · <FeedbackLink className="disclaimer-link" /></>}</p>}
          </div>
        </div>
      </div>

      {showSources && <DataSourcesModal onClose={() => setShowSources(false)} />}

      {pendingDelete && (
        <ConfirmModal
          message={GESPREK_VERWIJDEREN}
          onConfirm={confirmDeleteConversation}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </>
  )
}

function WelcomeScreen({ instelling, functie, children }) {
  const bronnenLijst = useBronnenLijst()
  const greeting = instelling
    ? `Wat wil je weten over ${instelling}?`
    : 'Stel je vraag aan openEDUdata+'
  return (
    <div className="chat-welcome">
      <div className="chat-welcome-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 2L2 7l10 5 10-5-10-5z" /><path d="M2 17l10 5 10-5" /><path d="M2 12l10 5 10-5" />
        </svg>
      </div>
      <h2>{greeting}</h2>
      <p>{welkomstSub(functie, bronnenLijst)}</p>
      {/* AI Act art. 50 lid 1: vóór de eerste vraag, ook op een telefoon (daar staat .chat-disclaimer niet). */}
      <p className="ai-melding" role="note"><span className="ai-melding-teken" aria-hidden="true">AI</span>{AI_MELDING}</p>
      {children}
    </div>
  )
}

// Onder de startvragen (#1324): wie niet weet wat te vragen, vindt de sjablonen voor deze app in de Prompt Library.
// Zonder adres (PROMPT_LIBRARY_BASE_URL leeg) geen regel.
export function PromptLibraryTip({ baseUrl }) {
  const href = promptLibrarySjablonen(baseUrl)
  if (!href) return null
  const tekst = 'Bekijk de sjablonen in de Prompt Library'
  return (
    <p className="prompt-library-tip">
      Weet je niet welke vraag je moet stellen?{' '}
      <a className="prompt-library-link" href={href} target="_blank" rel="noopener noreferrer" aria-label={`${tekst} ${NIEUW_TABBLAD}`}>
        {/* Het pijltje breekt niet los van de laatste woorden af naar een eigen regel. */}
        Bekijk de sjablonen in de <span className="extern-woord">Prompt Library<svg className="extern-icoon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
          <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" /><polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
        </svg></span>
      </a>.
    </p>
  )
}

function chatSettings(model, instelling, functie) {
  const s = { model: model || undefined }
  if (instelling) s.instelling = instelling
  if (functie) s.functie = functie
  return s
}

// De gebruikersvraag waar het bericht op index i een antwoord op is.
function questionBefore(messages, i) {
  for (let j = i - 1; j >= 0; j--) {
    if (messages[j].role === 'user') return messages[j]
  }
  return null
}

// Een rapport is een eigen kopie van het gesprek en blijft staan als het gesprek weg is (#513, besluit:
// informeren, niet meeverwijderen); wie dat niet wil, verwijdert het los op de rapportenpagina.
const GESPREK_VERWIJDEREN = 'Weet je zeker dat je dit gesprek wilt verwijderen? Een rapport dat je van dit gesprek ' +
  'hebt gemaakt, blijft bewaard; dat verwijder je los via Rapporten.'

function GesprekIcoon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 12, height: 12, flexShrink: 0, opacity: .45 }}>
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  )
}

// De lijst is één Tab-stop (#1533, roving tabindex): met 20 gesprekken waren het er 60 (gesprek, Hernoem, Verwijder).
// Pijl omhoog/omlaag en Home/End kiezen het gesprek, pijl rechts/links loopt langs zijn actieknoppen. De stop is het
// gesprek waar de focus het laatst stond, anders het open gesprek (`activeId`), anders het eerste.
const LIJSTTOETSEN_ID = 'gesprekkenlijst-toetsen'

export function ConversationHistory({ history, hasMore = false, loadingMore = false, openingId = null, onLoadMore, onLoad, onDelete, onRename, search = null, activeId = null, laadFout = false, onOpnieuw }) {
  const [editingId, setEditingId] = useState(null)
  const [editDraft, setEditDraft] = useState('')
  const [stopId, setStopId] = useState(null)
  const titleInputRef = useRef(null)
  const focusNa = useFocusNaRender()

  if (history.length === 0 && !laadFout) return null

  const startEditing = (conv, e) => {
    e.stopPropagation()
    setEditDraft(conv.title)
    setEditingId(conv.id)
    setTimeout(() => titleInputRef.current?.focus(), 0)
  }

  // Back on the conversation's button when the field goes, not on <body> (#776).
  const stopEditing = (id) => {
    setEditingId(null)
    focusNa(gespreksKnop(id))
  }

  const saveEdit = (id) => {
    const trimmed = editDraft.trim()
    if (trimmed && trimmed !== history.find(c => c.id === id)?.title) {
      onRename(id, trimmed)
    }
    stopEditing(id)
  }

  // While there is a query, the hits replace the list (#124); they come from the server in one page.
  const searchActive = !!search?.query.trim()
  const shown = searchActive ? (search.results ?? []) : history
  let searchNote = null
  if (searchActive && search.error) searchNote = 'Zoeken lukt nu niet. Probeer het zo opnieuw.'
  else if (searchActive && search.searching && !search.results) searchNote = 'Zoeken…'
  else if (searchActive && !shown.length) searchNote = 'Geen gesprekken gevonden'
  else if (searchActive && search.full) searchNote = `De ${SEARCH_LIMIT} nieuwste treffers staan hier. Maak je zoekterm preciezer om oudere te vinden.`

  const inLijst = id => id != null && shown.some(c => String(c.id) === String(id))
  const stop = String([stopId, activeId].find(inLijst) ?? shown[0]?.id)

  // Een toets op een gesprek of zijn actieknop (alleen die knoppen luisteren; het hernoemveld houdt zijn eigen toetsen).
  const opToets = (e) => {
    const rij = e.currentTarget.closest('.history-item-row')
    const knoppen = [...e.currentTarget.closest('.history-list').querySelectorAll(GESPREKSKNOP)]
    const rijKnoppen = [...rij.querySelectorAll('button')]
    const hier = rijKnoppen.indexOf(e.currentTarget)
    const i = knoppen.indexOf(rij.querySelector(GESPREKSKNOP))
    const doel = {
      ArrowDown: knoppen[Math.min(i + 1, knoppen.length - 1)],
      ArrowUp: knoppen[Math.max(i - 1, 0)],
      Home: knoppen[0],
      End: knoppen[knoppen.length - 1],
      ArrowRight: rijKnoppen[Math.min(hier + 1, rijKnoppen.length - 1)],
      ArrowLeft: rijKnoppen[Math.max(hier - 1, 0)],
    }[e.key]
    if (!doel || i < 0) return
    e.preventDefault()
    doel.focus()
  }

  return (
    <div style={{ marginTop: 24 }}>
      <h2 className="sidebar-section-title" style={{ marginBottom: 10 }}>Eerdere gesprekken</h2>
      {laadFout && (
        <div className="history-laadfout" role="alert">
          De gesprekken laden nu niet.
          <button type="button" className="wb-gallery-notice-actie" onClick={onOpnieuw}>Opnieuw proberen</button>
        </div>
      )}
      {search && (
        <input
          type="search"
          className="history-search"
          placeholder="Zoek in gesprekken"
          aria-label="Zoek in gesprekken"
          maxLength={SEARCH_MAX_CHARS}
          value={search.query}
          onChange={e => search.setQuery(e.target.value)}
        />
      )}
      {searchNote && <p className="history-search-note" role="status">{searchNote}</p>}
      {/* Alleen als beschrijving van de gesprekken (aria-describedby), niet als losse tekst in de leesvolgorde. */}
      <p id={LIJSTTOETSEN_ID} hidden>
        Kies een gesprek met pijl omhoog en omlaag; met pijl rechts hernoem of verwijder je het.
      </p>
      <div className="history-list">
        {shown.map(conv => (
          <div key={conv.id} className="history-item">
            <div className="history-item-row" onFocus={() => setStopId(conv.id)}>
              {editingId === conv.id ? (
                // While renaming the row is no button: an input inside a <button> is invalid HTML, and browsers
                // handle its focus and keys differently (#779).
                <div className="history-btn history-btn-bewerken">
                  <GesprekIcoon />
                  <div className="history-btn-content">
                    <input
                      ref={titleInputRef}
                      className="title-edit-input"
                      aria-label={`Nieuwe naam voor gesprek ${conv.title}`}
                      value={editDraft}
                      onChange={e => setEditDraft(e.target.value)}
                      onBlur={() => saveEdit(conv.id)}
                      onKeyDown={e => {
                        if (e.key === 'Enter') saveEdit(conv.id)
                        if (e.key === 'Escape') stopEditing(conv.id)
                      }}
                    />
                    <span className="history-btn-date">{relatieveDatum(conv.timestamp)}</span>
                  </div>
                </div>
              ) : (
                <button type="button"
                  className="history-btn"
                  data-conv-id={conv.id}
                  tabIndex={String(conv.id) === stop ? 0 : -1}
                  aria-describedby={LIJSTTOETSEN_ID}
                  aria-keyshortcuts="ArrowUp ArrowDown Home End ArrowRight"
                  onKeyDown={opToets}
                  onClick={() => onLoad(conv)}
                  disabled={openingId !== null}
                  aria-busy={openingId === conv.id}
                >
                  <GesprekIcoon />
                  <div className="history-btn-content">
                    <span className="history-btn-title" title={conv.title}>{conv.title}</span>
                    <span className="history-btn-date">{openingId === conv.id ? 'Openen…' : relatieveDatum(conv.timestamp)}</span>
                  </div>
                </button>
              )}
              <div className="history-item-actions">
                <button type="button"
                  className="history-action-icon"
                  title="Hernoemen"
                  aria-label={`Hernoem gesprek ${conv.title}`}
                  tabIndex={-1}
                  onKeyDown={opToets}
                  onClick={e => startEditing(conv, e)}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
                  </svg>
                </button>
                <button type="button"
                  className="history-action-icon history-action-icon-delete"
                  title="Verwijderen"
                  aria-label={`Verwijder gesprek ${conv.title}`}
                  tabIndex={-1}
                  onKeyDown={opToets}
                  onClick={e => { e.stopPropagation(); onDelete(conv.id) }}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14H6L5 6" /><path d="M10 11v6" /><path d="M14 11v6" /><path d="M9 6V4h6v2" />
                  </svg>
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
      {hasMore && !searchActive && (
        <button type="button" className="history-more-btn" onClick={onLoadMore} disabled={loadingMore}>
          {loadingMore ? 'Laden…' : 'Meer laden'}
        </button>
      )}
    </div>
  )
}

export function SuggestedQuestions({ onSend, busy, instelling, sector = null, bronnen = {}, zonder = GEEN_KAARTEN }) {
  // Without an institution only the general questions: "onze instelling" ended in a scope refusal (CH-42).
  // `bronnen` from /api/config: a question about the finances or WOPI only where that source answers (#956).
  // `zonder`: de vragen die als kaart in het midden staan (#1583); een categorie die dan leeg is, valt weg.
  return suggestionsFor(sector, { profiel: Boolean(instelling?.trim()), bronnen })
    .map(cat => ({ ...cat, questions: cat.questions.filter(q => !zonder.includes(q)) }))
    .filter(cat => cat.questions.length > 0)
    .map(cat => (
      <SuggestedCategory key={cat.category} category={cat.category} questions={cat.questions} onSend={onSend} busy={busy} instelling={instelling} />
    ))
}

// De voorbeeldvragen als kaarten in een lege chat op desktop (#1583, #1690): per kaart de categorie als klein label
// boven de vraag. Een klik doet wat een vraag in de zijbalk doet: hij verstuurt de vraag, met de naam van de instelling.
function Startkaarten({ kaarten, onSend, busy, instelling }) {
  return (
    <div className="startkaarten" role="group" aria-label="Voorbeeldvragen">
      {kaarten.map(({ category, vraag }) => {
        const label = personalizeQuestion(vraag, instelling)
        return (
          <button type="button" key={vraag} className="startkaart" onClick={() => !busy && onSend(label)}>
            <span className="startkaart-categorie">{category}</span>
            <span className="startkaart-vraag">{label}</span>
          </button>
        )
      })}
    </div>
  )
}

function SuggestedCategory({ category, questions, onSend, busy, instelling }) {
  const [open, setOpen] = useState(false)
  // #1655: de knop zegt of de lijst open is en welke lijst hij opent.
  const lijstId = useId()
  return (
    <div className="suggested-category">
      <button type="button" className="suggested-category-btn" aria-expanded={open} aria-controls={lijstId} onClick={() => setOpen(o => !o)}>
        <span>{category}</span>
        <svg className={`suggested-category-chevron${open ? ' open' : ''}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>
      {open && (
        <div className="suggested-list" id={lijstId}>
          {questions.map(q => {
            const label = personalizeQuestion(q, instelling)
            return <button type="button" key={q} className="suggested-btn" onClick={() => !busy && onSend(label)}>{label}</button>
          })}
        </div>
      )}
    </div>
  )
}
