import { useId } from 'react'
import { VraagNummer } from '../tabelNaam'
import { useMediaQuery, NARROW_SCREEN } from '../hooks/useMediaQuery'
import DataExport from './DataExport'
import VasteMaat from './VasteMaat'
import AnswerBlocks from './AnswerBlocks'
import IngetrokkenVersies from './IngetrokkenVersies'
import { hasExport } from '../dataExport'
import CopyButton from './CopyButton'
import ErrorRetry from './ErrorRetry'
import ClarificationButtons from './ClarificationButtons'
import PlanKaart from './PlanKaart'
import VerduidelijkingsFormulier from './VerduidelijkingsFormulier'
import EigenGetal from './EigenGetal'
import HerhaalAnalyse from './HerhaalAnalyse'
import { answerBlocks, kopieerTekst } from '../answerBlocks'
import { actualiteitRegels, voorbehoudRegels } from '../voorbehoud'
import ControleRegel from './ControleRegel'
import { AFGEBROKEN_GETALLEN, heeftVerborgenGetallen, nietGecontroleerd, zonderStaart, zoalsGetoond } from '../getalWacht'
import { vervolgvragenTekst } from '../vervolgvragen'
import { ReasoningPanel, TellingDetails, MessageContent, isAwaitingFirstToken, wachtVan } from './MessageContent'
import { PlotlyFigure } from './PlotlyFigure'
import { WEGGEGAAN } from '../weggegaan'
import { AFGEBROKEN, GESTOPT, LEEG } from '../statusregel'
import { useGeavanceerd } from '../geavanceerd'
import { citeerbaar, citeerTekst } from '../citeerregel'
import { useAppVersie } from '../hooks/useAppVersie'

// Aanhalingstekens: het icoon van "Citeer" (#1245), in de lijnstijl van het kopieericoon.
const CITEER_ICOON = (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 21c3 0 7-1 7-8V5c0-1.25-.76-2-2-2H4c-1.25 0-2 .75-2 1.97V11c0 1.25.75 2 2 2 1 0 1 0 1 1v1c0 1-1 2-2 2s-1 .01-1 1.03V20c0 1 0 1 1 1z" />
    <path d="M15 21c3 0 7-1 7-8V5c0-1.25-.76-2-2-2h-4c-1.25 0-2 .75-2 1.97V11c0 1.25.75 2 2 2h.75c0 2.25.25 4-2.75 4v3c0 1 0 1 1 1z" />
  </svg>
)

// "Citeer" naast de kopieerknop (#1245): kopieert de bronvermelding in twee lagen (citeerregel.js), met dezelfde
// terugval als de kopieerknop zonder klembord. De versie komt uit het manifest; alleen zonder vraagt de knop /version.
function CiteerKnop({ msg }) {
  const versie = useAppVersie(!msg.manifest?.app)
  return <CopyButton text={citeerTekst(msg, { versie })} className="copy-btn-message copy-btn-citeer" label="Citeer" icon={CITEER_ICOON} />
}

// De bubbel van één bericht: vraag, antwoord, grafieken, verduidelijking en de knoppen eronder. Uit ChatPage.jsx
// gehaald (#696); ChatPage exporteert Message opnieuw, zodat bestaande imports blijven werken.

function userInitials(settings) {
  if (settings.instelling) {
    const words = settings.instelling.trim().split(/\s+/)
    return words.length >= 2
      ? (words[0][0] + words[1][0]).toUpperCase()
      : words[0].slice(0, 2).toUpperCase()
  }
  if (settings.functie) return settings.functie.slice(0, 2).toUpperCase()
  return '?'
}

// Questions to click under a message. The "Verken …" starters send one at once (onPick = send); a
// follow-up question goes into the input box (#364). `label` names the group; with `kop` it also
// stands above the buttons.
// `invullen` (#1691): de knop zet de vraag in het invoerveld en verstuurt niet. Hij heeft een eigen vorm, met een
// pijl naar het invoerveld, en een naam die dat zegt; de vraag zelf blijft de zichtbare tekst (WCAG 2.5.3).
const NAAR_INVOER = (
  <svg className="vervolg-btn-icoon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <path d="M12 4v13" /><polyline points="6 11 12 17 18 11" /><path d="M5 21h14" />
  </svg>
)

