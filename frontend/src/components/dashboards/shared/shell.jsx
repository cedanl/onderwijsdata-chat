import { useEffect } from 'react'
import { COLOR_EIGEN } from '../../../constants'
import { drukAf, openUitklappenBijAfdrukken } from '../../../afdrukUitklap'
import { opsomming } from '../../../bronnenLijst.js'
import { datumsInTekst, langeDatum } from './datum'
import { GrafiekTitel } from './grafiek'

// ─── Shell ──────────────────────────────────────────────────────────────────

// Een nieuwe poging onder een melding (#901), met de knop van een gesprek dat de server niet kreeg (#785).
function OpnieuwKnop({ onOpnieuw }) {
  if (!onOpnieuw) return null
  return <button type="button" className="niet-bewaard-actie" onClick={onOpnieuw}>Opnieuw proberen</button>
}

export function DashboardShell({ instelling, children, loading, data, error, onOpnieuw }) {
  // Op papier staan de uitklappen open (#973).
  useEffect(() => openUitklappenBijAfdrukken(), [])
  if (loading) {
    return (
      <div className="dashboard-content" style={{ padding: 24 }} role="status" aria-busy="true">
        <div style={{ display: 'flex', gap: 8, marginBottom: 20 }}>
          <span className="meta-badge instelling">{instelling}</span>
          <span className="meta-badge date">Data laden&hellip;</span>
        </div>
        <div className="db-skeleton-grid">
          {[1,2,3,4].map(n => <div key={n} className="db-skeleton-kpi" />)}
        </div>
        <div className="db-skeleton-grid" style={{ marginTop: 16 }}>
          {[1,2,3,4].map(n => <div key={n} className="db-skeleton-chart" />)}
        </div>
      </div>
    )
  }

  // Een storing is geen "niet gevonden" (#901): de melding van de server, en een nieuwe poging als die zin heeft.
  if (error || !data) {
    return (
      <div className="dashboard-content" style={{ padding: 24 }}>
        <div className="chart-card" role="alert" data-afdruk-kort="" style={{ background: '#FEF2F2', border: '1px solid #FECACA' }}>
          <div style={{ fontSize: '.85rem', color: '#991B1B' }}>
            Kon geen data ophalen voor <strong>{instelling}</strong>. {error?.melding}
            {error?.herstelbaar && <OpnieuwKnop onOpnieuw={onOpnieuw} />}
          </div>
        </div>
      </div>
    )
  }

  if (!data.gevonden) {
    const suggesties = data.beschikbare_instellingen || []
    return (
      <div className="dashboard-content" style={{ padding: 24 }}>
        <div className="chart-card" data-afdruk-kort="" style={{ background: '#FFFBEB', border: '1px solid #FDE68A' }}>
          <div style={{ fontSize: '.85rem', color: '#92400E', lineHeight: 1.6 }}>
            <strong>&ldquo;{instelling}&rdquo;</strong> staat niet in het DUO-bestand waarop dit dashboard steunt. Dat bestand
            heeft niet elke instelling, dus de naam hoeft niet fout te zijn.
            {suggesties.length > 0 ? (
              <> Bedoel je misschien: {suggesties.slice(0,5).join(', ')}?</>
            ) : data.geen_suggesties && <> {data.geen_suggesties}</>}
            <br />Pas de naam aan of kies een andere instelling via <strong>Instellingen</strong>.
          </div>
        </div>
      </div>
    )
  }

  return (
    <>
      <div className="db-afdrukbalk"><AfdrukKnop /></div>
      <p className="db-afdrukregel">{AFDRUKREGEL}</p>
      {children}
    </>
  )
}

// Afdrukken (#904, besluit B): de browser drukt af of bewaart een pdf; de print-CSS in styles.css toont alleen het
// dashboard, met het bronblok onderaan. Geen CSV: wie verder wil rekenen, gebruikt chat of rapport. Kort is de standaard
// (#1540, besluit K10c): de kerncijfers en trends, de blokken in <Kort>, op 1-2 pagina's A4; ook Ctrl+P geeft kort.
// "Volledig afdrukken" drukt het hele dashboard af. De regel hieronder staat alleen in de korte afdruk, onder de printkop.
export const AFDRUKREGEL = 'Korte afdruk: kerncijfers en trends. Alle onderdelen: kies Volledig afdrukken op het dashboard.'

