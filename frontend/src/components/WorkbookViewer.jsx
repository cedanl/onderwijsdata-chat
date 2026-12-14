import { Suspense, lazy, useState, useCallback, useEffect, useRef } from 'react'
import { fetchFeedbackGiven } from '../api'
import { foutMelding } from '../foutMelding'
import { useReportFrame } from '../hooks/useReportFrame'
import { useMediaQuery, NARROW_SCREEN } from '../hooks/useMediaQuery'
import { updateWorkbook, BUILTIN_MIJN_INSTELLING, BUILTIN_ARBEIDSMARKT, BUILTIN_NATIONAAL, BUILTIN_OPLEIDINGEN } from '../workbooks'
import FeedbackModal from './FeedbackModal'
import { rapportWoord } from '../rapportWoord'
import WorkbookPrint, { ruimPrintframeOp } from './WorkbookPrint'
import RapportExportMenu from './RapportExportMenu'
import RapportNavActies from './RapportNavActies'
import ReportFrameFallback from './ReportFrameFallback'
import DashboardPrintkop from './DashboardPrintkop'
import VoorbeeldMelding from './VoorbeeldMelding'

// De vaste dashboards (Chart.js en alle dashboardcode) laden pas als er een opent: de rapportenroute gebruikt deze
// viewer ook en had ze anders altijd mee (#907).
const dashboard = naam => lazy(() => import('./dashboards').then(m => ({ default: m[naam] })))
const BUILTIN_COMPONENTS = {
  [BUILTIN_MIJN_INSTELLING.id]: dashboard('InlineDashboardMijnInstelling'),
  [BUILTIN_ARBEIDSMARKT.id]: dashboard('InlineDashboardArbeidsmarkt'),
  [BUILTIN_NATIONAAL.id]: dashboard('InlineDashboardNationaal'),
  [BUILTIN_OPLEIDINGEN.id]: dashboard('InlineDashboardOpleidingen'),
}

function DashboardLaadt() {
  return (
    <div className="wb-viewer-loading" role="status" aria-busy="true">
      <span className="spinner" aria-hidden="true" />
      Dashboard wordt geladen…
    </div>
  )
}

