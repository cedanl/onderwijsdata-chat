// De knop "Citeer" bij een data-antwoord (#1245): een kant-en-klare bronvermelding in twee lagen, zoals Our World in
// Data die geeft. Laag 1: per bron één regel, uit de bronregel van de server (dataset, versie, opgehaald op), aangevuld
// met wat het manifest van het antwoord over die dataset weet: de bestandsversie en md5 van een DUO-bestand (#717, per
// bronregel alleen de md5 van haar eigen bestand), de
// inhoudshash van een CBS- of RIO-tabel (#715) en "voorlopig" bij voorlopige CBS-cijfers (#1097). Laag 2: de
// bewerking, met de productnaam uit constants.js (#1183), de appversie en de commit uit het manifest.
// Alleen velden uit het bericht en de appversie; geen nieuwe API (#1245).
// Een bronregel met een link (`bronlinks`, dezelfde als onder het antwoord) eindigt op die link, en laag 2 op het
// adres van de code bij die commit (#1544), zoals APA een URL achteraan zet. Nooit het adres van deze pagina of een
// gespreks-id: die zijn niet openbaar en verschillen per omgeving.
import { PRODUCTNAAM, REPOSITORY_URL } from './constants'
import { bronnenTekst } from './answerBlocks'
import { bronLink } from './bronLink'

export const ORGANISATIE = 'CEDA/Npuls'

const tweeCijfers = n => String(n).padStart(2, '0')

// 26-11-2026, zoals de bronregels hun datums schrijven.
export function citeerDatum(datum = new Date()) {
  return `${tweeCijfers(datum.getDate())}-${tweeCijfers(datum.getMonth() + 1)}-${datum.getFullYear()}`
}

// Een knop alleen bij een afgerond data-antwoord: met minstens één bronregel en zonder fout. Een vast antwoord zonder
// bronnen (een weigering, een verduidelijking) heeft niets om te citeren.
export function citeerbaar(msg) {
  return !!msg && msg.role !== 'user' && msg.done === true && !msg.isError && bronnenTekst(msg.bronnen).length > 0
}

const lijst = waarde => (Array.isArray(waarde) ? waarde.filter(v => typeof v === 'string' && v.trim()) : [])
const zonderPunt = tekst => tekst.trim().replace(/\.+$/, '')
const escapeRegex = tekst => tekst.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

// De datasets uit het manifest die in deze bronregel staan, op hun ID als heel woord: "p01" is niet "p01hoinges".
function datasetsIn(regel, dataAsOf) {
  return dataAsOf.filter(d => {
    const id = d && typeof d.dataset === 'string' ? d.dataset.trim() : ''
    return id && new RegExp(`(^|[^\\w-])${escapeRegex(id)}($|[^\\w-])`).test(regel)
  })
}

const isVoorlopig = d => lijst(d.periodestatus).some(s => /voorlopig/i.test(s))

// Wat het manifest toevoegt aan een bronregel; niets dubbel als de regel het al noemt.
function aanvulling(regel, datasets) {
  const delen = []
  const nieuw = tekst => {
    if (tekst && !regel.includes(tekst) && !delen.includes(tekst)) delen.push(tekst)
  }
  for (const d of datasets) {
    const bron = String(d.bron || '').toLowerCase()
    if (bron === 'duo' && typeof d.peilmoment === 'string') nieuw(d.peilmoment.trim())
    if (bron === 'cbs' && isVoorlopig(d) && !/voorlopig/i.test(regel)) nieuw('cijfers voorlopig')
    const inhoud = lijst(d.inhoudshash)
    if (inhoud.length) nieuw(`inhoudshash ${inhoud.join('/')}`)
    const md5 = eigenMd5(regel, d)
    if (md5.length) nieuw(`md5 ${md5.join('/')}`)
  }
  return delen
}

// De bestanden achter de md5's van een dataset (`bronbestanden` in het manifest): {md5, resource, bestand}.
const bronbestanden = d => (Array.isArray(d.bronbestanden)
  ? d.bronbestanden.filter(b => b && typeof b.md5 === 'string' && b.md5.trim()) : null)

