// Herkomst van een antwoord of rapport (#345) als twee leesregels: wat het maakte en welke dataversie erachter zit.
// Eén bron voor het rapport (reportHtml.js) en de gespreksexport (conversationExport.js, #713).
const zonderProvider = id => String(id).split('/').pop()
const modelNaam = m => m.model_naam || zonderProvider(m.model)
const toegepast = v => (v === true ? 'toegepast' : v === false ? 'niet toegepast' : 'onbekend')

// De DUO-bestanden achter de md5's van een dataset (`bronbestanden` in het manifest, #1492): per md5 het bestand en
// zijn versie, zodat een lezer weet welk bestand hij narekent. Leeg bij een ouder manifest zonder `bronbestanden`.
const bronbestanden = d => (Array.isArray(d.bronbestanden)
  ? d.bronbestanden.filter(b => b && typeof b.md5 === 'string' && b.md5.trim()) : [])
const tekstOf = v => (typeof v === 'string' && v.trim() ? v.trim() : '')

function bestandsregel(b) {
  const naam = tekstOf(b.bestand) ? `bestand ${tekstOf(b.bestand)}` : b.resource != null ? `resource ${b.resource}` : ''
  const wat = [tekstOf(b.versie), `md5 ${b.md5.trim()}`].filter(Boolean).join(', ')
  return naam ? `${naam}: ${wat}` : wat
}

// `null` zonder manifest of zonder model: dan valt er niets te verantwoorden.
export function manifestRegels(manifest) {
  if (!manifest || !manifest.model) return null
  const m = manifest
  const verantwoording = [
    `model ${modelNaam(m)}${m.model_versie ? ` (${zonderProvider(m.model_versie)})` : ''}`,
    m.sampling ? `seed ${toegepast(m.sampling.seed_toegepast)}` : '',
    m.prompt_hash ? `prompt ${m.prompt_hash}` : '',
    m.catalogus ? `catalogus ${m.catalogus}` : '',
    m.app ? `app ${m.app}${m.commit ? ` (commit ${m.commit})` : ''}` : '',
    // De vorm die de gebruiker koos (#997): zo is te zien waarom een rapport kort is. Een antwoord heeft er geen.
    m.vorm === 'kort' || m.vorm === 'uitgebreid' ? `rapportvorm ${m.vorm}` : '',
  ].filter(Boolean).join(' · ')
  const dataversie = (m.data_as_of || []).map(d => {
    const bestanden = bronbestanden(d)
    // Met een versie per bestand is de ene versie van de dataset die van één van de bestanden: die valt weg.
    const versiePerBestand = bestanden.some(b => tekstOf(b.versie))
    const extra = [
      d.laatste_update ? `bijgewerkt ${d.laatste_update}` : '',
      d.periodestatus?.length ? `status ${d.periodestatus.join('/')}` : '',
      d.herladen_op ? `herladen ${d.herladen_op}` : '',
      versiePerBestand ? '' : d.peilmoment || '',
      // Om na te rekenen of het dezelfde data is: de inhoudshash van een CBS- of RIO-tabel (#715) en de md5 van een
      // DUO-bestand (#717), die gelijk is aan de hash die DUO bij het bestand noemt; per md5 het bestand (#1492).
      d.inhoudshash?.length ? `inhoud ${d.inhoudshash.join('/')}` : '',
      bestanden.length ? bestanden.map(bestandsregel).join('; ')
        : d.bronhash?.length ? `md5 ${d.bronhash.join('/')}` : '',
    ].filter(Boolean).join(', ')
    return `${d.bron.toUpperCase()} ${d.dataset}${extra ? ` (${extra})` : ''}`
  }).join(' · ')
  return { verantwoording, dataversie }
}