function QuestionButtons({ questions, onPick, busy, label, kop = false, invullen = false }) {
  const kopId = useId()
  if (!questions?.length) return null
  const naam = kop ? { 'aria-labelledby': kopId } : { 'aria-label': label }
  return (
    <div className="clarification-btns question-buttons" role="group" {...naam}>
      {kop && <div id={kopId} className="question-buttons-kop">{label}</div>}
      {questions.map(q => (
        invullen ? (
          <button type="button" key={q} className="suggested-btn vervolg-btn" aria-label={`Zet in het invoerveld: ${q}`} onClick={() => !busy && onPick(q)}>
            {NAAR_INVOER}{q}
          </button>
        ) : (
          <button type="button" key={q} className="suggested-btn" onClick={() => !busy && onPick(q)}>{q}</button>
        )
      ))}
    </div>
  )
}

const AVATAR = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 2L2 7l10 5 10-5-10-5z" /><path d="M2 17l10 5 10-5" /><path d="M2 12l10 5 10-5" />
  </svg>
)

function hasAssistantContent(msg) {
  return !!(
    msg.content ||
    msg.figures?.length ||
    msg.clarification ||
    msg.formulier ||
    msg.starterQuestions ||
    msg.stopped ||
    msg.interrupted ||
    msg.empty
  )
}

// De kopieerknop kopieert wat in beeld staat: zolang de getallen op de controle wachten, met "…" (#1254).
function kopieVan(msg) {
  const wacht = wachtVan(msg)
  if (wacht === undefined) return kopieerTekst(msg)
  const content = msg.done ? msg.content : zonderStaart(msg.content, wacht)
  return zoalsGetoond(kopieerTekst({ ...msg, content }), wacht)
}

