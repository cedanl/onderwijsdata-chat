// De vaste samenvatting bovenaan elk dashboard (#1538): 2-3 zinnen uit de cijfers, gemaakt in code, zonder taalmodel.
// Eén pure functie per dashboard, op dezelfde payload en met dezelfde rekenregels als de tegels en grafieken: zo kan
// een zin niet van een tegel verschillen. Geen fetch, geen modelaanroep, geen klok.
//
// Regels voor elke zin:
// - alleen getallen die het dashboard ook toont, met "ten minste" waar de tegel het zegt (isOndergrens);
// - alleen het eerste en het laatste jaar van een reeks, nooit "in alle jaren" (#964);
// - de richting in woorden: meer, minder of gelijk; geen bijvoeglijk oordeel en geen oorzaak;
// - percentages met één decimaal en een komma, zoals de tegels (fmtProcent);
// - ontbreekt een reeks, dan valt haar zin weg: nooit "0" of een lege plek. Hoogstens MAX_ZINNEN zinnen.

import { fmt, fmtProcent } from './getal'
import { sortedEntries, groeiStartjaar, buildSupplyDemandData } from './chart-builders'
import { buildMarktaandeelTrendData } from './charts-markt'
import { isOndergrens, perJaar } from './ondergrens'
import { gebiedTekst, isLandelijk, totaalTekst } from './vergelijking'
import { buildMarktaandeelPerSector, indelingNationaal, studentenTekst } from './landelijk'
import { POPULATIE_NATIONAAL } from './shell'
import { jaarLabel } from '../../../schooljaar'

export const MAX_ZINNEN = 3

