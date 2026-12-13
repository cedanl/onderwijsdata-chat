import { useRef, useEffect, useLayoutEffect, useState, useCallback } from 'react'
import { createPortal } from 'react-dom'
import ChatInputFooter from './ChatInputFooter'
import ConfirmModal from './ConfirmModal'
import SendNotice from './SendNotice'
import { MESSAGE_COUNTER_ID } from './MessageCounter'
import { CHAT_INVOER_ID } from './SkipLink'
import { messageLengthState } from '../messageLength'
import { MAX_TEXTAREA_HEIGHT } from '../constants'
import { persoonsgegevensMelding } from '../persoonsgegevens'
import { refusalReason, sendBlockReason } from '../sendBlockReason'
import { niveau } from '../verbruik'
import { bewaarConcept, leesConcept } from '../conceptOpslag'
import { voorbeeldPlaceholder } from '../suggestions'

const NO_PREFILL = () => {}
const NO_MODELS = []

// Op een telefoon staat de privacyzin niet meer onder het veld (#596); de placeholder draagt hem, zonder
// hoogte te kosten. Hij staat weg zodra je typt, maar de waarschuwing bij een persoonsgegeven (#478) blijft.
export const PLACEHOLDER_COMPACT = 'Stel je vraag, zonder persoonsgegevens'
// Een lege chat op desktop geeft een voorbeeld voor de sector van het profiel (#1690), geen vaste mbo-vraag.
function placeholderTekst(hasMessages, compact, sector, instelling) {
  if (compact) return PLACEHOLDER_COMPACT
  return hasMessages ? 'Stel een vervolgvraag...' : voorbeeldPlaceholder(sector, instelling)
}
// Een vraag die de app in het veld zette (een vervolgvraag, #1691): eronder staat wat je ermee kunt, en een
// schermlezer hoort één keer dat ze er staat.
export const VERVOLG_HINT = 'Pas de vraag aan of druk op Enter'
export const VERVOLG_MELDING = 'De vraag staat in het invoerveld. Pas haar aan of druk op Enter om te versturen.'
const REFUSED = 'refused'
const COMPOSER_EXTRA = '--composer-extra'

// The reason a tap brought up (#585), only while it is still why sending is blocked. A refused question
// (send() said no) keeps a notice: the reason the chat gives by now, or a general one.
// Is het budget op, dan staat de melding daarover al boven het invoerveld en wijst de verstuurknop ernaar: de notice
// zou er precies overheen vallen en de tekst afdekken (#1624), dus die blijft dan leeg.
function noticeText(tap, reason, chat) {
  if (!tap) return ''
  const getoond = tap.key === REFUSED ? refusalReason(chat) : reason?.key === tap.key ? reason : null
  return getoond && getoond.key !== 'budget' ? getoond.text : ''
}

// MAX_TEXTAREA_HEIGHT geldt bij het veld van 16 px; met grotere tekst groeit de grens mee, anders paste er bij 200%
// nog geen twee regels in (#1296).
export function maxHoogte(el) {
  const letter = parseFloat(globalThis.getComputedStyle?.(el)?.fontSize)
  return MAX_TEXTAREA_HEIGHT * Math.max(1, letter > 0 ? letter / 16 : 1)
}

function zetCursorAanEind(el) {
  el.focus()
  el.setSelectionRange(el.value.length, el.value.length)
}

function autoResize(el) {
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, maxHoogte(el)) + 'px'
}

// What the pill sticks out above its slot, on the chat around it.
function reportExtra(slot, wrap) {
  const extra = Math.max(0, wrap.getBoundingClientRect().height - slot.getBoundingClientRect().height)
  slot.closest('.chat-main')?.style.setProperty(COMPOSER_EXTRA, `${extra}px`)
}

// On a phone the pill sits in a slot of one line and grows upwards over the messages (#649), so a long draft or
// clearing the box on send no longer moves the page. What the pill sticks out above its slot goes to the chat as
// --composer-extra: the CSS gives the messages that room at their end, and moves up what sits above the composer.
// A ResizeObserver follows the pill; the returned function reports at once, for a height the composer sets itself
// (the observer came a frame late on send, and the progress pill showed 76 px too high for that frame). Without
// ResizeObserver the pill still grows upwards; only that room is missing.
function useComposerExtra(slotRef, wrapRef, active) {
  const enabled = active && typeof ResizeObserver !== 'undefined'
  useLayoutEffect(() => {
    if (!enabled) return
    const slot = slotRef.current
    const wrap = wrapRef.current
    const observer = new ResizeObserver(() => reportExtra(slot, wrap))
    observer.observe(wrap)
    reportExtra(slot, wrap)
    return () => {
      observer.disconnect()
      slot.closest('.chat-main')?.style.removeProperty(COMPOSER_EXTRA)
    }
  }, [slotRef, wrapRef, enabled])
  return useCallback(() => {
    if (enabled) reportExtra(slotRef.current, wrapRef.current)
  }, [slotRef, wrapRef, enabled])
}