// onVervolgvraag: only the last answer gets it; its follow-up questions then show while nothing runs (#364).
// onAndersFormuleren: a clarification card whose question is known gets it, also while something runs (#494); the
// clarification form (msg.formulier) does not (#1312).
// figures: de grafieken in deze bubbel; zonder opgave die van het bericht zelf (#610, figuurGroep.js).
// verbinding: of de chat nu verbonden is; een afgebroken antwoord zegt dan dat opnieuw proberen kan (#617).
// vraag: de vraag vóór dit antwoord: voor de naam van het bewijsbestand, met de regel van de export (#1244), en de naam
// van een verduidelijkingsformulier (#1384).
// onEigenGetal: (id, getal) => verstuurd?; onder een antwoord met één hoofdgetal de knop "Wijkt af van je eigen cijfer?" (#1258).
// eigenGetal: of die knop werkt ('open', 'wacht' of 'weg'; eigenGetalStatus in eigenGetal.js, #1276). Bij 'weg' stelt
// "Vraag opnieuw stellen" de vraag opnieuw (herhaal).
// planStatus, onPlanBevestig, onPlanAanpassen: de plankaart (#1268), zie planState.js.
// gesprekId: het gesprek van dit antwoord; daarmee vraagt "Herhaal deze analyse" de server om de tabellen (#1240).
// formulier, onFormulier: het verduidelijkingsformulier (#1306): { status, antwoord, wijzigbaar } uit formulierStatus
// (formulierState.js) en (antwoorden) => verstuurd?.
// vraagNummer: het hoeveelste vraag dit antwoord beantwoordt; een tabel erin noemt het in zijn naam (#1534).
// onAanpassen: (tekst) => void; "Pas vraag aan" naast "Opnieuw sturen" zet de vraag in het invoerveld (#1584). Null
// tijdens een rapport of in een vol gesprek: dan staat de knop uit, zoals tijdens een antwoord (busy).
// Elke beurt heeft een kop voor een schermlezer, "Jouw vraag" of "Antwoord", en de avatar is versiering (#1528).
export function Message({ msg, gesprekId = null, vraag = null, figures = null, verbinding = false, onClarification, onSend, busy, settled = true, settings = {}, retry = null, herhaal = null, modelLabel = null, clarification = null, onVervolgvraag = null, onAndersFormuleren = null, onEigenGetal = null, eigenGetal = 'open', planStatus = null, onPlanBevestig = null, onPlanAanpassen = null, formulier = null, onFormulier = null, vraagNummer = null, onAanpassen = null }) {
  const smal = useMediaQuery(NARROW_SCREEN)
  const geavanceerd = useGeavanceerd()
  // Het antwoord op een formulier (#1306) staat ingeklapt in het formulier zelf, niet als losse bubbel; in de
  // berichtenlijst (geschiedenis, export, opslag) blijft het gewoon staan.
  if (msg.role === 'user' && msg.formulierAntwoord) return null
  if (msg.role === 'user') {
    return (
      <div className="message user">
        <h2 className="sr-only">Jouw vraag</h2>
        <div className="message-avatar" aria-hidden="true">{userInitials(settings)}</div>
        <div className="message-bubble">
          {msg.content && <CopyButton text={msg.content} className="copy-btn-message" />}
          {msg.content}
        </div>
        {/* Altijd aanwezig, tijdens een antwoord verborgen: de knop neemt zijn plek in de rij in, en een knop die pas
            bij het eind van het antwoord komt, verbreedde elke vraag en schoof de bubbel opzij (#661). */}
        <button type="button"
          className="resend-btn"
          title="Opnieuw sturen"
          aria-label="Vraag opnieuw sturen"
          disabled={busy}
          onClick={() => onSend(msg.content)}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 14, height: 14 }}>
            <polyline points="1 4 1 10 7 10" />
            <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10" />
          </svg>
        </button>
        {/* Zoals "Opnieuw sturen" altijd in de rij, uit maar op zijn plek als hij niet kan (#661): bewerken zonder versturen. */}
        <button type="button"
          className="pas-aan-btn"
          title="Pas vraag aan"
          aria-label="Pas vraag aan"
          disabled={busy || !onAanpassen}
          onClick={() => onAanpassen(msg.content)}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 14, height: 14 }}>
            <path d="M12 20h9" />
            <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z" />
          </svg>
        </button>
      </div>
    )
  }

  // De plankaart komt uit code (#1268): geen modellabel, geen kopieerknop, alleen de kaart.
  if (msg.plan) {
    return (
      <div className="message assistant">
        <h2 className="sr-only">Antwoord</h2>
        <div className="message-avatar" aria-hidden="true">{AVATAR}</div>
        <div className="message-bubble message-bubble-assistant message-bubble-plan">
          <PlanKaart plan={msg.plan} status={planStatus || 'verlopen'} onBevestig={onPlanBevestig} onAanpassen={onPlanAanpassen} busy={busy} />
        </div>
      </div>
    )
  }

  // Het verduidelijkingsformulier (#1306): alleen het formulier, de tekstversie van de vragen (voor de geschiedenis)
  // staat niet in de bubbel. Een modellabel alleen als het model de vraag stelde, niet bij een formulier uit code (`vast`).
  if (msg.formulier) {
    return (
      <div className="message assistant">
        <h2 className="sr-only">Antwoord</h2>
        <div className="message-avatar" aria-hidden="true">{AVATAR}</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flex: 1, minWidth: 0 }}>
          <div className="message-bubble message-bubble-assistant message-bubble-formulier">
            <VerduidelijkingsFormulier formulier={msg.formulier} {...(formulier ?? { status: 'verlopen' })}
              onVerstuur={onFormulier} busy={busy} vraag={vraag} />
          </div>
          {modelLabel && <div className="message-model">Antwoord van {modelLabel}</div>}
        </div>
      </div>
    )
  }

  const awaiting = isAwaitingFirstToken(msg)
  // Een grafiek komt binnen zodra create_plot draait, vóór de eindtekst; in de bubbel staat ze onder de tekst, dus
  // op een telefoon duwde elke gestreamde regel haar omlaag (CLS 0,096, #639). Daar verschijnt ze pas als het
  // antwoord compleet is. Op een breed scherm zijn het weinig regels (0,016), en later tonen kostte er meer (0,054).
  const figuren = !smal || msg.done || !busy ? (figures ?? msg.figures ?? []) : []
  const inhoud = hasAssistantContent(msg) || figuren.length > 0
  // A round with only data steps has no text, but its tables can still be downloaded.
  const exportable = settled && hasExport(msg)
  // A data answer gets its fixed building blocks; any other message renders as before (#416).
  const blocks = answerBlocks(msg, { settled, geavanceerd })
  // Wat met elke export van dit antwoord meegaat (#1257): Uitgangspunt, "Niet meegeteld", "Bron en definitie", "Let op"
  // en de regel "Wat is gecontroleerd".
  const voorbehoud = voorbehoudRegels(msg)
  // Getallen als "…" in een antwoord dat afbrak voor de controle: de regel eronder zegt waarom (#1385, #1618).
  const verborgen = heeftVerborgenGetallen(msg)
  const dataExport = (
    <DataExport tools={msg.tools} citaties={msg.citaties} settled={settled} onHerhaal={herhaal || null} busy={busy}
      voorbehoud={voorbehoud} bewijsVan={msg} vraag={vraag} />
  )
  if (!awaiting && !msg.tools?.length && !msg.vervangen?.length && !inhoud) return null

  return (
    <VraagNummer.Provider value={vraagNummer}>
      <div className="message assistant">
        <h2 className="sr-only">Antwoord</h2>
        <div className="message-avatar" aria-hidden="true">{AVATAR}</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flex: 1, minWidth: 0 }}>
          {/* Getallen die de controle toetst, wachten tot die klaar is (#1254): ook in de tussentekst en een eerdere versie. */}
          <ReasoningPanel tools={msg.tools} tussentekst={msg.tussentekst} isDone={msg.done} heeftTekst={!!msg.content} wacht={wachtVan(msg)}
            afgebroken={nietGecontroleerd(msg)} />
          <IngetrokkenVersies versies={msg.vervangen} eindtekst={msg.content || ''} wacht={wachtVan(msg)} afgebroken={nietGecontroleerd(msg)} />
          {(awaiting || exportable || inhoud) && (
            <div className={`message-bubble message-bubble-assistant${msg.isError ? ' message-bubble-error' : ''}`}>
              {msg.content && <CopyButton text={kopieVan(msg)} className="copy-btn-message" />}
              {settled && msg.content && citeerbaar(msg) && <CiteerKnop msg={msg} />}
              <MessageContent msg={msg} blocks={blocks} />
              {/* Direct onder de tekst (#429): een ingehouden antwoord zegt "Hieronder staat wat er
                  niet klopte", en grafieken met hun knoppen mogen daar niet tussen staan. */}
              {msg.controle?.map(zin => <div key={zin} className="message-controle">Let op: {zin}</div>)}
              {/* Voorlopige cijfers en een verwachte editie die de bron zelf noemt (#1266): één regel elk, uit code. */}
              {msg.done && actualiteitRegels(msg).map(regel => <p key={regel} className="message-actualiteit">{regel}</p>)}
              {/* Code, niet het model, zet dit label (#1242): het komt met message_end, net als de controle. */}
              {msg.done && <VasteMaat waarde={msg.vaste_maat} geavanceerd={geavanceerd} />}
              {/* Vóór de blokken en de vervolgvragen: wat na de grafiek landt, verschuift hem niet (#610). */}
              {figuren.map((fig, i) => (
                <PlotlyFigure key={fig.label || i} figureJson={fig.json} label={fig.label} voorbehoud={voorbehoud} />
              ))}
              {blocks
                ? <AnswerBlocks blocks={blocks} msg={msg} telling={<TellingDetails msg={msg} kop={false} />} dataExport={dataExport} />
                : dataExport}
              {/* Onder elk data-antwoord, ingeklapt (#1260): wat de controle deed, en altijd wat ze niet toetste. */}
              {blocks && <ControleRegel controles={msg.controles} />}
              {/* Achter Geavanceerd (#1269): de CBS-tabellen opnieuw, als tak naast het antwoord (#1240). */}
              {blocks && <HerhaalAnalyse msg={msg} gesprekId={gesprekId} />}
              <ClarificationButtons options={msg.clarification} onSelect={onClarification} busy={busy} answer={clarification} onAndersFormuleren={onAndersFormuleren}
                vraag={typeof msg.content === 'string' ? msg.content : null} />
              <QuestionButtons questions={msg.starterQuestions} onPick={onSend} busy={busy} label="Voorbeeldvragen" />
              {onVervolgvraag && !busy && (
                <QuestionButtons questions={vervolgvragenTekst(msg.vervolgvragen)} onPick={onVervolgvraag} busy={busy} label="Vervolgvragen" kop invullen />
              )}
              {settled && msg.done && (
                <EigenGetal hoofdgetal={msg.hoofdgetal} onVerstuur={onEigenGetal} busy={busy} status={eigenGetal ?? 'open'}
                  onOpnieuw={herhaal} />
              )}
              {/* Gestopt, afgebroken of leeg (#1386): een statusregel, maar stil (aria-live="off"). Voorgelezen wordt hij door de
                  altijd aanwezige live-regio van de chat (ChatPage, lastAnswerText): een regel die met tekst en al verschijnt,
                  lezen niet alle schermlezers voor, en zo klinkt hij niet twee keer. */}
              {msg.stopped && !msg.timeout && !msg.weggegaan && (
                <div className="message-stopped" role="status" aria-live="off">
                  {GESTOPT}
                  {/* De stop kwam vóór de antwoordcontrole: de getallen staan als "…" (#1618). Zoals na een weggevallen
                      verbinding zegt de regel waarom, met de knop die de vraag opnieuw stelt. */}
                  {verborgen && <>{' '}<span className="message-niet-gecontroleerd">{AFGEBROKEN_GETALLEN}</span></>}
                  {verborgen && herhaal && (
                    <>
                      {' '}
                      <button type="button" className="message-continue" onClick={herhaal} disabled={busy}>Probeer opnieuw</button>
                    </>
                  )}
                </div>
              )}
              {/* De gebruiker ging zelf weg tijdens het antwoord (#772): geen "Verbinding verbroken". Wie terugkomt, kan de
                  vraag met één klik opnieuw stellen, zoals na een afgebroken antwoord. */}
              {msg.weggegaan && !msg.isError && (
                <div className="message-stopped" role="status">
                  {WEGGEGAAN}
                  {/* Weg tijdens het antwoord, ook door herladen of het tabblad te sluiten (#1625): de controle zag het niet. */}
                  {verborgen && <>{' '}<span className="message-niet-gecontroleerd">{AFGEBROKEN_GETALLEN}</span></>}
                  {herhaal && (
                    <>
                      {' '}
                      <button type="button" className="message-continue" onClick={herhaal} disabled={busy}>Probeer opnieuw</button>
                    </>
                  )}
                </div>
              )}
              {/* De tijdsgrens stopte de vraag (#775): de reden blijft staan, met de knoppen hieronder. role="status":
                  ook wie wegkeek of een schermlezer gebruikt, hoort waarom. */}
              {msg.timeout && (
                <div className="message-stopped" role="status">
                  {msg.stopreden || 'De vraag is gestopt: de tijd was om.'}
                  {/* Ook de tijdsgrens stopte vóór de controle (#1618); opnieuw proberen staat in de knoppen hieronder. */}
                  {verborgen && <>{' '}<span className="message-niet-gecontroleerd">{AFGEBROKEN_GETALLEN}</span></>}
                </div>
              )}
              {msg.truncated && (
                <div className="message-stopped" role="status" aria-live="off">
                  {AFGEBROKEN}{' '}
                  <button type="button" className="message-continue" onClick={() => onSend('Ga verder waar je gebleven was.')} disabled={busy}>
                    Ga verder
                  </button>
                </div>
              )}
              {msg.interrupted && (
                /* Zodra de verbinding terug is, zegt de regel dat en licht de knop op (#617): wie in de trein weer
                   bereik heeft, hoeft de knop niet zelf te bedenken. Alleen als er een knop is (een ingeladen gesprek
                   zonder vraag ervoor heeft er geen); geen automatische tweede run (die telt mee in de berichtlimiet,
                   #444). aria-live: ook voor een schermlezer een melding, geen tweede knop. De regel begint met wat er
                   met het antwoord gebeurde, niet met het goede nieuws over de verbinding (#810); de knop zegt wat er
                   kan, en beide zinnen zijn even lang, zodat de rij op 390 px niet verspringt. */
                <div className={`message-stopped${verbinding && herhaal ? ' verbinding-terug' : ''}`} role="status" aria-live="polite">
                  {verbinding && herhaal ? 'Antwoord afgebroken — de verbinding is terug' : 'Verbinding verbroken — antwoord onvolledig'}
                  {/* De getallen staan als "…" en komen niet meer: de controle zag dit antwoord nooit (#1385). In dezelfde
                      statusregel, geen tweede live-regio; vóór de knop, die zegt wat er kan. */}
                  {verborgen && <>{' '}<span className="message-niet-gecontroleerd">{AFGEBROKEN_GETALLEN}</span></>}
                  {/* Herstel bij de fout (#547, WCAG 3.3.3): de vraag ervoor opnieuw, zonder ander model. */}
                  {herhaal && (
                    <>
                      {' '}
                      <button type="button" className={`message-continue${verbinding ? ' message-continue--licht' : ''}`} onClick={herhaal} disabled={busy}>
                        Probeer opnieuw
                      </button>
                    </>
                  )}
                </div>
              )}
              {msg.empty && <div className="message-stopped" role="status" aria-live="off">{LEEG}</div>}
              {retry && (
                <ErrorRetry
                  question={retry.question?.content}
                  failedModel={retry.question?.model || retry.selectedModel}
                  models={retry.models}
                  modelafhankelijk={retry.modelafhankelijk}
                  busy={busy || !!retry.reportBusy}
                  onRetry={retry.onRetry}
                  herstel={retry.herstel}
                  onRapport={retry.onRapport}
                />
              )}
            </div>
          )}
          {modelLabel && <div className="message-model">Antwoord van {modelLabel}</div>}
        </div>
      </div>
    </VraagNummer.Provider>
  )
}
