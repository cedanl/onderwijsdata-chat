import { useEffect, useId, useRef, useState } from 'react'
import { useDialog } from '../hooks/useDialog'
import { useMediaQuery } from '../hooks/useMediaQuery'
import {
  GEEN_KEUZE, MAX_FIGUREN, MAX_TABELLEN, aanBeurten, aanFiguren, aanTabellen, aanbevolenRegel, controleNotitie, figuurLabels, figurenVan,
  gekozenSoort, heeftSoortkeuze, metKeuze, metSoort, nodigVoor, soortOpties, tabellenVan, teVersturenSoorten,
  voortbouwNotitie, wisselBeurt, wisselFiguur, wisselTabel,
} from '../rapportKeuze'
import { VORM_OPTIES, standaardVorm } from '../rapportvorm'

// Before a report (#751): the research question it answers, filled in and open to change (#732). Maak, or Enter
// as in the chat input, sends the text along; an empty field sends none, and the server takes the first question.
// Escape or Annuleren closes without a report. `voorstel` is the proposal, or a function of the ticked turns (null
// without a checklist) that gives it: until the user types in the field, it follows the ticks (#1522).
//
// Above the field, the checklist of turns with data (#908): which of them the report rests on. All on to begin with; the
// user switches off what does not belong (a side step, the wrong dataset). Once the user typed in the field it stays
// theirs: it is no longer rewritten from the choice. The list comes from the server; without one (an older conversation without evidence per
// turn, no data, a failed request) the dialog is the field alone, and the report rests on the whole conversation.
//
// Under each turn, its figures from the conversation (#993), also on to begin with: the report shows exactly the
// figures that are on, recreated on the server, and draws none of its own. A turn off switches its figures off; a figure
// on switches its turn on. More than MAX_FIGUREN on cannot be sent, and the dialog says so; on a phone the list then
// opens, so the figures to switch off are in view, and it stays open as the user switches them off (#1045): it never
// collapses by itself under the finger. A figure that also reads the data of another turn switches that turn on too,
// and that turn says which figure needs it (#1045).
//
// Under each figure with a choice, a select "Soort grafiek" (#996): the types that fit its data, as the server sent
// them, with the chat's own type as the default and the recommended one marked, its reason below. The server redraws a
// figure in the chosen type; only a type that differs from the chat's is sent. A figure with nothing to choose (a
// script, a scatter plot) says it is a fixed figure. The select is off while its figure is off.
//
// At the top, the form of the report (#997): Kort or Uitgebreid, as two radio buttons, outside any "Geavanceerd". The
// function in the profile (`functie`) only sets the first choice (rapportvorm.js); a change holds for this report alone,
// so the profile and the next dialog keep that first choice. Kort switches on the first KORT_FIGUREN figures to begin
// with; a figure the user switched keeps its choice when the form changes (rapportKeuze.js).
//
// A turn whose answer stopped before the check (#1618) stays in the list, on like any other; the line under its question
// starts with "Antwoord gestopt, niet gecontroleerd" (rapportKeuze.js, controleNotitie).
//
// Under each turn, after its figures, the tables of its answer (#1535): "Tabel: <kop>", on to begin with for Uitgebreid
// and off for Kort; a table the user switched keeps that choice when the form changes. The server reads the table from
// the text it wrote and checks every cell before it goes into the report; only the ids are sent. The summary counts the
// tables too, and more than MAX_TABELLEN on cannot be sent.

// On a phone the list starts collapsed, so the field is not pushed off the screen (keep in step with styles.css).
const KLEIN_SCHERM = '(max-width: 600px)'
const NIETS_GEKOZEN = 'Kies minstens één vraag met data voor het rapport. Zonder data kan er geen rapport komen.'
const teVeelFiguren = n =>
  `Kies hoogstens ${MAX_FIGUREN} figuren voor het rapport. Nu staan er ${n} aan: zet er figuren uit in de lijst.`
const teVeelTabellen = n =>
  `Kies hoogstens ${MAX_TABELLEN} tabellen voor het rapport. Nu staan er ${n} aan: zet er tabellen uit in de lijst.`
const ALLEEN_AANGEVINKT =
  'Het rapport toont alleen de aangevinkte figuren en tabellen uit het gesprek en tekent er zelf geen.'
const GEEN_LIJST = 'De vragen met data konden niet worden opgehaald. Het rapport gebruikt het hele gesprek, zonder figuren.'
const VASTE_FIGUUR = 'Vaste figuur uit het gesprek'

// The field grows with the question, so all of it shows; max-height in styles.css caps it on a small screen.
function pasHoogteAan(veld) {
  veld.style.height = 'auto'
  veld.style.height = `${veld.scrollHeight + veld.offsetHeight - veld.clientHeight}px`
}

