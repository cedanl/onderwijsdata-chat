import TabelScroll from '../../TabelScroll'
import { COLOR_EIGEN } from '../../../constants'
import { useDarkMode } from './hooks'
import { fmt } from './getal'
import { SectionHeader, ChartCard, ROA_AIS, roaEditie, roaSis } from './shell'
import { Grafiek } from './grafiek'
import { darkColors, horizontalBarOpts, oordeelKleur, TIK_LIGGEND, categorieTicks, staafHoogte } from './chart-opts'
import { VacatureBron, cbsBron } from './vacatures'
import { WeggelatenNoot } from './ondergrens'
import { ROA_PER_SECTOR } from '../../../dashboardNamen'

// ─── Arbeidsmarkt chart components ───────────────────────────────────────────

// "ROA, SIS 2025, editie 2026": het ROA-onderdeel met de editie uit het bronblok van de payload (#904, #1091); zonder
// bronblok alleen "ROA".
const roaNaam = (onderdeel, data) => ['ROA', onderdeel, roaEditie(data?.bronnen)].filter(Boolean).join(', ')

// Uit het palet: 3:1 tegen de kaart in beide thema's (#905).
const _ROA_INDICATORS = [
  { key: 'werkloosheid', label: 'Werkloos', color: '#EF4444' },
  { key: 'vast dienstverband', label: 'Vast dienstverband', color: '#0D9488' },
  { key: 'buiten de vakrichting', label: 'Buiten vakrichting', color: '#D97706' },
]

// Of de ROA-secties en het vacatureaanbod hun kop tonen (voor de inhoudsopgave, #1539): dezelfde regels als hieronder.
export const heeftRoa = data => Object.keys(data?.arbeidsmarkt_roa || {}).length > 0
export const heeftPrognose = data => Object.keys(data?.arbeidsmarkt_prognose || {}).length > 0
export const heeftVacatureaanbod = data => Object.keys(data?.vacatureaanbod?.bedrijfstakken || {}).length > 0

export function RoaSection({ data, dark, sectieId }) {
  if (!heeftRoa(data)) return null
  const roa = data.arbeidsmarkt_roa

  const niveaus = Object.keys(roa)
  const chartData = {
    labels: niveaus,
    datasets: _ROA_INDICATORS.map(ind => ({
      label: ind.label,
      data: niveaus.map(n => roa[n]?.[ind.key] ?? null),
      backgroundColor: ind.color,
      borderWidth: 0,
      borderRadius: 3,
    })),
  }
  const { tick, grid, label } = darkColors(dark)
  const allValues = _ROA_INDICATORS.flatMap(ind => niveaus.map(n => roa[n]?.[ind.key] ?? 0))
  const maxVal = Math.max(...allValues.filter(v => v != null && v > 0), 0)
  const suggestedMax = Math.ceil((maxVal * 1.1) / 10) * 10 || 50
  const opts = {
    indexAxis: 'y',
    responsive: true,
    maintainAspectRatio: false,
    interaction: TIK_LIGGEND,
    plugins: {
      legend: {
        display: true, position: 'top',
        labels: { color: label, boxWidth: 14 },
      },
      tooltip: { callbacks: { label: ctx => ` ${fmt(ctx.raw)}%` } },
    },
    scales: {
      x: {
        suggestedMax,
        grid: { color: grid },
        ticks: { color: tick, callback: v => `${fmt(v)}%` },
      },
      y: { grid: { display: false }, ticks: categorieTicks(tick) },
    },
  }
  const h = staafHoogte(niveaus, { perRij: 72 })

  return (
    <>
      <SectionHeader
        id={sectieId}
        title="Landelijk referentiekader (ROA)"
        subtitle={`Landelijke gemiddelden per opleidingsniveau — niet specifiek voor deze instelling (${roaNaam(roaSis(data?.bronnen), data)})`}
      />
      <ChartCard>
        <Grafiek soort="bar" data={chartData} options={opts} hoogte={h} titel="Landelijk referentiekader (ROA)" categorie="Niveau" />
        <div className="db-noot">
          Landelijk gemiddelde — niet specifiek voor deze instelling of regio
        </div>
      </ChartCard>
    </>
  )
}

