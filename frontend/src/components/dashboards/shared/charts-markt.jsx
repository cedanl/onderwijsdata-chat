import { horizontalBarOpts, darkColors, benchmarkColor, DAAL_KLEUR, staafHoogte } from './chart-opts'
import { COLOR_EIGEN, COLOR_DIPLOM } from '../../../constants'
import { ChartCard } from './shell'
import { groeiStartjaar, groeiPct } from './chart-builders'
import { Grafiek } from './grafiek'
import { WeggelatenNoot, perJaar } from './ondergrens'
import { fmt } from './getal'
import { asJaar, jaarLabel } from '../../../schooljaar'
import { gebiedTekst, totaalTekst } from './vergelijking'

// ─── Marktaandeel trend & Instroom ratio ─────────────────────────────────────

// Het aandeel van de eigen instelling in het regiototaal, dat haar zelf meetelt (`totaal_regio`, #951): e / (e + t). t telt
// elke andere instelling van het type in de trede, ook onder de omvangsdrempel van de vergelijking (#1339).
export function buildMarktaandeelTrendData(data) {
  if (!data?.ingeschrevenen || !data?.benchmark?.totaal_regio) return null
  const eigen = data.ingeschrevenen
  const totaal = data.benchmark.totaal_regio
  const jaren = Object.keys(eigen)
    .filter(j => (totaal[j] ?? totaal[Number(j)]) != null)
    .sort((a, b) => a - b)
  if (jaren.length < 2) return null
  const values = jaren.map(j => {
    const e = eigen[j] ?? eigen[Number(j)]
    const t = totaal[j] ?? totaal[Number(j)]
    return t > 0 ? Math.round((e / t) * 1000) / 10 : null
  })
  return {
    labels: jaren.map(j => asJaar(j, data.perioden?.ingeschrevenen)),
    datasets: [{
      label: 'Marktaandeel %',
      data: values,
      borderColor: COLOR_EIGEN,
      backgroundColor: COLOR_EIGEN + '18',
      fill: true,
      tension: 0.3,
      pointRadius: 4,
      borderWidth: 2.5,
    }],
  }
}

export function buildInstroomRatioData(data) {
  if (!data?.eerstejaars || !data?.ingeschrevenen) return null
  const jaren = Object.keys(data.eerstejaars)
    .filter(j => (data.ingeschrevenen[j] ?? data.ingeschrevenen[Number(j)]) != null)
    .sort((a, b) => a - b)
  if (jaren.length < 2) return null
  const values = jaren.map(j => {
    const ej = data.eerstejaars[j] ?? data.eerstejaars[Number(j)]
    const ig = data.ingeschrevenen[j] ?? data.ingeschrevenen[Number(j)]
    return ig > 0 ? Math.round((ej / ig) * 1000) / 10 : null
  })
  return {
    labels: jaren.map(j => asJaar(j, data.perioden?.eerstejaars)),
    datasets: [{
      label: 'Eerstejaars %',
      data: values,
      borderColor: COLOR_DIPLOM,
      backgroundColor: COLOR_DIPLOM + '18',
      fill: true,
      tension: 0.3,
      pointRadius: 4,
      borderWidth: 2.5,
    }],
  }
}

function _ratioLineOpts(dark, tooltipLabel) {
  const { tick, grid } = darkColors(dark)
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: { callbacks: { label: ctx => ` ${fmt(ctx.raw)}% ${tooltipLabel}` } },
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: tick } },
      y: {
        min: 0,
        grid: { color: grid },
        ticks: { color: tick, callback: v => `${fmt(v)}%` },
      },
    },
  }
}

export function MarktaandeelTrendChart({ data, dark, landelijk = false }) {
  if (!data) return null
  return (
    <ChartCard
      title="Marktaandeel over tijd"
      subtitle={`% van het ${totaalTekst(landelijk)} ingeschrevenen — verliest of wint de instelling terrein?`}
    >
      <Grafiek soort="line" data={data} options={_ratioLineOpts(dark, '')} hoogte={200} />
    </ChartCard>
  )
}

// Eén ondertitel voor mbo en ho; "(HO)" staat er alleen bij ho (#918).
export function instroomRatioOndertitel(type) {
  return `Eerstejaars als % van alle ingeschrevenen${type === 'mbo' ? '' : ' (hoger onderwijs)'} — komen er genoeg nieuwe studenten bij?`
}

export function InstroomRatioChart({ data, dark, type }) {
  if (!data) return null
  return (
    <ChartCard
      title="Aandeel eerstejaars"
      subtitle={instroomRatioOndertitel(type)}
    >
      <Grafiek soort="line" data={data} options={_ratioLineOpts(dark, '')} hoogte={200} />
    </ChartCard>
  )
}