export default function OnderzoeksvraagDialoog({ voorstel, max, checklist, functie, onGenereer, onClose }) {
  const dialogRef = useDialog(onClose)
  const veldRef = useRef(null)
  const labelId = useId()
  const veldId = useId()
  const uitlegId = useId()
  const keuzeId = useId()
  const foutId = useId()
  const vormId = useId()
  const [vorm, setVorm] = useState(() => standaardVorm(functie))
  const [eigenTekst, setEigenTekst] = useState(null)
  const [gekozen, setGekozen] = useState(GEEN_KEUZE)
  const [soorten, setSoorten] = useState(() => new Map())
  const klein = useMediaQuery(KLEIN_SCHERM)
  const items = checklist?.items ?? []
  const keuze = metKeuze(checklist)
  const aan = aanBeurten(items, gekozen)
  const voorgesteld = (typeof voorstel === 'function' ? voorstel(keuze ? aan : null) : voorstel).slice(0, max)
  const tekst = eigenTekst ?? voorgesteld
  const figurenAan = aanFiguren(items, gekozen, vorm)
  const aantalFiguren = items.reduce((n, i) => n + figurenVan(i).length, 0)
  const tabellenAan = aanTabellen(items, gekozen, vorm)
  const aantalTabellen = items.reduce((n, i) => n + tabellenVan(i).length, 0)
  const labels = figuurLabels(items)
  const nietsGekozen = keuze && aan.length === 0
  const teVeelFig = keuze && figurenAan.length > MAX_FIGUREN
  const teVeelTab = keuze && tabellenAan.length > MAX_TABELLEN
  const teVeel = teVeelFig || teVeelTab
  const [open, setOpen] = useState(!klein || teVeel)
  const fout = nietsGekozen ? NIETS_GEKOZEN
    : teVeelFig ? teVeelFiguren(figurenAan.length)
      : teVeelTab ? teVeelTabellen(tabellenAan.length) : null
  // Until the list is in, Maak would send the whole conversation: it comes in a moment, or the request fails.
  const wacht = checklist?.status === 'laden'

  // Too many figures on opens the list, so the figures to switch off are in view; nothing closes it but the user.
  useEffect(() => {
    if (teVeel) setOpen(true)
  }, [teVeel])

  // A proposal that follows the ticks may change the field's height.
  useEffect(() => {
    if (eigenTekst === null) pasHoogteAan(veldRef.current)
  }, [voorgesteld, eigenTekst])

  // The focus goes to the field, below the checklist; the cursor goes to the end, where a narrowing gets added.
  useEffect(() => {
    const veld = veldRef.current
    veld.focus()
    pasHoogteAan(veld)
    veld.setSelectionRange(veld.value.length, veld.value.length)
  }, [])

  function genereer(e) {
    e.preventDefault()
    if (wacht || fout) return
    if (!keuze) {
      onGenereer(tekst.trim(), { vorm })
      return
    }
    const anders = teVersturenSoorten(items, figurenAan, soorten)
    onGenereer(tekst.trim(), {
      vorm, beurten: aan, figuren: figurenAan, ...(Object.keys(anders).length ? { soorten: anders } : {}),
      ...(aantalTabellen > 0 ? { tabellen: tabellenAan } : {}),
    })
  }

  function onKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) genereer(e)
  }

  return (
    <div className="confirm-overlay">
      {/* role="dialog" is not allowed on a <form> (ARIA in HTML): the div carries it, the form sits inside. */}
      <div className="confirm-dialog onderzoeksvraag-dialoog" ref={dialogRef} role="dialog" aria-modal="true"
        aria-labelledby={labelId} tabIndex={-1}>
        <form className="onderzoeksvraag-form" onSubmit={genereer}>
          <fieldset className="rapport-vorm">
            <legend className="rapport-keuze-legend">Vorm van het rapport</legend>
            <div className="rapport-vorm-opties">
              {VORM_OPTIES.map(o => (
                <label key={o.vorm} className="rapport-vorm-optie">
                  <input type="radio" name={vormId} value={o.vorm} checked={vorm === o.vorm}
                    aria-describedby={`${vormId}-${o.vorm}`} onChange={() => setVorm(o.vorm)} />
                  <span className="rapport-vorm-naam">{o.label}</span>
                  <span className="rapport-vorm-uitleg" id={`${vormId}-${o.vorm}`}>{o.uitleg}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {keuze && (
            <details className="rapport-keuze" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
              <summary className="rapport-keuze-samenvatting">
                Vragen in het rapport: {aan.length} van {items.length}
                {aantalFiguren > 0 && ` · figuren: ${figurenAan.length} van ${aantalFiguren}`}
                {aantalTabellen > 0 && ` · tabellen: ${tabellenAan.length} van ${aantalTabellen}`}
              </summary>
              <fieldset className="rapport-keuze-set" aria-describedby={fout ? foutId : undefined}>
                <legend className="rapport-keuze-legend">Welke vragen met data horen in het rapport?</legend>
                <ul className="rapport-keuze-lijst">
                  {items.map(item => {
                    const bron = [controleNotitie(item), ...(item.bronnen ?? []), voortbouwNotitie(item, items), nodigVoor(item, items, figurenAan)]
                      .filter(Boolean).join(' · ')
                    const figuren = figurenVan(item)
                    const tabellen = tabellenVan(item)
                    return (
                      <li key={item.beurt}>
                        <label>
                          <input type="checkbox" checked={!gekozen.beurtenUit.has(item.beurt)}
                            onChange={e => { const aangevinkt = e.target.checked; setGekozen(k => wisselBeurt(k, item, aangevinkt, items)) }}
                            aria-describedby={bron ? `${keuzeId}-${item.beurt}` : undefined} />
                          <span>
                            <span className="rapport-keuze-vraag">{item.vraag}</span>
                            {bron && <span className="rapport-keuze-bron" id={`${keuzeId}-${item.beurt}`}>{bron}</span>}
                          </span>
                        </label>
                        {figuren.length > 0 && (
                          <ul className="rapport-keuze-figuren">
                            {figuren.map(f => {
                              const regel = aanbevolenRegel(f)
                              const soortId = `${keuzeId}-soort-${f.id}`
                              // A figure the server sent without a choice of type is a fixed figure, and says so.
                              const vast = Array.isArray(f.opties) && !heeftSoortkeuze(f)
                              return (
                                <li key={f.id}>
                                  <label>
                                    <input type="checkbox" checked={figurenAan.includes(f.id)}
                                      aria-describedby={vast ? `${soortId}-vast` : undefined}
                                      onChange={e => { const aangevinkt = e.target.checked; setGekozen(k => wisselFiguur(k, item, f.id, aangevinkt)) }} />
                                    <span>
                                      <span className="rapport-keuze-figuur" id={`${soortId}-figuur`}>Figuur: {labels.get(f.id)}</span>
                                      {vast && <span className="rapport-keuze-vast" id={`${soortId}-vast`}>{VASTE_FIGUUR}</span>}
                                    </span>
                                  </label>
                                  {heeftSoortkeuze(f) && (
                                    <div className="rapport-keuze-soort">
                                      <label className="rapport-keuze-soort-label" id={`${soortId}-label`} htmlFor={soortId}>
                                        Soort grafiek
                                      </label>
                                      {/* The name also says which figure, as each figure has a select of the same name. */}
                                      <select id={soortId} className="rapport-keuze-soort-veld" value={gekozenSoort(f, soorten)}
                                        aria-labelledby={`${soortId}-label ${soortId}-figuur`}
                                        disabled={!figurenAan.includes(f.id)}
                                        aria-describedby={regel ? `${soortId}-reden` : undefined}
                                        onChange={e => { const soort = e.target.value; setSoorten(s => metSoort(s, f.id, soort)) }}>
                                        {soortOpties(f).map(o => (
                                          <option key={o.soort} value={o.soort}>
                                            {o.soort === f.aanbevolen?.soort ? `${o.label} (aanbevolen)` : o.label}
                                          </option>
                                        ))}
                                      </select>
                                      {regel && <span className="rapport-keuze-reden" id={`${soortId}-reden`}>{regel}</span>}
                                    </div>
                                  )}
                                </li>
                              )
                            })}
                          </ul>
                        )}
                        {tabellen.length > 0 && (
                          <ul className="rapport-keuze-figuren rapport-keuze-tabellen">
                            {tabellen.map(t => (
                              <li key={t.id}>
                                <label>
                                  <input type="checkbox" checked={tabellenAan.includes(t.id)}
                                    onChange={e => { const aangevinkt = e.target.checked; setGekozen(k => wisselTabel(k, item, t.id, aangevinkt)) }} />
                                  <span className="rapport-keuze-figuur">Tabel: {t.kop}</span>
                                </label>
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    )
                  })}
                </ul>
              </fieldset>
            </details>
          )}
          {keuze && aantalFiguren + aantalTabellen > 0 && <p className="onderzoeksvraag-uitleg">{ALLEEN_AANGEVINKT}</p>}
          {fout && <p className="rapport-keuze-fout" id={foutId} role="alert">{fout}</p>}
          {wacht && <p className="onderzoeksvraag-uitleg" role="status">De vragen met data worden opgehaald…</p>}
          {checklist?.status === 'fout' && (
            <p className="onderzoeksvraag-uitleg" role="status">{GEEN_LIJST}</p>
          )}
          <label className="onderzoeksvraag-label" id={labelId} htmlFor={veldId}>Onderzoeksvraag van het rapport</label>
          <textarea
            ref={veldRef}
            id={veldId}
            className="onderzoeksvraag-veld"
            rows={2}
            value={tekst}
            maxLength={max}
            aria-describedby={uitlegId}
            onChange={e => { setEigenTekst(e.target.value); pasHoogteAan(e.target) }}
            onKeyDown={onKeyDown}
          />
          <p className="onderzoeksvraag-uitleg" id={uitlegId}>
            Het rapport beantwoordt deze vraag. Pas haar aan om af te bakenen. Leeg laten: het rapport neemt je eerste vraag.
          </p>
          <div className="confirm-actions">
            <button type="button" className="confirm-cancel" onClick={onClose}>Annuleren</button>
            <button type="submit" className="confirm-primary" aria-disabled={wacht || Boolean(fout) || undefined}
              aria-describedby={fout ? foutId : undefined}>Maak</button>
          </div>
        </form>
      </div>
    </div>
  )
}
