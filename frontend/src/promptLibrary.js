// De verwijzing naar de Prompt Library (#1324, #1325): een regel onder de startvragen in de lege chat en het blok
// "Meer van Npuls" in de voettekst. Het adres komt uit /api/config (PROMPT_LIBRARY_BASE_URL, door de server gevalideerd
// als https://<host>); leeg betekent geen verwijzing. De chat roept de library nooit aan: de bezoeker volgt een link.

// Het filter op de sjablonen voor deze app, zoals de library het zelf bouwt: `/?tag=${encodeURIComponent('tag:EDUdata')}`.
export const PROMPT_LIBRARY_TAG = 'tag:EDUdata'

// Voor de schermlezer: beide links openen op een andere site, in een nieuw tabblad.
export const NIEUW_TABBLAD = '(opent in een nieuw tabblad)'

// Alleen https://<host>[:poort], zonder pad, query of fragment; een slot-/ gaat eraf. Ook als de server iets anders zou
// sturen, komt er geen link met een ander schema (javascript:) of pad op de pagina.
const BASIS = /^https:\/\/[a-z0-9.-]+(?::\d{1,5})?$/i

function basis(baseUrl) {
  if (typeof baseUrl !== 'string') return null
  const adres = baseUrl.trim().replace(/\/$/, '')
  return BASIS.test(adres) ? adres : null
}

/** De startpagina van de library (`<baseUrl>/`), of null zonder (geldig) adres. */
export function promptLibraryStart(baseUrl) {
  const b = basis(baseUrl)
  return b ? `${b}/` : null
}

/** De sjablonen van deze app in de library (`<baseUrl>/?tag=tag%3AEDUdata`), of null zonder (geldig) adres. */
export function promptLibrarySjablonen(baseUrl) {
  const b = basis(baseUrl)
  return b ? `${b}/?tag=${encodeURIComponent(PROMPT_LIBRARY_TAG)}` : null
}