// ─── Marktaandeel & Groei helpers ───────────────────────────────────────────

// Eén jaar voor iedereen, het laatste jaar van de eigen instelling, zoals de ratio van #927: een peer zonder cijfers in
// dat jaar valt weg en staat in `weggelaten`, in plaats van stil zijn eigen laatste jaar te lenen.
export function buildMarktaandeelData(data, instelling, dark) {
  if (!data?.ingeschrevenen || !data?.benchmark?.peers?.ingeschrevenen) return null
  const jaar = data.laatste_jaar
  const entries = []
  const weggelaten = []

  const ownVal = perJaar(data.ingeschrevenen, jaar)
  if (ownVal != null) entries.push({ naam: instelling, waarde: ownVal, eigen: true })

  for (const [naam, jaarData] of Object.entries(data.benchmark.peers.ingeschrevenen)) {
    const val = perJaar(jaarData, jaar)
    if (val != null) entries.push({ naam, waarde: val, eigen: false })
    else weggelaten.push(naam)
  }

  if (entries.length < 2) return null
  entries.sort((a, b) => b.waarde - a.waarde)

  return {
    jaar,
    soort: data.perioden?.ingeschrevenen,
    weggelaten,
    labels: entries.map(e => e.naam),
    datasets: [{
      label: 'Ingeschrevenen',
      data: entries.map(e => e.waarde),
      backgroundColor: entries.map(e => e.eigen ? COLOR_EIGEN : benchmarkColor(dark)),
      borderRadius: 4,
    }],
  }
}

// Groei per instelling met de ene groeiregel van chart-builders (#903): hetzelfde startjaar als de lijnen en de tabel.
export function buildGroeiRankingData(data, instelling, dark) {
  if (!data?.ingeschrevenen || !data?.benchmark?.peers?.ingeschrevenen) return null
  const peers = data.benchmark.peers.ingeschrevenen
  const startjaar = groeiStartjaar([data.ingeschrevenen, ...Object.values(peers)])
  const eindjaar = data.laatste_jaar

  const entries = []
  const g = groeiPct(data.ingeschrevenen, startjaar, eindjaar)
  if (g != null) entries.push({ naam: instelling, groei: g, eigen: true })

  for (const [naam, jaarData] of Object.entries(peers)) {
    const pg = groeiPct(jaarData, startjaar, eindjaar)
    if (pg != null) entries.push({ naam, groei: pg, eigen: false })
  }

  if (entries.length < 2) return null
  entries.sort((a, b) => b.groei - a.groei)

  return {
    startjaar,
    eindjaar,
    soort: data.perioden?.ingeschrevenen,
    labels: entries.map(e => e.naam),
    datasets: [{
      label: 'Groei (%)',
      data: entries.map(e => e.groei),
      backgroundColor: entries.map(e =>
        e.eigen ? COLOR_EIGEN : e.groei >= 0 ? benchmarkColor(dark) : DAAL_KLEUR
      ),
      borderRadius: 4,
    }],
  }
}


export function MarktaandeelChart({ data, dark, landelijk = false }) {
  if (!data) return null
  const { jaar: jaartal, soort, weggelaten, ...barData } = data
  const jaar = jaarLabel(jaartal, soort)
  const h = staafHoogte(barData.labels, { minimum: 200 })
  return (
    <ChartCard
      title={`Marktpositie ${jaar}`}
      subtitle={`Totaal ingeschrevenen per instelling in ${gebiedTekst(landelijk)} (eigen instelling blauw)`}
    >
      <Grafiek soort="bar" data={barData} options={horizontalBarOpts(dark)} hoogte={h} categorie="Instelling" />
      <WeggelatenNoot namen={weggelaten} reden={`geen cijfers over ${jaar}`} />
    </ChartCard>
  )
}

export function GroeiRankingChart({ data, dark }) {
  if (!data) return null
  const { startjaar: van, eindjaar: tot, soort, ...barData } = data
  const startjaar = jaarLabel(van, soort)
  const eindjaar = jaarLabel(tot, soort)
  const h = staafHoogte(barData.labels, { minimum: 200 })
  return (
    <ChartCard
      title={`Groei ingeschrevenen ${startjaar}–${eindjaar}`}
      subtitle={`% verandering van ${startjaar} tot ${eindjaar}, voor elke instelling vanaf hetzelfde jaar (eigen instelling blauw, daling rood)`}
    >
      <Grafiek soort="bar" data={barData} options={horizontalBarOpts(dark, '%')} hoogte={h} categorie="Instelling" />
    </ChartCard>
  )
}