export function AfdrukKnop() {
  return (
    <div className="db-afdrukknoppen" role="group" aria-label="Afdrukken">
      <button type="button" className="db-schakel db-afdrukknop" onClick={() => drukAf()}>
        Afdrukken (kort)
      </button>
      <button type="button" className="db-schakel db-afdrukknop db-afdrukknop--volledig" onClick={() => drukAf(window, { volledig: true })}>
        Volledig afdrukken
      </button>
    </div>
  )
}

// De samenvatting bovenaan een dashboard (#1538): de zinnen uit samenvatting.js, als gewone alinea's, boven de
// inhoudsopgave en de kerncijfers. Code maakt de zinnen; er komt geen taalmodel en geen verzoek aan te pas. Zonder
// zinnen geen blok. Ze staan ook bovenaan de korte afdruk.
export function DashboardSamenvatting({ zinnen }) {
  if (!zinnen?.length) return null
  return (
    <section className="db-samenvatting" aria-label="Samenvatting" data-afdruk-kort="">
      {zinnen.map(zin => <p key={zin}>{zin}</p>)}
    </section>
  )
}

// Een blok van de korte afdruk (#1540): op het scherm doet de wrapper niets (`display: contents`); op papier blijft
// hij staan als de rest van het dashboard wegvalt. Een blok neemt zijn sectiekop en zijn noten (ondergrens, "ten
// minste", weggelaten) mee, zodat geen voorbehoud wegvalt en geen kop alleen staat. `naast`: de grafiekkaarten erin
// staan in de korte afdruk twee aan twee naast elkaar (de rest over de hele breedte), zodat vier trendgrafieken op
// 2 pagina's passen; afdrukUitklap.js tekent hun canvas op die halve breedte.
export function Kort({ naast = false, children }) {
  return <div className={naast ? 'db-kort db-kort--naast' : 'db-kort'} data-afdruk-kort="">{children}</div>
}

// Een sectiekop die alleen in de korte afdruk staat (#1540), boven grafieken die op het scherm onder verschillende
// koppen staan. Op het scherm en in de volledige afdruk staat hij uit.
export function KortKop({ title, subtitle }) {
  return <div className="db-kort db-kort-kop" data-afdruk-kort=""><SectionHeader title={title} subtitle={subtitle} /></div>
}

// De onderdelen die niet laadden (#901): het dashboard noemt ze en waarom, in plaats van ze stil weg te laten.
// `onderdelen` komt uit `niet_beschikbaar` van de payload: [{ onderdeel, bron, reden }].
export function NietGeladen({ onderdelen, onOpnieuw }) {
  if (!onderdelen?.length) return null
  return (
    <div className="dashboard-gaten" role="status" data-afdruk-kort="">
      <strong>Niet alles kon worden geladen.</strong>
      <ul>
        {onderdelen.map(({ onderdeel, reden }) => <li key={onderdeel}>{onderdeel}: {reden}.</li>)}
      </ul>
      <OpnieuwKnop onOpnieuw={onOpnieuw} />
    </div>
  )
}

// De regels van één veld uit meer payloads samen, elke sleutel één keer; `bronnen` beperkt ze tot de bronnen (DUO, CBS,
// ROA) die dit dashboard toont. `/api/dashboard/regio` dient twee dashboards, dus elk neemt er zijn eigen deel uit.
function uitPayloads(payloads, veld, sleutel, bronnen) {
  const gezien = new Map()
  for (const payload of payloads) {
    for (const regel of payload?.[veld] || []) {
      if (bronnen && !bronnen.includes(regel.bron)) continue
      if (!gezien.has(sleutel(regel))) gezien.set(sleutel(regel), regel)
    }
  }
  return [...gezien.values()]
}

// De gaten van meer payloads samen, elk onderdeel één keer.
export const gatenVan = (payloads, bronnen = null) => uitPayloads(payloads, 'niet_beschikbaar', g => g.onderdeel, bronnen)

// Het bronblok van meer payloads samen (#904), elke dataset één keer.
export const bronnenVan = (payloads, bronnen = null) => uitPayloads(payloads, 'bronnen', b => `${b.bron}:${b.dataset}`, bronnen)

