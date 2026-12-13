import TabelScroll from '../../TabelScroll'
import { fmt } from './getal'
import { SectionHeader, ChartCard } from './shell'
import { groeiStartjaar, groeiPct } from './chart-builders'
import { Grafiek } from './grafiek'
import { oordeelKleur } from './chart-opts'
import { perJaar } from './ondergrens'
import { gebiedTekst, isLandelijk } from './vergelijking'
import { jaarLabel } from '../../../schooljaar'

// ─── Peer chart components ────────────────────────────────────────────────────

// De ondertitel krijgt het startjaar van de groei uit de data (#903): `subtitle(startjaar)`.
export function BenchmarkLineChart({ title, subtitle, data, indexOpts }) {
  if (!data) return null
  const { startjaar, ...lineData } = data
  return (
    <ChartCard title={title} subtitle={subtitle(startjaar)}>
      <Grafiek soort="line" data={lineData} options={indexOpts} hoogte={220} eenheidInKop />
    </ChartCard>
  )
}

export function PeerLinesChart({ title, subtitle, data, opts }) {
  if (!data) return null
  const { startjaar, ...lineData } = data
  return (
    <ChartCard title={title} subtitle={subtitle(startjaar)}>
      <Grafiek soort="line" data={lineData} options={opts} hoogte={240} eenheidInKop />
    </ChartCard>
  )
}

export function PeersTable({ data, instelling, dark }) {
  if (!data?.benchmark?.peers?.ingeschrevenen) return null
  const peers = data.benchmark.peers.ingeschrevenen
  const lastJaar = data.laatste_jaar
  const jaar = j => jaarLabel(j, data.perioden?.ingeschrevenen)

  // De ene groeiregel van chart-builders (#903): hetzelfde startjaar als de lijnen en de groeiranking.
  const commonStart = groeiStartjaar([data.ingeschrevenen || {}, ...Object.values(peers)])
  const groei = dict => groeiPct(dict, commonStart, lastJaar)

  // Eén jaar voor iedereen (#927, zoals de marktpositie): een peer zonder cijfers in het laatste jaar staat onderaan
  // zonder getal, in plaats van stil met zijn eigen laatste jaar.
  const rows = []
  const zonderJaar = []
  const ownVal = perJaar(data.ingeschrevenen, lastJaar)
  if (ownVal) rows.push({ naam: instelling, val: ownVal, groei: groei(data.ingeschrevenen || {}), eigen: true })

  for (const [naam, jaarData] of Object.entries(peers)) {
    const val = perJaar(jaarData, lastJaar)
    if (val) rows.push({ naam, val, groei: groei(jaarData), eigen: false })
    else zonderJaar.push(naam)
  }

  if (rows.length < 2) return null
  rows.sort((a, b) => b.val - a.val)
  // Peers zonder één waarde boven 0 tellen niet mee in het gemiddelde, maar horen wel bij de regio (#925).
  for (const naam of new Set([...zonderJaar, ...(data.benchmark.geen_gegevens?.ingeschrevenen ?? [])])) {
    rows.push({ naam, val: null, groei: null, eigen: false })
  }

  const gebied = gebiedTekst(isLandelijk(data.benchmark))
  const groeiHeader = commonStart != null ? `Groei (${jaar(commonStart)}–${jaar(lastJaar)})` : 'Groei'

  return (
    <>
      <SectionHeader
        title="Instellingen in de vergelijking"
        subtitle={`${rows.length} instellingen in ${gebied} — gesorteerd op omvang ingeschrevenen`}
      />
      <div className="chart-card" style={{ padding: 0 }}>
        <TabelScroll label="Instellingen in de vergelijking" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.85rem' }}>
          <caption className="sr-only">Instellingen in de vergelijking in {gebied}, gesorteerd op ingeschrevenen</caption>
          <thead>
            <tr style={{ background: 'var(--gray-50)', borderBottom: '2px solid var(--gray-200)' }}>
              <th scope="col" style={{ textAlign: 'left', padding: '10px 16px', fontWeight: 600, color: 'var(--gray-600)' }}>#</th>
              <th scope="col" style={{ textAlign: 'left', padding: '10px 16px', fontWeight: 600, color: 'var(--gray-600)' }}>Instelling</th>
              <th scope="col" style={{ textAlign: 'right', padding: '10px 16px', fontWeight: 600, color: 'var(--gray-600)' }}>Ingeschrevenen {jaar(lastJaar)}</th>
              <th scope="col" style={{ textAlign: 'right', padding: '10px 16px', fontWeight: 600, color: 'var(--gray-600)' }}>{groeiHeader}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={row.naam} style={{
                borderBottom: '1px solid var(--gray-100)',
                background: row.eigen ? 'var(--blue-50)' : 'transparent',
              }}>
                {/* Het rangnummer van de eigen rij staat op --blue-50; --muted-text haalde daar 4,44:1, --gray-600 ruim 4,5:1. */}
                <td style={{ padding: '9px 16px', color: row.eigen ? 'var(--gray-600)' : 'var(--muted-text)', fontWeight: row.eigen ? 700 : 400 }}>{row.val == null ? '—' : i + 1}</td>
                <td style={{ padding: '9px 16px', color: row.eigen ? 'var(--accent-text)' : 'var(--gray-800, #1F2937)', fontWeight: row.eigen ? 700 : 400 }}>
                  {row.naam}{row.eigen ? ' ★' : ''}
                </td>
                <td style={{ padding: '9px 16px', textAlign: 'right', color: 'var(--gray-800, #1F2937)', fontWeight: row.eigen ? 700 : 400 }}>
                  {row.val == null ? 'geen gegevens' : fmt(row.val)}
                </td>
                <td style={{ padding: '9px 16px', textAlign: 'right', fontWeight: row.eigen ? 700 : 400, color: row.groei == null ? 'var(--muted-text)' : oordeelKleur(row.groei >= 0 ? 'goed' : 'slecht', dark) }}>
                  {row.groei == null ? '—' : `${row.groei >= 0 ? '+' : ''}${fmt(row.groei)}%`}
                </td>
              </tr>
            ))}
          </tbody>
        </TabelScroll>
      </div>
    </>
  )
}