const waarde = (dict, jaar) => {
  const v = perJaar(dict, jaar)
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

// De verandering van `start` naar `eind` in procenten, op één decimaal; null zonder geldige basis.
export function veranderingPct(start, eind) {
  if (!(start > 0) || eind == null || !Number.isFinite(eind)) return null
  return Math.round(((eind - start) / start) * 1000) / 10
}

// "4,3% minder dan in 2021/22", "gelijk aan 2021/22". `pct` is al op één decimaal.
function richting(pct, startLabel) {
  if (pct === 0) return `gelijk aan ${startLabel}`
  return `${fmtProcent(Math.abs(pct))}% ${pct > 0 ? 'meer' : 'minder'} dan in ${startLabel}`
}

// "4,3% minder", "gelijk": voor de tweede zin over de vergelijkingsgroep, die naar het jaar van de eerste verwijst.
function richtingKort(pct) {
  if (pct === 0) return 'gelijk'
  return `${fmtProcent(Math.abs(pct))}% ${pct > 0 ? 'meer' : 'minder'}`
}

const tenMinste = actief => (actief ? 'ten minste ' : '')

// Het eerste jaar met een waarde boven 0 en het laatste jaar van een reeks, als [jaar, waarde].
function eersteEnLaatste(dict) {
  const jaren = sortedEntries(dict).filter(([, v]) => typeof v === 'number' && v > 0)
  if (jaren.length < 2) return null
  return [jaren[0].map(Number), jaren.at(-1).map(Number)]
}

const zinnen = lijst => lijst.filter(Boolean).slice(0, MAX_ZINNEN)

// ─── Mijn instelling ─────────────────────────────────────────────────────────

// De ingeschrevenen van het laatste jaar (de tegel van de Kerncijfers) en de verandering sinds het startjaar; daarna
// dezelfde verandering van het regiototaal of landelijke totaal (de tegel onder Instroom en demografie), het aandeel
// in dat totaal (de grafiek "Marktaandeel") en de eerstejaars. Het startjaar is het eerste jaar waarin de eigen
// reeks en het totaal allebei een waarde hebben (groeiStartjaar, zoals de grafieken).
export function samenvattingMijnInstelling(data, instelling) {
  if (!data?.gevonden) return []
  const naam = instelling || data.instelling
  const perioden = data.perioden || {}
  const bm = data.benchmark || {}
  const od = data.onderdrukt || {}
  const landelijk = isLandelijk(bm)
  const inges = data.ingeschrevenen
  const totaal = bm.totaal_regio
  const jaar = j => jaarLabel(j, perioden.ingeschrevenen)

  const laatste = sortedEntries(inges).at(-1)
  const eindjaar = laatste ? Number(laatste[0]) : null
  const eind = laatste ? waarde(inges, eindjaar) : null
  const startjaar = groeiStartjaar(totaal ? [inges, totaal] : [inges])
  const eigenPct = startjaar != null && startjaar !== eindjaar ? veranderingPct(waarde(inges, startjaar), eind) : null

  const eerste = eind != null && eigenPct != null
    ? `${naam} had in ${jaar(eindjaar)} ${tenMinste(isOndergrens(od.ingeschrevenen, eindjaar))}${fmt(eind)} ingeschrevenen, ${richting(eigenPct, jaar(startjaar))}.`
    : null

  const totaalPct = eerste && totaal ? veranderingPct(waarde(totaal, startjaar), waarde(totaal, eindjaar)) : null
  const groep = totaalPct != null ? `Het ${totaalTekst(landelijk)}: ${richtingKort(totaalPct)}.` : null

  const markt = buildMarktaandeelTrendData(data)
  const aandelen = markt
    ? markt.labels.map((label, i) => [label, markt.datasets[0].data[i]]).filter(([, v]) => v != null)
    : []
  let aandeel = null
  if (aandelen.length >= 2) {
    const [[vanLabel, van], [totLabel, tot]] = [aandelen[0], aandelen.at(-1)]
    aandeel = van === tot
      ? `Het aandeel in ${gebiedTekst(landelijk)} was in ${vanLabel} en in ${totLabel} gelijk: ${fmtProcent(tot)}%.`
      : `Het aandeel in ${gebiedTekst(landelijk)} ging van ${fmtProcent(van)}% in ${vanLabel} naar ${fmtProcent(tot)}% in ${totLabel}.`
  }

  const ej = eersteEnLaatste(data.eerstejaars)
  let eerstejaars = null
  if (ej) {
    const [[ejStart, ejVan], [ejEind, ejTot]] = ej
    const pct = veranderingPct(ejVan, ejTot)
    const ejJaar = j => jaarLabel(j, perioden.eerstejaars)
    if (pct != null) eerstejaars = `Eerstejaars: ${tenMinste(isOndergrens(od.eerstejaars, ejEind))}${fmt(ejTot)} in ${ejJaar(ejEind)}, ${richting(pct, ejJaar(ejStart))}.`
  }

  return zinnen([eerste, groep, aandeel, eerstejaars])
}

// ─── Landelijk ───────────────────────────────────────────────────────────────

// De plaats in de landelijke ranking (de tabel "Landelijke ranking") en het grootste eigen aandeel per sector of
// leerweg (de grafiek "Marktaandeel per sector").
export function samenvattingNationaal(data, instelling) {
  if (!data?.gevonden) return []
  const naam = instelling || data.instelling
  const alle = data.alle_instellingen || []
  const plaats = alle.findIndex(i => String(i.naam).toLowerCase() === String(naam).toLowerCase())
  const populatie = data.populatie || {}
  const groepNaam = POPULATIE_NATIONAAL[populatie.soort]
  let ranking = null
  if (plaats >= 0 && groepNaam && typeof alle[plaats].ingeschrevenen === 'number') {
    const eigen = alle[plaats]
    const n = populatie.n ?? alle.length
    ranking = `${naam} staat met ${tenMinste(eigen.onderdrukt > 0)}${fmt(eigen.ingeschrevenen)} ingeschrevenen op plaats ${plaats + 1} van ${fmt(n)} ${groepNaam}.`
  }

  const indeling = indelingNationaal(populatie)
  const markt = buildMarktaandeelPerSector(data.eigen_sectoren, data.sectoren_landelijk, populatie)
  let aandeel = null
  if (markt?.data?.labels?.length) {
    const sector = markt.data.labels[0]
    const pct = markt.data.datasets[0].data[0]
    aandeel = `Het grootste eigen aandeel is ${sector}: ${fmtProcent(pct)}% van ${studentenTekst(populatie)} in die ${indeling.enkel} (${jaarLabel(markt.jaar, data.perioden?.ingeschrevenen)}).`
  }
  return zinnen([ranking, aandeel])
}

// ─── Arbeidsmarkt ────────────────────────────────────────────────────────────

// De sector met de meeste gediplomeerden (de grafiek "Gediplomeerden en vacatures per sector") en de openstaande
// vacatures in de provincie (de tegel onder "Vacatureaanbod in de provincie", uit de regiolading). Geen zin met een
// label als schaarste of overaanbod: die oordelen staan in de grafiek met hun uitleg, niet in een samenvatting.
export function samenvattingArbeidsmarkt(matchData, regioData) {
  const uit = []
  if (matchData?.gevonden) {
    const aanbod = buildSupplyDemandData(
      matchData.gediplomeerden_per_sector, matchData.vacatures_per_sector, matchData.onderdrukt?.gediplomeerden_per_sector,
    )
    if (aanbod?.labels?.length) {
      const reeks = aanbod.datasets[0]
      const jaren = matchData.aanbod_vraag_duiding?.diplomajaren
      const periode = jaren?.length ? ` (diplomajaren ${jaren.length === 1 ? jaren[0] : `${jaren[0]} tot en met ${jaren.at(-1)}`})` : ''
      uit.push(`De meeste gediplomeerden per jaar zijn er in ${aanbod.labels[0]}: gemiddeld ${tenMinste(reeks.ondergrens?.[0])}${fmt(reeks.data[0])}${periode}.`)
    }
  }
  const vac = regioData?.vacatureaanbod
  if (vac?.bedrijfstakken && Object.keys(vac.bedrijfstakken).length && typeof vac.totaal === 'number' && vac.periode) {
    const provincie = vac.provincie || regioData.provincie
    if (provincie) uit.push(`In ${provincie} stonden in ${vac.periode} ${fmt(vac.totaal)} vacatures open (CBS${vac.voorlopig ? ', voorlopig' : ''}).`)
  }
  return zinnen(uit)
}

// ─── Opleidingen ─────────────────────────────────────────────────────────────

const aantal = (n, enkel, meer) => `${fmt(n)} ${n === 1 ? enkel : meer}`

// De tegels van het overzicht: tellingen, geen gemiddelde en geen rangorde (LCSK, #1486).
export function samenvattingOpleidingen(data) {
  const a = data?.aantallen
  if (!a || typeof a.opleidingen !== 'number' || typeof a.vormen !== 'number') return []
  const fixus = typeof a.numerus_fixus === 'number'
    ? `; ${a.numerus_fixus === 0 ? 'geen' : fmt(a.numerus_fixus)} met numerus fixus`
    : ''
  const eerste = `${aantal(a.opleidingen, 'opleiding', 'opleidingen')} in ${aantal(a.vormen, 'vorm', 'vormen')} in de Studiekeuzedatabase${fixus}.`
  let nse = null
  if (typeof a.met_nse === 'number' && a.vormen > 0) {
    nse = a.met_nse === 0
      ? `Geen van de ${aantal(a.vormen, 'vorm', 'vormen')} heeft een NSE-oordeel.`
      : `${fmt(a.met_nse)} van de ${aantal(a.vormen, 'vorm', 'vormen')} ${a.met_nse === 1 ? 'heeft' : 'hebben'} een NSE-oordeel.`
  }
  return zinnen([eerste, nse])
}