// Een tweede lading binnen een dashboard (#901), zoals `regio` bij de arbeidsmarkt en `rendement` bij mijn instelling.
// Tijdens het laden een vlak van vaste hoogte, zodat de pagina niet verschuift als de data binnenkomt (#808); na een
// fout de melding met een nieuwe poging. Zonder die twee las "Geen vacaturegegevens beschikbaar" als inhoud.
export function DeelLading({ titel, loading, error, onOpnieuw, hoogte = 240, children }) {
  if (loading) {
    return (
      <ChartCard title={titel}>
        <div className="db-skeleton-chart" style={{ height: hoogte }} role="status" aria-label={titel + ' laden'} />
      </ChartCard>
    )
  }
  if (error) {
    return (
      <ChartCard title={titel}>
        <p className="dashboard-deelfout" role="alert">
          {titel} kon niet worden geladen. {error.melding}
          {error.herstelbaar && <OpnieuwKnop onOpnieuw={onOpnieuw} />}
        </p>
      </ChartCard>
    )
  }
  return children
}

export function Sparkline({ values, color = COLOR_EIGEN, width = 80, height = 28 }) {
  const pts = values.filter(v => v != null)
  if (pts.length < 2) return null
  const min = Math.min(...pts)
  const max = Math.max(...pts)
  const range = max - min || 1
  const step = width / (pts.length - 1)
  const points = pts.map((v, i) => {
    const x = i * step
    const y = height - ((v - min) / range) * (height - 4) - 2
    return `${x},${y}`
  }).join(' ')
  return (
    <svg width={width} height={height} style={{ display: 'block', marginTop: 4 }} aria-hidden="true">
      <polyline points={points} fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// De kopjes van een dashboard volgen op de titel (h1, WorkbookViewer): een sectie is h2, een grafiek erin h3 (#905).
// `id`: het doel van een link in de inhoudsopgave (#1507); de kop neemt dan de focus aan na een sprong (tabIndex -1).
export function SectionHeader({ title, subtitle, id }) {
  return (
    <div className="db-sectiekop" style={{ margin: '28px 0 12px', borderBottom: '1px solid var(--gray-200)', paddingBottom: 8 }}>
      <h2 id={id} tabIndex={id ? -1 : undefined} style={{ fontWeight: 700, fontSize: '.95rem', color: 'var(--gray-900)', margin: 0 }}>{title}</h2>
      {subtitle && <div className="db-sectie-sub">{subtitle}</div>}
    </div>
  )
}

export function ChartCard({ title, subtitle, children, cardStyle, actions }) {
  return (
    <div className="charts-grid charts-grid-single">
      <div className="chart-card" style={cardStyle}>
        {(title || subtitle || actions) && (
          <div className="chart-header" style={actions ? { display: 'flex', alignItems: 'flex-start' } : undefined}>
            <div>
              {title && <h3 className="chart-title">{title}</h3>}
              {subtitle && <div className="chart-sub">{subtitle}</div>}
            </div>
            {actions}
          </div>
        )}
        <GrafiekTitel.Provider value={title || null}>{children}</GrafiekTitel.Provider>
      </div>
    </div>
  )
}

// ─── Bronvermeldingen ────────────────────────────────────────────────────────
// Het bronblok komt uit de payload (`bronnen`, data/bronblok.py, #904): per bron wat de lading echt laadde, met de
// versie of editie, de peildatum, de voorlopige jaren en het moment van ophalen. Eerder stonden hier vaste lijsten per
// dashboard: zonder editie, en niet per se wat de pagina gebruikte (#917, #919).

// De populatie die de ranking telt (#919): de ondertitels noemen dit. Sinds #928 rangschikt Landelijk per type van de
// instelling (`populatie.soort` in de payload): een universiteit naast universiteiten, een hogeschool naast hogescholen.
export const POPULATIE_NATIONAAL = { hbo: 'hogescholen (hbo)', wo: 'universiteiten (wo)', mbo: 'mbo-instellingen' }

// De naam van de ROA-dataset (#917) in de teksten bij de ROA-grafieken. Editie en SIS-jaar staan er niet in: die komen
// uit het bronblok (`roaEditie`, `roaSis`), dus uit het bestand dat de backend laadde (#1091).
export const ROA_AIS = 'AIS tot 2030'

// "DUO — Gediplomeerde mbo-studenten (gediplomeerde-mbo-studenten)": de titel uit de catalogus, zoals de chat de bron
// noemt, met het dataset-ID.
export const bronLabel = ({ bron, titel, dataset }) => (titel && titel !== dataset ? `${bron} — ${titel} (${dataset})` : `${bron} — ${dataset}`)

// Een technische versiecode ("versie v20251218") is geen datum die een lezer begrijpt (#1143): ze staat in een tooltip bij
// de bronlink, niet in de tekst. "versie van 08-04-2026" is wel een datum en blijft, in de gewone notatie.
const VERSIECODE = /(?:,\s*)?\bversie (v\d+)\b/

export const bronVersiecode = ({ peilmoment }) => peilmoment?.match(VERSIECODE)?.[1] ?? null

// Het peilmoment van de bron in de tekst: "editie 2025", "versie van 8 april 2026", "2026 3e kwartaal".
export const peilmomentTekst = peilmoment => datumsInTekst((peilmoment || '').replace(VERSIECODE, '').trim()) || null

// Wat er onder de link staat: versie of editie, peildatum, voorlopige jaren (bij CBS kwartalen), de licentie als de bron
// haar meldt (CBS: CC BY 4.0, #1225) en wanneer de app de bron ophaalde.
export function bronDetails({ peilmoment, peildatum, voorlopig, voorlopig_jaren: jaren, licentie, opgehaald_op: opgehaald }) {
  return [
    peilmomentTekst(peilmoment),
    // Vergeleken in de notatie van de tekst: een peilmoment dat de datum al voluit schrijft, krijgt hem niet nog eens.
    peildatum && !peilmomentTekst(peilmoment)?.includes(datumsInTekst(peildatum)) ? `peildatum ${datumsInTekst(peildatum)}` : null,
    voorlopig && jaren?.length ? `cijfers ${jaren.join(', ')} voorlopig` : null,
    licentie ? `licentie ${licentie}` : null,
    opgehaald ? `opgehaald ${langeDatum(opgehaald)}` : null,
  ].filter(Boolean)
}

// "editie 2026" en "SIS 2025": de editie en het SIS-jaar van ROA uit het bronblok, voor de teksten bij de ROA-grafieken.
const roaRegel = bronnen => (bronnen || []).find(b => b.bron === 'ROA')
export const roaEditie = bronnen => (roaRegel(bronnen)?.editie ? `editie ${roaRegel(bronnen).editie}` : null)
export const roaSis = bronnen => roaRegel(bronnen)?.sis || null

// "DUO, CBS en ROA": de bronnen in het bronblok, ieder één keer, opgesomd zoals elders in de app.
export function bronBadge(bronnen) {
  return opsomming([...new Set(bronnen.map(b => b.bron))])
}

// De bestandskeuze van Mijn instelling (ho, #1340): per reeks en jaar de titel van het DUO-bestand waaruit het getal komt
// (data/dashboards/duo_bronnen.py, `_HO_REEKSEN`). Het bronblok noemt ze onder de dataset van die reeks.
const BESTANDSKEUZE_DATASET = { ingeschrevenen: 'p01hoinges', eerstejaars: 'p02ho1ejrs', gediplomeerden: 'p04hogdipl' }

// "2021–2022, 2024": de jaren als bereiken; alleen opeenvolgende jaren vormen een bereik.
function jarenTekst(jaren) {
  const bereiken = []
  for (const jaar of jaren) {
    const laatste = bereiken.at(-1)
    if (laatste && jaar === laatste[1] + 1) laatste[1] = jaar
    else bereiken.push([jaar, jaar])
  }
  return bereiken.map(([van, tot]) => (van === tot ? `${van}` : `${van}–${tot}`)).join(', ')
}

// De regels onder een dataset uit één reeks ({jaar: titel}): elke titel één keer. Wisselt het bestand niet, dan alleen
// de titel; anders per titel haar jaren ("2021: <titel>", "2022–2025: <titel>"), in de volgorde van het eerste jaar. Een
// titel met " + " (twee bestanden in één jaar) is één tekst.
export function bestandsRegels(perJaar) {
  const perTitel = new Map()
  for (const [jaar, titel] of Object.entries(perJaar || {}).map(([j, t]) => [Number(j), t]).sort((a, b) => a[0] - b[0])) {
    if (!titel) continue
    if (!perTitel.has(titel)) perTitel.set(titel, [])
    perTitel.get(titel).push(jaar)
  }
  if (perTitel.size <= 1) return [...perTitel.keys()]
  return [...perTitel].map(([titel, jaren]) => `${jarenTekst(jaren)}: ${titel}`)
}

// Per dataset de regels uit de bestandskeuze; leeg zonder bestandskeuze (mbo en de andere dashboards).
function bestandsRegelsPerDataset(bestandskeuze) {
  const uit = {}
  for (const [reeks, dataset] of Object.entries(BESTANDSKEUZE_DATASET)) {
    const regels = bestandsRegels(bestandskeuze?.[reeks])
    if (regels.length) uit[dataset] = regels
  }
  return uit
}

// `bestandskeuze`: alleen Mijn instelling (ho) geeft die door (#1340); zonder blijft het bronblok zoals het was.
export function DashboardSources({ sources, bestandskeuze }) {
  if (!sources?.length) return null
  const bestanden = bestandsRegelsPerDataset(bestandskeuze)
  return (
    <div className="dashboard-sources" data-afdruk-kort="">
      <div className="dashboard-sources-title">Bronnen</div>
      <ul className="dashboard-sources-list">
        {sources.map(bron => {
          const label = bronLabel(bron)
          const details = bronDetails(bron)
          const versiecode = bronVersiecode(bron)
          return (
            <li key={`${bron.bron}:${bron.dataset}`}>
              <div>
                {bron.url
                  ? (
                    <a href={bron.url} target="_blank" rel="noopener noreferrer" title={versiecode ? `Versiecode ${versiecode}` : undefined} aria-label={`${label} (opent in een nieuw tabblad)`}>
                      <span>{label}</span>
                    </a>
                  )
                  : <span className="dashboard-sources-naam" title={versiecode ? `Versiecode ${versiecode}` : undefined}>{label}</span>}
                {details.length > 0 && <div className="dashboard-sources-meta">{details.join(' · ')}</div>}
                {/* Een bron die een vermelding verplicht stelt (LCSK, #957): die zin staat er letterlijk. */}
                {bron.vermelding && <div className="dashboard-sources-meta">{bron.vermelding}</div>}
                {/* De DUO-bestanden waaruit de getallen van deze dataset komen, per jaar als het bestand wisselt (#1340). */}
                {bron.bron === 'DUO' && bestanden[bron.dataset]?.map(regel => (
                  <div key={regel} className="dashboard-sources-meta dashboard-sources-bestand">{regel}</div>
                ))}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

// ─── Regiovoorbehoud ─────────────────────────────────────────────────────────
// Regio en provincie volgen één adres per instelling: de hoofdvestiging in het DUO-adressenbestand; vestigingen elders
// tellen niet mee (#744). Besluit op #904 (B): de badges krijgen een sterretje en één noot eronder zegt dat. Zonder adres
// komt de provincie uit de inschrijvingen (`provincie_herkomst` "inschrijvingen") en zegt de noot dat; zonder herkomst
// staat er geen provinciebadge.

const VESTIGINGEN = 'Vestigingen in andere regio\'s tellen niet mee'

// De noot onder de badges, of null als er geen regio- of provinciebadge staat. `vacatures`: het dashboard toont de
// vacatures van CBS (83599NED, #1225), en die gaan over deze provincie.
export function regioNoot({ arbeidsmarktregio, herkomst, vacatures = false }) {
  if (!arbeidsmarktregio && !herkomst) return null
  const vacatureNoot = vacatures && herkomst ? '; vacatures (CBS) gaan over deze provincie' : ''
  if (herkomst === 'inschrijvingen') {
    const regio = arbeidsmarktregio ? 'De regio volgt het adres van de hoofdvestiging bij DUO. ' : ''
    return `* ${regio}DUO heeft voor deze instelling geen adres met een provincie; de provincie is die welke in de DUO-inschrijvingen het vaakst bij de instelling staat. ${VESTIGINGEN}${vacatureNoot}.`
  }
  const wat = arbeidsmarktregio && herkomst ? 'Regio en provincie volgen' : arbeidsmarktregio ? 'De regio volgt' : 'De provincie volgt'
  return `* ${wat} het adres van de hoofdvestiging bij DUO. ${VESTIGINGEN}${vacatureNoot}.`
}

export function RegioBadges({ instelling, provincie, arbeidsmarktregio, herkomst, vacatures, bron }) {
  const metProvincie = Boolean(provincie && herkomst)
  const noot = regioNoot({ arbeidsmarktregio, herkomst: metProvincie ? herkomst : null, vacatures })
  return (
    <div style={{ marginBottom: 20 }} data-afdruk-kort="">
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <span className="meta-badge instelling">{instelling}</span>
        {arbeidsmarktregio && <span className="meta-badge date">Regio {arbeidsmarktregio}*</span>}
        {metProvincie && <span className="meta-badge date">Provincie {provincie}*</span>}
        {bron && <span className="meta-badge date">Bron: {bron}</span>}
      </div>
      {noot && <p className="dashboard-noot db-regionoot" role="note">{noot}</p>}
    </div>
  )
}
