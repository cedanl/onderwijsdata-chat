// Citeren (#1094, #1245): de referentie in de voet van de homepage, met de productnaam uit constants.js (#1183).
import { PRODUCTNAAM } from './constants'

// De referentie in de voet van de homepage (#1094): jaar, titel (gelijk aan `title` in CITATION.cff), de appversie uit
// /version als die bekend is, en het adres van de app. Zonder versie valt alleen "(versie …)" weg.
export function citeerReferentie({ versie = null, url = '', jaar = new Date().getFullYear() } = {}) {
  const v = typeof versie === 'string' && versie.trim() ? ` (versie ${versie.trim()})` : ''
  return `AI en data waarde(n)vol inzetten: CEDA (${jaar}). ${PRODUCTNAAM}${v}. Utrecht: Npuls.${url ? ` ${url}` : ''}`
}
