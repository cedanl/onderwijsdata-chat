// De vacatures van de arbeidsmarktdashboards komen sinds #1225 uit CBS-tabel 83599NED: openstaande vacatures per
// kwartaal, per provincie en per bedrijfstak (een sectie van de SBI), licentie CC BY 4.0. Tot #1225 was dat UWV Open
// Match, een momentopname van mei 2023. Elk onderdeel dat de vacatures gebruikt, noemt bron en kwartaal uit de payload
// en zegt "voorlopig" waar CBS dat zegt; de frontend rekent niets zelf uit. Kwartalen, jaren en de koppeltabel van de
// grafiek gediplomeerden en vacatures per sector komen uit `aanbod_vraag_duiding` (data/dashboards/arbeidsmarktmatch.py).

import { langeDatum } from './datum'

export const CBS_VACATURES = 'https://opendata.cbs.nl/#/CBS/nl/dataset/83599NED/table'
export const CBS_LICENTIE = 'CC BY 4.0'

// De ouderdom in woorden, met dezelfde regel als de backend (`ouderdom_tekst` in data/arbeidsmarkt.py): onder een maand
// "minder dan een maand", dan maanden, vanaf 12 maanden jaren met "ruim" als er maanden over zijn (42 → "ruim 3 jaar").
// Zonder ouderdom in de payload null.
export function ouderdomTekst(maanden) {
  if (maanden == null || !Number.isFinite(Number(maanden))) return null
  const m = Number(maanden)
  if (m < 1) return 'minder dan een maand'
  if (m < 12) return `${m} ${m === 1 ? 'maand' : 'maanden'}`
  return `${m % 12 ? 'ruim ' : ''}${Math.floor(m / 12)} jaar`
}

// "CBS 83599NED, 2026 3e kwartaal, voorlopig": voor ondertitels die de vacatures noemen. Zonder periode (CBS laadde
// niet) alleen de tabel.
export function cbsBron(periode, voorlopig) {
  return ['CBS 83599NED', periode, periode && voorlopig ? 'voorlopig' : null].filter(Boolean).join(', ')
}

// [2023, 2024, 2025] → "2023 tot en met 2025"; één jaar is dat jaar; geen jaren is null.
export function jarenTekst(jaren) {
  if (!jaren?.length) return null
  return jaren.length === 1 ? String(jaren[0]) : `${jaren[0]} tot en met ${jaren[jaren.length - 1]}`
}

function ExterneLink({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" aria-label={`${children} (opent in een nieuw tabblad)`}>
      {children}
    </a>
  )
}

// De bronregel boven elk onderdeel met vacatures: tabel (met link), licentie en kwartaal, en "voorlopig" als CBS dat
// zegt. `gemiddelde`: de periode is een gemiddelde over meer kwartalen (de match). Is het laatste kwartaal meer dan 12
// maanden oud (zegt de payload), dan is de regel een waarschuwing, zoals tot #1225 bij de stand van UWV.
export function VacatureBron({ periode, voorlopig, gemiddelde = false, ouderdomMaanden, verouderd }) {
  const ouderdom = ouderdomTekst(ouderdomMaanden)
  return (
    <div className={verouderd ? 'db-vacaturebron db-momentopname--verouderd' : 'db-vacaturebron'} role="note">
      <p>
        Vacatures: <ExterneLink href={CBS_VACATURES}>CBS-tabel 83599NED</ExterneLink>, openstaande vacatures per
        bedrijfstak (licentie {CBS_LICENTIE}), {periode ? `${gemiddelde ? 'gemiddeld over ' : ''}${periode}` : 'periode onbekend'}.
        {periode && voorlopig && ' CBS noemt deze cijfers voorlopig: ze kunnen nog wijzigen.'}
      </p>
      {verouderd && ouderdom && (
        <p>
          <strong>Verouderd:</strong> het laatste kwartaal is {ouderdom} oud; CBS heeft de tabel sindsdien niet bijgewerkt.
        </p>
      )}
    </div>
  )
}

// Onder de grafiek gediplomeerden en vacatures per sector: dat een vacature bij de bedrijfstak van de werkgever telt, en
// waar de koppeling van bedrijfstakken aan sectoren vandaan komt (`aanbod_vraag_duiding.koppeltabel`, #1284). Feiten,
// geen oordeel per sector (#1541).
export function KoppeltabelNoot({ koppeltabel }) {
  if (!koppeltabel) return null
  const bijgewerkt = koppeltabel.bijgewerkt ? ` (bijgewerkt op ${langeDatum(koppeltabel.bijgewerkt)})` : ''
  return (
    <p className="dashboard-noot db-koppeltabel" role="note" style={{ fontSize: '12.5px', color: 'var(--muted-text)', margin: '8px 0 0' }}>
      Een vacature telt bij de bedrijfstak van de werkgever, niet bij het beroep. Welke bedrijfstakken bij een sector
      horen, staat in een koppeltabel van deze app{bijgewerkt}.{koppeltabel.herkomst && ` ${koppeltabel.herkomst}`}
    </p>
  )
}
