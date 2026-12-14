import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate, useLocation, useSearchParams } from 'react-router-dom'
import { korteDatum } from '../relatieveDatum'
import WorkbookViewer from '../components/WorkbookViewer'
import ConfirmModal from '../components/ConfirmModal'
import VerwijderFout from '../components/VerwijderFout'
import FeedbackLink from '../components/FeedbackLink'
import WorkbookPreview from '../components/WorkbookPreviews'
import { useWorkbookGallery } from '../hooks/useWorkbookGallery'
import { useDocumentTitle, pageTitle } from '../hooks/useDocumentTitle'
import { groupByMonth } from '../workbookGroups'
import { filterWorkbooks } from '../workbookFilter'
import { inVolgorde, noteerRapport, useRecent, wisselFavoriet } from '../recentBekeken'
import { focusEerste, kiezerMetId } from '../focusNa'

// A star to mark a favourite (#603): kept in this browser only, like "recent bekeken".
function FavorietKnop({ wb, aan }) {
  return (
    <button type="button"
      className={`wb-fav-btn${aan ? ' aan' : ''}`}
      aria-pressed={aan}
      aria-label={`Favoriet: ${wb.title}`}
      title={aan ? 'Uit je favorieten halen' : 'Markeer als favoriet'}
      onClick={() => wisselFavoriet(wb.id)}
    >
      <svg viewBox="0 0 24 24" fill={aan ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
      </svg>
    </button>
  )
}

// One row of reports to go back to quickly (#603): favourites or recently viewed, as small buttons.
function SnelRij({ kop, rapporten, onOpen }) {
  if (!rapporten.length) return null
  return (
    <div className="wb-snel-rij">
      <h2 className="wb-snel-kop">{kop}</h2>
      <div className="wb-snel-knoppen">
        {rapporten.map(wb => (
          <button key={wb.id} type="button" className="wb-snel-knop" onClick={() => onOpen(wb)}>{wb.title}</button>
        ))}
      </div>
    </div>
  )
}

// Een kaart met een link en twee knoppen ernaast (#1653): knoppen in een link hebben geen eigen rol voor een schermlezer,
// en de naam van de link las "Favoriet" en "Verwijder" mee. De link is de titel; zijn ::after ligt over de hele kaart,
// zodat een klik op de kaart het rapport opent. De miniatuur is alleen beeld (#1652): `inert` en `aria-hidden`, dus geen
// Tab-stop in het iframe en geen iframe in de toegankelijkheidsboom.
function RapportCard({ wb, onOpen, onDelete, mode, favoriet = false }) {
  return (
    <div className="wb-card wb-card-rapport" data-wb-id={wb.id}>
      <div className="wb-card-thumb" aria-hidden="true" inert>
        <WorkbookPreview wb={wb} mode={mode} />
      </div>
      <div className="wb-card-body">
        <a
          href={`/rapporten?id=${encodeURIComponent(wb.id)}`}
          className="wb-card-title wb-card-link"
          data-wb-id={wb.id}
          onClick={e => { e.preventDefault(); onOpen() }}
        >
          {wb.title}
        </a>
        <div className="wb-card-desc">{wb.description}</div>
        <div className="wb-card-footer">
          <span className="wb-card-date">{korteDatum(wb.createdAt)}</span>
          <FavorietKnop wb={wb} aan={favoriet} />
          <button type="button"
            className="wb-delete-btn"
            title="Verwijder"
            aria-label={`Verwijder rapport ${wb.title}`}
            onClick={onDelete}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14H6L5 6" /><path d="M10 11v6" /><path d="M14 11v6" /><path d="M9 6V4h6v2" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}

// Title search (#562): filters the list already in the browser on every keystroke.
function RapportenZoekveld({ query, onChange, inputRef }) {
  const id = useId()
  return (
    <div className="wb-gallery-search">
      <label htmlFor={id} className="wb-gallery-search-label">Zoek in rapporten</label>
      <input
        id={id}
        ref={inputRef}
        type="search"
        className="wb-gallery-search-input"
        placeholder="Titel of woorden uit de titel"
        autoComplete="off"
        value={query}
        onChange={e => onChange(e.target.value)}
      />
    </div>
  )
}

// Never a blank page: no hits says so and offers the way back to the full list.
function GeenTreffers({ query, onClear }) {
  return (
    <div className="wb-gallery-no-hits">
      <p>Geen rapporten gevonden voor {`'${query}'`}</p>
      <button type="button" className="wb-gallery-clear-btn" onClick={onClear}>Wis zoekopdracht</button>
    </div>
  )
}

function aantalTekst(zichtbaar, totaal, zoekt) {
  const rapport = `rapport${totaal !== 1 ? 'en' : ''}`
  return zoekt ? `${zichtbaar} van ${totaal} ${rapport}` : `${totaal} ${rapport}`
}

export default function RapportenPage({ settings, feedbackEnabled = false }) {
  const mode = settings?.mode || 'system'
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const pendingId = searchParams.get('id')
  // Workbook passed via navigation state (from chat → rapport generation); avoids
  // setSearchParams/History API calls that can hit Firefox's rate limit.
  const navWorkbook = location.state?.pendingWorkbook ?? null

  const { workbooks: rapporten, loading, laadFout, opnieuwLaden, missingId, openFout, opening, selected, setSelected, pendingConfirm, setPendingConfirm, handleUpdate, handleDelete, verwijderFout } =
    useWorkbookGallery({
      type: 'report',
      pendingId: navWorkbook ? null : pendingId,
      clearPending: undefined,
      deleteMessage: 'Weet je zeker dat je dit rapport wilt verwijderen?',
      initialSelected: navWorkbook,
    })
  useDocumentTitle(pageTitle(selected?.title || 'Rapporten'))
  const [query, setQuery] = useState('')
  const searchRef = useRef(null)
  const zichtbaar = filterWorkbooks(rapporten, query)
  const zoekt = query.trim() !== ''
  const recent = useRecent()
  const favorieten = inVolgorde(recent.favorieten, rapporten)
  const recentBekeken = inVolgorde(recent.rapporten, rapporten).slice(0, 4)
  // Openen voegt een geschiedenisregel toe (#1632): de terugknop van de browser brengt je weer bij de galerij. De state
  // zegt dat de regel ervoor de galerij is, zodat "← Rapporten" daar terug kan gaan zonder een lus te maken.
  const openRapport = wb => { setSelected(wb); setSearchParams({ id: wb.id }, { state: { uitGalerij: true } }) }
  const uitGalerij = Boolean(location.state?.uitGalerij)
  // Waar de focus heen gaat zodra de galerij er weer staat: de kaart die open was ("← Rapporten"), anders de kop.
  const focusNaGalerij = useRef(null)
  const terugNaarGalerij = () => {
    focusNaGalerij.current = selected && [kiezerMetId('.wb-grid .wb-card-link', 'data-wb-id', selected.id)]
    if (uitGalerij) {
      navigate(-1)
      return
    }
    // Een directe link of een rapport uit de chat: er is geen galerij om naar terug te gaan, dus de galerij vervangt
    // het rapport in de geschiedenis (geen extra regel die een lus geeft).
    setSelected(null)
    setSearchParams({}, { replace: true })
  }

  // Een nieuwe plek zonder rapport erin (de terugknop van de browser, "← Rapporten", of "Rapporten" in de
  // navigatiebalk terwijl een rapport open is) toont de galerij, met de focus op haar kop (#1631, #1632), zoals bij
  // de dashboards. Een nieuw rapport uit de chat (navigatiestate) blijft bij de eerste render staan.
  const vorigeSleutel = useRef(location.key)
  useEffect(() => {
    if (vorigeSleutel.current === location.key) return
    vorigeSleutel.current = location.key
    if (navWorkbook) {
      setSelected(navWorkbook)
      return
    }
    if (pendingId || !selected) return
    setSelected(null)
    focusNaGalerij.current ??= []
  }, [location.key, navWorkbook, pendingId, selected, setSelected])
  useEffect(() => {
    if (selected || !focusNaGalerij.current) return
    const kiezers = focusNaGalerij.current
    focusNaGalerij.current = null
    focusEerste(...kiezers, '.wb-gallery-title')
  })

  // An opened report counts as viewed in this browser (#603).
  useEffect(() => { if (selected?.id) noteerRapport(selected.id) }, [selected?.id])

  useEffect(() => {
    if (!selected && !opening && pendingId && (missingId === pendingId || openFout)) {
      setSearchParams({}, { replace: true })
    }
  }, [selected, opening, pendingId, missingId, openFout, setSearchParams])

  // Een rapport dat net in de chat klaar is (#1527): de focus naar de kop van de viewer, en een statusregio zegt het.
  // Zonder dit merkte een schermlezergebruiker de wissel van pagina niet op, en lag de focus op <body>. De regio
  // staat er eerst leeg; zijn tekst komt een render later, zodat een schermlezer de wijziging voorleest.
  const [klaarMelding, setKlaarMelding] = useState('')
  const klaarTitel = navWorkbook ? navWorkbook.title || 'Rapport' : null
  useEffect(() => {
    if (!klaarTitel) return
    focusEerste('.wb-viewer-heading')
    setKlaarMelding(`Rapport klaar: ${klaarTitel}`)
  }, [klaarTitel])

  const instelling = settings?.instelling?.trim() || ''

  if (selected) {
    return (
      <>
        <p className="sr-only rapport-klaar" role="status">{selected.id === navWorkbook?.id ? klaarMelding : ''}</p>
        <WorkbookViewer
          workbook={selected}
          instelling={instelling}
          gekozenInstelling={settings?.instelling?.trim() || ''}
          onBack={terugNaarGalerij}
          onUpdate={handleUpdate}
          backLabel="Rapporten"
          feedbackEnabled={feedbackEnabled}
          mode={mode}
        />
      </>
    )
  }

  if (opening || (pendingId && !navWorkbook && missingId !== pendingId && !openFout)) {
    return (
      <div className="wb-gallery-page">
        <div className="wb-gallery-loading" aria-busy="true" role="status">
          <span className="spinner" aria-hidden="true" />
          Rapport wordt opgehaald…
        </div>
      </div>
    )
  }

  return (
    <>
      {pendingConfirm && (
        <ConfirmModal
          message={pendingConfirm.message}
          onConfirm={() => { pendingConfirm.onConfirm(); setPendingConfirm(null) }}
          onCancel={() => setPendingConfirm(null)}
        />
      )}
      <div className="wb-gallery-page">
        <div className="wb-gallery-header">
          <div>
            <h1 className="wb-gallery-title" tabIndex={-1}>Rapporten</h1>
            {/* A live region only during a search: a screen reader hears the number of hits while the user
                types, but not the total once when the list loads. */}
            <div className="wb-gallery-sub" role={zoekt ? 'status' : undefined}>
              {(loading || laadFout) && rapporten.length === 0 ? '' : aantalTekst(zichtbaar.length, rapporten.length, zoekt)}
            </div>
          </div>
        </div>

        {rapporten.length > 0 && <RapportenZoekveld query={query} onChange={setQuery} inputRef={searchRef} />}

        {/* Back to what you use (#603), only in this browser: in a shared account others do not see it. */}
        {!zoekt && (favorieten.length > 0 || recentBekeken.length > 0) && (
          <section className="wb-snel" aria-label="Snel terug">
            <SnelRij kop="Favorieten" rapporten={favorieten} onOpen={openRapport} />
            <SnelRij kop="Recent bekeken" rapporten={recentBekeken} onOpen={openRapport} />
            <p className="wb-snel-noot">Alleen in deze browser: anderen met hetzelfde account zien dit niet.</p>
          </section>
        )}

        {missingId && (
          <div className="wb-gallery-notice" role="alert">
            Dit rapport is niet gevonden. Het is misschien verwijderd of opgeslagen onder een ander account.
          </div>
        )}
        {openFout && !missingId && <div className="wb-gallery-notice" role="alert">{openFout}</div>}
        <VerwijderFout fout={verwijderFout} />
        {/* Een mislukte serverlijst is geen lege lijst (#1621): zeg dat het laden niet lukt, met een nieuwe poging;
            een lokale kopie blijft eronder staan. */}
        {laadFout && !(loading && rapporten.length === 0) && (
          <div className="wb-gallery-notice" role="alert">
            De rapporten laden nu niet.{rapporten.length > 0 && ' Deze lijst is misschien niet actueel.'}
            <button type="button" className="wb-gallery-notice-actie" onClick={opnieuwLaden}>Opnieuw proberen</button>
          </div>
        )}

        {loading && rapporten.length === 0 ? (
          <div className="wb-gallery-loading" aria-busy="true" role="status">
            <span className="spinner" aria-hidden="true" />
            Rapporten laden…
          </div>
        ) : laadFout && rapporten.length === 0 ? null : rapporten.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '64px 24px', color: 'var(--gray-500)' }}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" style={{ width: 48, height: 48, margin: '0 auto 16px', display: 'block', opacity: .4 }}>
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <line x1="16" y1="13" x2="8" y2="13" /><line x1="16" y1="17" x2="8" y2="17" />
            </svg>
            <p style={{ marginBottom: 16, fontSize: '.95rem' }}>Nog geen rapporten opgeslagen.</p>
            <button type="button" className="navbar-cta" onClick={() => navigate('/chat')}>
              Ga naar Chat
            </button>
            <p className="wb-gallery-leeg-tip">
              Stel een vraag en klik op &ldquo;Maak rapport&rdquo; om een rapport hier op te slaan.
            </p>
          </div>
        ) : zichtbaar.length === 0 ? (
          <GeenTreffers query={query.trim()} onClear={() => { setQuery(''); searchRef.current?.focus() }} />
        ) : (
          groupByMonth(zichtbaar).map(groep => (
            <section key={groep.label} className="wb-gallery-group">
              <h2 className="wb-gallery-group-title">{groep.label} <span>({groep.workbooks.length})</span></h2>
              <div className="wb-grid">
                {groep.workbooks.map(wb => (
                  <RapportCard mode={mode}
                    key={wb.id}
                    wb={wb}
                    favoriet={recent.favorieten.includes(String(wb.id))}
                    onOpen={() => openRapport(wb)}
                    onDelete={() => handleDelete(wb.id)}
                  />
                ))}
              </div>
            </section>
          ))
        )}
        {/* /rapporten has no footer: the general feedback form (#600) gets one line at the bottom. */}
        {feedbackEnabled && (
          <p className="wb-gallery-feedback">
            Mis je iets of werkt iets niet? <FeedbackLink>Geef feedback</FeedbackLink>
          </p>
        )}
      </div>
    </>
  )
}
