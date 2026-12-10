import { SECTOR_LABELS, sectorKleuren } from './chart-opts'
import { POPULATIE_NATIONAAL } from './shell'

// De rekenregels van het dashboard Landelijk (nationaal/index.jsx), hier zodat de samenvatting (samenvatting.js, #1538)
// met dezelfde regels en dus dezelfde getallen rekent als de tegels en grafieken.

const sectorNaam = s => SECTOR_LABELS[s] || s

// Het mbo deelt in in leerwegen (BOL, BBL), het hbo en wo in sectoren (#1506): de koppen noemen wat er staat.
export function indelingNationaal(populatie) {
  return populatie?.soort === 'mbo'
    ? { enkel: 'leerweg', meer: 'leerwegen', kop: 'Leerweg' }
    : { enkel: 'sector', meer: 'sectoren', kop: 'Sector' }
}

// De noemer van het marktaandeel in woorden (#950): de landelijke sectortotalen lopen over het eigen type, dus een
// universiteit heeft een aandeel in "alle wo-studenten". Zonder type (een oudere payload) de algemene vorm.
export function studentenTekst(populatie) {
  return POPULATIE_NATIONAAL[populatie?.soort] ? `alle ${populatie.soort}-studenten` : 'alle studenten'
}

// Het eigen aandeel per sector in het laatste jaar, aflopend. Een sector zonder eigen of landelijke waarde, of met 0
// eigen ingeschrevenen, valt weg en staat in `weggelaten` (#902). `populatie` noemt de noemer in label en tooltip.
export function buildMarktaandeelPerSector(eigenSectoren, sectorenLandelijk, populatie) {
  if (!eigenSectoren || !sectorenLandelijk) return null
  const sectors = Object.keys(eigenSectoren)
  const jaren = sectors.flatMap(s => Object.keys(eigenSectoren[s]).map(Number))
  if (!jaren.length) return null
  const latestYear = Math.max(...jaren)
  const entries = []
  const weggelaten = []
  for (const s of sectors) {
    const eigen = eigenSectoren[s]?.[latestYear]
    const landelijk = sectorenLandelijk[s]?.[latestYear]
    if (!(eigen > 0) || !(landelijk > 0)) {
      weggelaten.push(sectorNaam(s))
      continue
    }
    entries.push({ sector: s, pct: Math.round((eigen / landelijk) * 1000) / 10 })
  }
  entries.sort((a, b) => b.pct - a.pct)
  if (!entries.length) return null
  const kleuren = sectorKleuren(entries.map(e => e.sector))
  return {
    jaar: latestYear,
    weggelaten,
    data: {
      labels: entries.map(e => sectorNaam(e.sector)),
      datasets: [{
        label: `Aandeel van ${studentenTekst(populatie)} (%)`,
        data: entries.map(e => e.pct),
        backgroundColor: entries.map(e => kleuren.get(e.sector)),
        borderWidth: 0,
        borderRadius: 4,
      }],
    },
  }
}

// De ranking en de posities lopen over de instellingen van het eigen type (#928): "alle 18 universiteiten (wo)".
export function populatieTekst(populatie) {
  const naam = POPULATIE_NATIONAAL[populatie?.soort]
  if (!naam) return 'alle instellingen van hetzelfde type'
  return populatie.n != null ? `alle ${populatie.n} ${naam}` : `alle ${naam}`
}