// Het oordeel achter een typering; de kleur ervan haalt 4,5:1 als tekst in beide thema's (#905). De tekst zelf blijft
// staan, dus de kleur is een extra, geen enige drager.
const _TYPERING_OORDEEL = {
  'goed': 'goed', 'zeer goed': 'goed',
  'redelijk': 'gemiddeld', 'matig': 'matig',
  'slecht': 'slecht', 'zeer slecht': 'slecht',
  'hoog': 'goed', 'zeer hoog': 'goed', 'erg hoog': 'goed',
  'gemiddeld': 'gemiddeld',
  'laag': 'matig', 'zeer laag': 'slecht', 'erg laag': 'slecht',
  'geen': 'neutraal',
}

const _PROGNOSE_LABELS = {
  'ITA toekomstige arbeidsmarktsituatie in 2030': 'Arbeidsmarktperspectief 2030',
  'verwachte baanopeningen tot 2030': 'Verwachte baanopeningen',
  'verwachte instroom van schoolverlaters tot 2030': 'Verwachte instroom schoolverlaters',
}

// Een typering ("matig") in de kleur van haar oordeel, een aantal (de baanopeningen en de instroom van schoolverlaters,
// #951) als getal; zonder waarde een streepje.
function PrognoseWaarde({ waarde, dark }) {
  if (waarde == null || waarde === '') return '—'
  if (typeof waarde === 'number') return fmt(waarde)
  const oordeel = _TYPERING_OORDEEL[String(waarde).toLowerCase()]
  const color = oordeel ? oordeelKleur(oordeel, dark) : 'var(--muted-text)'
  return <span style={{ color, fontWeight: 600 }}>{waarde}</span>
}