// save: the download target, for tests (as in WorkbookDownload). mode: the app's theme choice, which the report
// frame follows (#568). sector: the level (mbo, hbo, wo) of `instelling` when the list knows it, for a dashboard card
// that only exists for one level (#973).
export default function WorkbookViewer({ workbook, instelling, sector = null, gekozenInstelling = '', voorbeeld = false, onKiesInstelling, onBack, onUpdate, backLabel = 'Dashboards', feedbackEnabled = false, save, mode }) {
  const [saveError, setSaveError] = useState(null)
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState('')
  const titleInputRef = useRef(null)
  const [showFeedback, setShowFeedback] = useState(false)
  const [feedbackThanks, setFeedbackThanks] = useState(false)
  const [feedbackGiven, setFeedbackGiven] = useState(false)

  useEffect(() => {
    setFeedbackGiven(false)
    if (!feedbackEnabled) return
    let cancelled = false
    fetchFeedbackGiven()
      .then(ids => { if (!cancelled) setFeedbackGiven(ids.includes(workbook.id)) })
      .catch(() => { /* status is cosmetic; the button still works */ })
    return () => { cancelled = true }
  }, [feedbackEnabled, workbook.id])

  useEffect(() => {
    if (!feedbackThanks) return
    const timer = setTimeout(() => setFeedbackThanks(false), 4000)
    return () => clearTimeout(timer)
  }, [feedbackThanks])

  const handleTitleEdit = useCallback(() => {
    if (workbook.builtin) return
    setTitleDraft(workbook.title)
    setEditingTitle(true)
    setTimeout(() => titleInputRef.current?.focus(), 0)
  }, [workbook])

  // Na Enter of Escape komt de focus terug op de knop waarmee het bewerken begon (#1658).
  const bewerkKnopRef = useRef(null)
  const focusBewerkKnop = useCallback(() => { setTimeout(() => bewerkKnopRef.current?.focus(), 0) }, [])

  const handleTitleSave = useCallback(() => {
    const trimmed = titleDraft.trim()
    if (!trimmed || trimmed === workbook.title) {
      setEditingTitle(false)
      return
    }
    setEditingTitle(false)
    setSaveError(null)
    onUpdate({ ...workbook, title: trimmed })
    updateWorkbook(workbook, { title: trimmed }).catch(err => {
      onUpdate(workbook)
      setSaveError(foutMelding('Titel niet opgeslagen', err))
    })
  }, [workbook, titleDraft, onUpdate])

  const BuiltinDash = BUILTIN_COMPONENTS[workbook.id]
  // Op een telefoon is er geen ruimte voor titel én knoppen naast elkaar (#604): de titel blijft op één
  // regel en Download en feedback verhuizen naar het ⋯-menu in de navbar, net als bij de chat (#596).
  // Desktop houdt feedback inline in de kopbalk; de exportformaten staan achter één knop Downloaden (RapportExportMenu).
  const smal = useMediaQuery(NARROW_SCREEN)
  // A report renders in a sandboxed frame whose content is not in this DOM: until it has loaded the region is
  // busy, a report without content says so instead of showing a blank frame (#387, #533), and a frame that
  // shows nothing gets a notice with the download outside it (#541).
  const isReport = !BuiltinDash
  const reportEmpty = isReport && !String(workbook.htmlContent ?? '').trim()
  const reportFrame = useReportFrame(isReport && !reportEmpty ? workbook.htmlContent : null, mode)
  // A print frame belongs to the report that was open (WorkbookPrint.jsx).
  useEffect(() => ruimPrintframeOp, [reportFrame.printDoc])
  // "Download als Word" sends the charts only when the report shows in its frame (#1038).
  const grafiekDoc = reportFrame.probleem ? null : reportFrame.grafiekDoc

  return (
    <div className="wb-viewer">
      <div className="wb-viewer-bar">
        <button type="button" className="wb-back-btn" onClick={onBack}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="15 18 9 12 15 6" />
          </svg>
          {backLabel}
        </button>
        {/* De kop bevat alleen de titel; bewerken gaat via een eigen knop met een naam (#1658). Klikken op de
            titel blijft een muisgemak, zonder knoprol. */}
        <div className="wb-viewer-titelrij">
          <h1 className="wb-viewer-heading" tabIndex={-1}>
            {editingTitle ? (
              <input
                ref={titleInputRef}
                className="wb-viewer-title title-edit-input"
                aria-label="Titel"
                value={titleDraft}
                onChange={e => setTitleDraft(e.target.value)}
                onBlur={handleTitleSave}
                onKeyDown={e => {
                  if (e.key === 'Enter') { handleTitleSave(); focusBewerkKnop() }
                  if (e.key === 'Escape') { setEditingTitle(false); focusBewerkKnop() }
                }}
              />
            ) : (
              // Een muisgemak naast de knop "Titel bewerken", die het voor toetsenbord en schermlezer doet (#1658).
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
              <span
                className="wb-viewer-title"
                onClick={handleTitleEdit}
                style={{ cursor: workbook.builtin ? 'default' : 'pointer' }}
              >
                {workbook.title}
              </span>
            )}
          </h1>
          {!workbook.builtin && !editingTitle && (
            <button type="button" ref={bewerkKnopRef} className="wb-titel-bewerken" onClick={handleTitleEdit}
              aria-label="Titel bewerken" title="Titel bewerken">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
              </svg>
            </button>
          )}
        </div>
        {smal ? (
          <RapportNavActies
            workbook={workbook} save={save}
            feedbackEnabled={feedbackEnabled} feedbackGiven={feedbackGiven}
            onFeedback={() => setShowFeedback(true)}
            afdrukken={<WorkbookPrint html={reportFrame.printDoc} className="navbar-menu-item" />}
            grafiekDoc={grafiekDoc}
          />
        ) : (
          <div className="wb-viewer-actions">
            <RapportExportMenu workbook={workbook} save={save} printDoc={reportFrame.printDoc} grafiekDoc={grafiekDoc} />
            {feedbackEnabled && (
              feedbackGiven ? (
                <span className="wb-feedback-given" role="status">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                  Feedback gegeven
                </span>
              ) : (
                <button type="button" className="wb-feedback-btn" onClick={() => setShowFeedback(true)}>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                  </svg>
                  Geef feedback op dit {rapportWoord(workbook)}
                </button>
              )
            )}
          </div>
        )}
      </div>
      {showFeedback && (
        <FeedbackModal
          workbook={workbook}
          instelling={gekozenInstelling}
          onClose={() => setShowFeedback(false)}
          onSubmitted={() => { setShowFeedback(false); setFeedbackGiven(true); setFeedbackThanks(true) }}
        />
      )}
      {feedbackThanks && <div className="toast info" role="status">Bedankt voor je feedback!</div>}
      {saveError && (
        <div role="alert" style={{ padding: '8px 24px', color: '#DC2626', fontSize: '.85rem' }}>{saveError}</div>
      )}
      {reportFrame.srcDoc && (
        <ReportFrameFallback probleem={reportFrame.probleem} workbook={workbook} save={save} />
      )}
      {/* Focusable so keyboard users can scroll the report (axe: scrollable-region-focusable). The region is named
          after what it holds: a dashboard is no report (#905). */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
      <div className="wb-viewer-content" style={{ overflowY: 'auto' }} tabIndex={0} role="region" aria-label={rapportWoord(workbook) === 'dashboard' ? 'Dashboardinhoud' : 'Rapportinhoud'}
        aria-busy={reportFrame.loading || undefined}>
        {(() => {
          if (BuiltinDash) {
            return (
              <>
                <DashboardPrintkop titel={workbook.title} instelling={instelling} />
                {voorbeeld && <VoorbeeldMelding instelling={instelling} onKies={onKiesInstelling} />}
                <Suspense fallback={<DashboardLaadt />}><BuiltinDash instelling={instelling} sector={sector} /></Suspense>
              </>
            )
          }
          if (reportEmpty) return <p className="wb-viewer-empty">Dit rapport heeft geen inhoud.</p>
          return (
            <>
              {reportFrame.loading && (
                <div className="wb-viewer-loading" role="status" aria-busy="true">
                  <span className="spinner" aria-hidden="true" />
                  Rapport wordt geladen…
                </div>
              )}
              {/* Only allow-scripts (#634): the stored HTML is untrusted, so no dialogs and no pop-ups. A link
                  opens through the app (rapportSandbox.js), "Opslaan als PDF" prints in a frame of its own
                  (WorkbookPrint.jsx). Never allow-same-origin: with allow-scripts the report could lift its sandbox. */}
              <iframe ref={reportFrame.frameRef} className="wb-iframe" srcDoc={reportFrame.srcDoc} title={workbook.title}
                sandbox="allow-scripts" onLoad={reportFrame.onLoad} />
            </>
          )
        })()}
      </div>
    </div>
  )
}