// De md5 van het bestand dat deze bronregel noemt, nooit die van een ander bestand uit dezelfde dataset. Een bronregel
// noemt het bestand ("bestand <naam>") als de dataset er meer heeft; heeft de dataset maar één md5, dan is dat de
// zijne. Een ouder manifest zonder bestand per md5 met meer md5's koppelt niets: die staan alleen in laag 2.
function eigenMd5(regel, d) {
  const md5 = lijst(d.bronhash)
  const bestanden = bronbestanden(d)
  if (bestanden) {
    const genoemd = bestanden.filter(b => typeof b.bestand === 'string' && b.bestand.trim()
      && new RegExp(`bestand ${escapeRegex(b.bestand.trim())}(?=,|\\s\\(|\\.?$)`).test(regel))
    if (genoemd.length) return [...new Set(genoemd.map(b => b.md5.trim()))]
    const alle = [...new Set(bestanden.map(b => b.md5.trim()))]
    return alle.length === 1 ? alle : []
  }
  return md5.length === 1 ? md5 : []
}

// Laag 1: per bronregel één regel, met de link van de bron erachter als de server er een gaf (alleen http(s)).
export function bronLagen(msg) {
  const dataAsOf = Array.isArray(msg?.manifest?.data_as_of) ? msg.manifest.data_as_of : []
  return bronnenTekst(msg?.bronnen).map(bron => {
    const regel = zonderPunt(bron)
    const extra = aanvulling(regel, datasetsIn(regel, dataAsOf))
    const link = bronLink(msg?.bronlinks, bron)
    return `${regel}${extra.length ? `, ${extra.join(', ')}` : ''}.${link ? ` ${link}` : ''}`
  })
}

// Het adres van de code: bij de commit van het antwoord, anders de repository zelf.
export function codeUrl(commit) {
  return commit ? `${REPOSITORY_URL}/tree/${encodeURIComponent(commit)}` : REPOSITORY_URL
}

// Laag 2: de bewerking. De versie komt uit het manifest (de versie die het antwoord maakte), anders uit /version
// (`versie`); de commit alleen uit het manifest, want de commit van nu hoeft niet die van het antwoord te zijn. Achteraan
// het adres van de code (codeUrl).
export function bewerkingRegel(msg, { versie = null, datum = new Date() } = {}) {
  const manifest = msg?.manifest || {}
  const app = typeof manifest.app === 'string' && manifest.app.trim() ? manifest.app.trim()
    : typeof versie === 'string' && versie.trim() ? versie.trim() : ''
  const commit = typeof manifest.commit === 'string' && manifest.commit.trim() ? manifest.commit.trim() : ''
  const data = Array.isArray(manifest.data_as_of) ? manifest.data_as_of.filter(Boolean) : []
  const inhoud = [...new Set(data.flatMap(d => lijst(d.inhoudshash)))]
  const md5 = [...new Set(data.flatMap(d => lijst(d.bronhash)))]
  const hashes = [
    inhoud.length ? `inhoudshash ${inhoud.join('/')}` : '',
    md5.length ? `md5 ${md5.join('/')}` : '',
  ].filter(Boolean)
  const versieTekst = app ? ` ${app.startsWith('v') ? app : `v${app}`}` : ''
  return `Bewerkt met ${PRODUCTNAAM}${versieTekst}${commit ? ` (commit ${commit})` : ''}, ${ORGANISATIE}, `
    + `${citeerDatum(datum)}${hashes.length ? `; ${hashes.join('; ')}` : ''}. ${codeUrl(commit)}`
}

// De hele bronvermelding: laag 1 en daaronder laag 2, elke regel apart. Leeg als het antwoord geen bronnen heeft.
export function citeerTekst(msg, opties = {}) {
  const bronnen = bronLagen(msg)
  if (!bronnen.length) return ''
  return [...bronnen, bewerkingRegel(msg, opties)].join('\n')
}

// De referentie in de voet van de homepage (#1094): jaar, titel (gelijk aan `title` in CITATION.cff), de appversie uit
// /version als die bekend is, en het adres van de app. Zonder versie valt alleen "(versie …)" weg.
export function citeerReferentie({ versie = null, url = '', jaar = new Date().getFullYear() } = {}) {
  const v = typeof versie === 'string' && versie.trim() ? ` (versie ${versie.trim()})` : ''
  return `AI en data waarde(n)vol inzetten: CEDA (${jaar}). ${PRODUCTNAAM}${v}. Utrecht: Npuls.${url ? ` ${url}` : ''}`
}
