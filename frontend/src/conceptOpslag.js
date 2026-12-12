import { STORAGE_CONCEPTEN } from './constants'

// Een vraag die je typt maar nog niet verstuurde, per gesprek bewaard (#1623): na herladen of na een andere pagina
// staat hij weer in het invoerveld van hetzelfde gesprek. Eén map gesprek-id -> tekst. Hij hoort bij het account
// (SESSION_DATA_KEYS): uitloggen, inloggen en het einde van de sessie wissen hem. Kapotte of geblokkeerde opslag
// laat de chat gewoon werken, met een leeg veld.

// Meer dan de gesprekken in de lijst: een concept van een gesprek dat nergens meer staat, verdringt zo niets.
export const MAX_CONCEPTEN = 30

function leesMap() {
  try {
    const map = JSON.parse(localStorage.getItem(STORAGE_CONCEPTEN) || '{}')
    return map && typeof map === 'object' && !Array.isArray(map) ? map : {}
  } catch {
    return {}
  }
}

function bewaarMap(map) {
  try {
    if (Object.keys(map).length) localStorage.setItem(STORAGE_CONCEPTEN, JSON.stringify(map))
    else localStorage.removeItem(STORAGE_CONCEPTEN)
  } catch {
    // Vol of geblokkeerd: het concept blijft alleen in het veld staan.
  }
}

export function leesConcept(id) {
  if (id == null) return ''
  const tekst = leesMap()[String(id)]
  return typeof tekst === 'string' ? tekst : ''
}

export function heeftConcept(id) {
  return leesConcept(id) !== ''
}

// Een leeg concept (alleen spaties ook) haalt zijn ingang weg. Het laatst bewaarde staat achteraan; boven
// MAX_CONCEPTEN gaat het oudste eruit.
export function bewaarConcept(id, tekst) {
  if (id == null) return
  const sleutel = String(id)
  const map = leesMap()
  const had = sleutel in map
  if (!tekst?.trim()) {
    if (had) {
      delete map[sleutel]
      bewaarMap(map)
    }
    return
  }
  if (map[sleutel] === tekst) return
  delete map[sleutel]
  map[sleutel] = tekst
  const sleutels = Object.keys(map)
  for (const oud of sleutels.slice(0, Math.max(0, sleutels.length - MAX_CONCEPTEN))) delete map[oud]
  bewaarMap(map)
}

export function wisConcept(id) {
  bewaarConcept(id, '')
}

// Het open gesprek krijgt een ander id (een afsplitsing, #760): het concept gaat mee.
export function verplaatsConcept(van, naar) {
  const tekst = leesConcept(van)
  if (!tekst) return
  wisConcept(van)
  bewaarConcept(naar, tekst)
}