export function PrognoseSection({ data, sectieId }) {
  const dark = useDarkMode()
  if (!heeftPrognose(data)) return null
  const prognose = data.arbeidsmarkt_prognose
  const niveaus = Object.keys(prognose)
  return (
    <>
      <SectionHeader
        id={sectieId}
        title="Arbeidsmarktprognose tot 2030 (ROA)"
        subtitle="Landelijke verwachtingen per opleidingsniveau — niet specifiek voor deze instelling of regio"
      />
      <ChartCard>
        <TabelScroll label="Arbeidsmarktprognose tot 2030" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.85rem' }}>
            <caption className="sr-only">Arbeidsmarktprognose tot 2030 per opleidingsniveau (ROA)</caption>
            <thead>
              <tr style={{ borderBottom: '2px solid var(--gray-200)' }}>
                <th scope="col" style={{ textAlign: 'left', padding: '6px 8px', fontWeight: 600 }}>Niveau</th>
                {Object.values(_PROGNOSE_LABELS).map(label => (
                  <th key={label} scope="col" style={{ textAlign: 'center', padding: '6px 8px', fontWeight: 600 }}>{label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {niveaus.map(niveau => (
                <tr key={niveau} style={{ borderBottom: '1px solid var(--gray-100)' }}>
                  <th scope="row" style={{ textAlign: 'left', padding: '6px 8px', fontWeight: 500 }}>{niveau}</th>
                  {Object.keys(_PROGNOSE_LABELS).map(key => {
                    const waarde = prognose[niveau]?.[key]
                    return (
                      <td key={key} style={{ textAlign: 'center', padding: '6px 8px' }}>
                        <PrognoseWaarde waarde={waarde} dark={dark} />
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </TabelScroll>
          <div className="db-noot">
            Landelijk gemiddelde — niet specifiek voor deze instelling of regio · {roaNaam(ROA_AIS, data)}
          </div>
        </ChartCard>
    </>
  )
}

// ─── Het oordeel van ROA per opleidingssector (#1541) ────────────────────────
// Het dashboard leidt zelf geen oordeel af: dit is de ITA-typering 2030 van ROA per sector en subsector, in de regio van
// de instelling en landelijk, uit `roa_per_sector` (data/dashboards/roa.py, roa_per_sector). De typering staat er als woord,
// in de kleur van haar oordeel (PrognoseWaarde, 4,5:1); een rij zonder regionaal cijfer laat de backend weg.

// "arbeidsmarktregio Twente", "provincie Overijssel" of "Nederland": de regio zoals de bronregel en de kolom haar noemen.
export function roaRegioNaam(roa) {
  if (!roa?.regio) return null
  return roa.regiotype === 'arbeidsmarktregio' ? `arbeidsmarktregio ${roa.regio}` : roa.regio
}

// Waarom de tabel niet de arbeidsmarktregio toont (`terugval`): ROA heeft daar geen typering per sector, of de regio van
// de instelling is onbekend. Null zonder terugval.
export function roaTerugvalTekst(roa) {
  if (!roa?.terugval) return null
  const waar = roa.arbeidsmarktregio
    ? `ROA geeft geen typering per sector voor de arbeidsmarktregio ${roa.arbeidsmarktregio}`
    : 'De arbeidsmarktregio van deze instelling is onbekend'
  return roa.terugval === 'provincie'
    ? `${waar}; de tabel toont daarom de ${roaRegioNaam(roa)}.`
    : `${waar}, en ook niet voor de provincie; de tabel toont daarom alleen Nederland.`
}

const celStijl = { textAlign: 'center', padding: '6px 8px' }

function KaleTabel({ label: _label, children, ...props }) {
  return <table {...props}>{children}</table>
}

// `alleenKijken` (de galerijkaart): een gewone tabel, zonder de focusbare scrollbox van TabelScroll; de kaart is inert.
export function RoaSectorSection({ data, alleenKijken = false, sectieId }) {
  const dark = useDarkMode()
  const Tabel = alleenKijken ? KaleTabel : TabelScroll
  const roa = data?.roa_per_sector
  if (!roa?.rijen?.length) return null
  const regionaal = roa.regio !== 'Nederland'
  const regio = roaRegioNaam(roa)
  const niveaus = [...new Set(roa.rijen.map(r => r.niveau))]
  const terugval = roaTerugvalTekst(roa)
  const bron = [`ROA ${ROA_AIS}`, roa.editie && `editie ${roa.editie}`].filter(Boolean).join(', ')
  return (
    <>
      <SectionHeader
        id={sectieId}
        title={ROA_PER_SECTOR}
        subtitle={`Typering van ROA per opleidingssector, ${regionaal ? `${regio} en Nederland` : 'Nederland'}`}
      />
      <ChartCard>
        <p className="db-roa-bron" role="note">Bron: {bron}; regio: {regionaal ? `${regio} en Nederland` : 'Nederland'}.</p>
        {terugval && <p className="db-roa-terugval" role="note">{terugval}</p>}
        <Tabel label={ROA_PER_SECTOR} className="db-roa-sector" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.85rem' }}>
          <caption className="sr-only">{`${ROA_PER_SECTOR}, ${regionaal ? `${regio} en Nederland` : 'Nederland'}`}</caption>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--gray-200)' }}>
              <th scope="col" style={{ textAlign: 'left', padding: '6px 8px', fontWeight: 600 }}>Opleidingssector</th>
              {regionaal && <th scope="col" style={{ ...celStijl, fontWeight: 600 }}>{roa.regio}</th>}
              <th scope="col" style={{ ...celStijl, fontWeight: 600 }}>Nederland</th>
            </tr>
          </thead>
          {niveaus.map(niveau => (
            <tbody key={niveau}>
              <tr className="db-roa-niveau">
                <th scope="colgroup" colSpan={regionaal ? 3 : 2} style={{ textAlign: 'left', padding: '10px 8px 4px', fontWeight: 700 }}>{niveau}</th>
              </tr>
              {roa.rijen.filter(r => r.niveau === niveau).map(rij => (
                <tr key={rij.naam} className={rij.laag === 'subsector' ? 'db-roa-subsector' : 'db-roa-sectorrij'} style={{ borderBottom: '1px solid var(--gray-100)' }}>
                  <th scope="row" style={{ textAlign: 'left', padding: rij.laag === 'subsector' ? '6px 8px 6px 24px' : '6px 8px', fontWeight: rij.laag === 'subsector' ? 400 : 600 }}>
                    {rij.naam}
                  </th>
                  {regionaal && <td style={celStijl}><PrognoseWaarde waarde={rij.typering_regio} dark={dark} /></td>}
                  <td style={celStijl}><PrognoseWaarde waarde={rij.typering_nederland} dark={dark} /></td>
                </tr>
              ))}
            </tbody>
          ))}
        </Tabel>
        <div className="db-noot">
          Dit is het oordeel van ROA per opleidingssector, niet per instelling. ROA typeert de verwachte
          arbeidsmarktsituatie in 2030 voor schoolverlaters, van zeer goed tot zeer slecht. Een subsector staat
          ingesprongen onder zijn sector; een sector zonder typering in de regio staat er niet.
        </div>
      </ChartCard>
    </>
  )
}

// Het vacatureaanbod in de provincie (#1225): per bedrijfstak (SBI-sectie) de openstaande vacatures in het laatste
// kwartaal van CBS 83599NED, aflopend, met kwartaal en "voorlopig" uit de payload. Een bedrijfstak zonder cijfer staat
// eronder (`geen_gegevens`), niet als 0. Tot #1225 waren dit de beroepenclusters van UWV Open Match.
export function VacatureSection({ data, provincie, dark, sectieId }) {
  const vac = data?.vacatureaanbod
  if (!heeftVacatureaanbod(data)) {
    return (
      <ChartCard title="Vacatureaanbod in de provincie">
        <p style={{ color: 'var(--gray-500)', fontSize: '.85rem', padding: '8px 0' }}>
          Geen vacaturegegevens beschikbaar{provincie ? ` voor ${provincie}` : ''} in CBS-tabel 83599NED.
        </p>
      </ChartCard>
    )
  }
  const bedrijfstakken = Object.keys(vac.bedrijfstakken)
  const hoogte = staafHoogte(bedrijfstakken, { perRij: 32, minimum: 180 })
  return (
    <>
      <SectionHeader
        id={sectieId}
        title="Vacatureaanbod in de provincie"
        subtitle={`Openstaande vacatures per bedrijfstak — ${cbsBron(vac.periode, vac.voorlopig)}`}
      />
      <VacatureBron periode={vac.periode} voorlopig={vac.voorlopig} ouderdomMaanden={vac.peildatum_ouderdom_maanden} verouderd={vac.verouderd} />
      <div className="kpi-grid" style={{ marginBottom: 12 }}>
        <div className="kpi-card">
          <div className="kpi-card-header">
            <span className="kpi-label">Openstaande vacatures provincie {provincie}</span>
            <div className="kpi-icon" style={{ background: 'var(--blue-50)' }}>
              <svg viewBox="0 0 24 24" fill="none" stroke="#2563EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/></svg>
            </div>
          </div>
          <div className="kpi-value">{vac.totaal != null ? fmt(vac.totaal) : '—'}</div>
          <div className="kpi-trend">alle bedrijfstakken, {vac.periode}{vac.voorlopig ? ' (voorlopig)' : ''}</div>
        </div>
      </div>
      <ChartCard
        title="Openstaande vacatures per bedrijfstak"
        subtitle={`Provincie ${provincie} — een vacature telt bij de bedrijfstak van de werkgever, niet bij het beroep`}
      >
        <Grafiek
          soort="bar"
          hoogte={hoogte}
          categorie="Bedrijfstak"
          data={{
            labels: bedrijfstakken,
            datasets: [{
              label: 'Openstaande vacatures',
              data: Object.values(vac.bedrijfstakken),
              // Eén kleur: de bedrijfstakken staan al op de as, een kleur per staaf zei niets (#905).
              backgroundColor: COLOR_EIGEN,
              borderWidth: 0,
              borderRadius: 4,
            }],
          }}
          options={horizontalBarOpts(dark)}
        />
        <WeggelatenNoot namen={vac.geen_gegevens || []} reden="CBS heeft voor dit kwartaal geen cijfer" />
      </ChartCard>
    </>
  )
}