// The draft lives here, not in ChatPage: a keystroke re-renders only the composer, not every message
// (and with it every markdown block and chart) above it.
//
// onSubmit(question) returns whether the question went out; only then is the draft cleared.
// connected, busy, resetting, reportBusy, atContextLimit: what decides, besides the draft, whether a question
// can go out; a tap while one blocks says why (#585).
// opgegeven, onVerbindOpnieuw: the hook stopped reconnecting by itself; the footer says so, with a button (#783).
// bijwerken: the server closed the socket for a rollout (1012, #677); the footer says the app is being updated.
// prefill ({ tekst, vervangt }): a follow-up question the user picked (#364); it replaces the draft and is not sent.
// With `vervangt` ("Pas vraag aan" bij een eigen vraag, #1584) vraagt het veld eerst of een ander concept weg mag.
// gesprekId: het open gesprek; het niet-verstuurde concept staat per gesprek in de browser (#1623, conceptOpslag.js).
// refusal ({}): a question sent from elsewhere ("Opnieuw") was refused; the notice here says why (#585).
// sector, instelling: uit het profiel, voor het voorbeeld in de placeholder van een lege chat (#1690).
export default function Composer({
  hasMessages, connected, opgegeven = null, bijwerken = false, onVerbindOpnieuw, busy, stopping = false, resetting = false, reportBusy = false, atContextLimit = false, models, selectedModel,
  onModelChange, onStop, onSubmit, max, rejectedDraft, clearRejectedDraft, prefill = null, clearPrefill = NO_PREFILL,
  refusal = null, clearRefusal = NO_PREFILL, compact = false, verbruik = null, vragenInGesprek = 0, maxVragen = 0,
  gesprekId = null, sector = null, instelling = '',
}) {
  const [input, setInput] = useState(() => leesConcept(gesprekId))
  // De vraag die de app in het veld zette (#1691). De hint eronder staat zolang die vraag er onveranderd en
  // onverstuurd staat: versturen, Wis of zelf aanpassen haalt hem weg.
  const [ingevuld, setIngevuld] = useState(null)
  // Een ander gesprek open: zijn eigen concept in het veld, of een leeg veld (#1623).
  const [conceptVan, setConceptVan] = useState(gesprekId)
  if (conceptVan !== gesprekId) {
    setConceptVan(gesprekId)
    setInput(leesConcept(gesprekId))
    setIngevuld(null)
  }
  // Bij elke wijziging: één kleine map, en zo is er bij herladen of weggaan niets dat nog moet.
  useEffect(() => { bewaarConcept(gesprekId, input) }, [gesprekId, input])
  // Voor het prefill-effect hieronder: het concept van nu, zonder dat elke toetsaanslag dat effect opnieuw laat lopen.
  const inputRef = useRef(input)
  useEffect(() => { inputRef.current = input })
  // "Pas vraag aan" over een ander concept heen: eerst de vraag of het weg mag (#1584).
  const [teBevestigen, setTeBevestigen] = useState(null)
  // The refused tap: { key } of its reason, a new object per tap (SendNotice restarts its time on it).
  const [tap, setTap] = useState(null)
  const endNotice = useCallback(() => setTap(null), [])
  // The prefill just applied: once the box holds its text, it gets the focus and its height.
  const [applied, setApplied] = useState(null)
  const hint = ingevuld !== null && input === ingevuld
  const textareaRef = useRef(null)
  const slotRef = useRef(null)
  const wrapRef = useRef(null)
  const syncExtra = useComposerExtra(slotRef, wrapRef, compact)

  // The server refused the question because a run was going: the typed text comes back (#145).
  useEffect(() => {
    if (rejectedDraft === null) return
    setInput(current => current || rejectedDraft)
    clearRejectedDraft()
  }, [rejectedDraft, clearRejectedDraft])

  // A picked follow-up question goes into the box for the user to edit or send (#364). "Pas vraag aan" (#1584) vraagt
  // eerst, als er een ander concept staat; een leeg veld of dezelfde vraag niet.
  useEffect(() => {
    if (prefill === null) return
    const concept = inputRef.current.trim()
    if (prefill.vervangt && concept && concept !== prefill.tekst.trim()) setTeBevestigen(prefill)
    else {
      setInput(prefill.tekst)
      setApplied(prefill)
      setIngevuld(prefill.tekst)
    }
    clearPrefill()
  }, [prefill, clearPrefill])

  const vervang = () => {
    setInput(teBevestigen.tekst)
    setApplied(teBevestigen)
    setIngevuld(teBevestigen.tekst)
    setTeBevestigen(null)
  }
  const wis = () => {
    setInput('')
    setIngevuld(null)
    const el = textareaRef.current
    if (el) {
      el.style.height = 'auto'
      el.focus()
    }
    syncExtra()
  }
  const behoudConcept = useCallback(() => setTeBevestigen(null), [])

  // "Opnieuw" under an error goes past the draft; when send() refuses it, the reason shows here too (#585).
  useEffect(() => {
    if (refusal === null) return
    setTap({ key: REFUSED })
    clearRefusal()
  }, [refusal, clearRefusal])

  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!applied || !el) return
    autoResize(el)
    zetCursorAanEind(el)
  }, [applied])
  // Na de bevestiging zet de dialoog bij het sluiten de focus terug op de knop die hem opende; dat gebeurt na de
  // layout-effecten, dus hier daarna nog eens naar het veld.
  useEffect(() => {
    const el = textareaRef.current
    if (applied && el && document.activeElement !== el) zetCursorAanEind(el)
  }, [applied])

  const over = messageLengthState(input, max).over
  // Waarschuwt, blokkeert niet (#478): een 9-cijferige code kan de elfproef toevallig doorstaan.
  const persoonsgegevens = persoonsgegevensMelding(input)
  // Het tokenbudget is op (#1463): versturen kan niet, de melding staat boven het invoerveld.
  const budgetOp = niveau(verbruik) === 'op'
  const chat = { connected, busy, resetting, reporting: reportBusy, atContextLimit, budgetOp }
  const reason = sendBlockReason({ ...chat, text: input, over })
  const notice = noticeText(tap, reason, chat)

  // Its reason lapsed (typing, the connection back, the answer done): the notice is over, also when the reason
  // returns later. The text is already gone in this render; this only ends the tap.
  const lapsed = tap !== null && !notice
  useEffect(() => {
    if (lapsed) setTap(null)
  }, [lapsed])

  const handleSend = () => {
    // A blocked question, also one over the limit (#481), stays in the box; the notice says why.
    if (reason) {
      setTap({ key: reason.key })
      return
    }
    if (!onSubmit(input.trim())) {
      setTap({ key: REFUSED })
      return
    }
    setTap(null)
    setInput('')
    setIngevuld(null)
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    syncExtra()
  }

  const handleKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="chat-input-slot" ref={slotRef}>
      <div className="chat-input-wrap" ref={wrapRef}>
        {persoonsgegevens && (
          <p className="context-limit-banner context-limit-banner--warn" role="status" aria-live="polite">{persoonsgegevens}</p>
        )}
        <textarea
          ref={textareaRef}
          id={CHAT_INVOER_ID}
          className="chat-input"
          aria-label="Chatbericht"
          rows={1}
          placeholder={placeholderTekst(hasMessages, compact, sector, instelling)}
          value={input}
          maxLength={2 * max}
          aria-describedby={MESSAGE_COUNTER_ID}
          onChange={e => { setInput(e.target.value); autoResize(e.target); syncExtra() }}
          onKeyDown={handleKey}
        />
        {/* Geen live regio: de melding hieronder zegt het al één keer, anders klonk hij twee keer. */}
        {hint && (
          <p className="vervolg-hint">
            {VERVOLG_HINT}
            <button type="button" className="vervolg-hint-wis" onClick={wis}>Wis</button>
          </p>
        )}
        {/* Altijd gemount, leeg zonder ingevulde vraag: een regio die met zijn tekst verschijnt, wordt vaak niet
            voorgelezen (#532). */}
        <p className="sr-only vervolg-melding" aria-live="polite">{hint ? VERVOLG_MELDING : ''}</p>
        <SendNotice text={notice} tap={tap} onExpire={endNotice} />
        <ChatInputFooter
          connected={connected}
          opgegeven={opgegeven}
          bijwerken={bijwerken}
          onVerbindOpnieuw={onVerbindOpnieuw}
          busy={busy}
          stopping={stopping}
          models={compact ? NO_MODELS : models}
          selectedModel={selectedModel}
          onModelChange={onModelChange}
          onStop={onStop}
          onSend={handleSend}
          canSend={!reason}
          text={input}
          max={max}
          verbruik={compact ? null : verbruik}
          budgetOp={budgetOp}
          vragenInGesprek={vragenInGesprek}
          maxVragen={maxVragen}
        />
      </div>
      {/* Naar <body>: op een telefoon is het invoerveld een eigen laag (z-index), waar de overlay anders onder zou vallen. */}
      {teBevestigen && createPortal(
        <ConfirmModal
          message="In het invoerveld staat al een vraag die je nog niet verstuurde. Wil je die vervangen door deze vraag?"
          confirmLabel="Vervangen"
          onConfirm={vervang}
          onCancel={behoudConcept}
        />,
        document.body,
      )}
    </div>
  )
}
