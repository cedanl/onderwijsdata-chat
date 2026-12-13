import { SUGGESTED, SECTOREN } from './constants'

// Suggested questions are written in the first person ("ons", "mijn regio"); with an
// institution in the profile they name it instead.
export function personalizeQuestion(q, instelling) {
  if (!instelling) return q
  return q
    .replaceAll('ons onderwijsaanbod', `het aanbod van ${instelling}`)
    .replaceAll('onze instelling', instelling)
    .replaceAll('mijn lerenden', `de lerenden van ${instelling}`)
    .replaceAll('mijn regio', `de regio van ${instelling}`)
    .replaceAll('mijn provincie', `de provincie van ${instelling}`)
    .replaceAll('bij ons', `bij ${instelling}`)
}

// The question for this sector: `{variant}` takes the sector's text, `standaard` when unknown (CH-43).
function tekstVoor(q, sector) {
  return q.varianten ? q.tekst.replace('{variant}', q.varianten[sector ?? 'standaard']) : q.tekst
}

// The suggested questions the sources can answer for an institution of this sector (#447).
// Unknown sector: only the questions that hold for every sector. Without an institution in the
// profile, only the questions that need none (CH-42); an empty category is left out. A question
// about a source that depends on the environment (`bron`: the DUO finances, WOPI, the SKDB) only shows where
// /api/config says that source answers here (`bronnen`, #956); until it says so, it does not.
export function suggestionsFor(sector, { profiel = true, bronnen = {} } = {}, categories = SUGGESTED) {
  const holds = q =>
    (sector ? q.sectoren.includes(sector) : SECTOREN.every(s => q.sectoren.includes(s))) &&
    (q.profiel === undefined || q.profiel === profiel) &&
    (q.bron === undefined || bronnen?.[q.bron] === true)
  return categories
    .map(({ category, questions }) => ({ category, questions: questions.filter(holds).map(q => tekstVoor(q, sector)) }))
    .filter(c => c.questions.length > 0)
}

// De voorbeeldvragen als kaarten in een lege chat op desktop (#1583): de eerste vraag van elke categorie, met
// dezelfde sector- en profielfilters als de zijbalk. Zonder de vragen die op een bron wachten (`bronnen` doet hier
// niet mee): die komen pas als /api/config antwoordt, en dan zouden de kaarten verspringen (CLS). Ze staan wel in de
// zijbalk, waar de bron antwoord geeft.
export const AANTAL_STARTVRAGEN = 4
export function startvragen(sector, { profiel = true } = {}, aantal = AANTAL_STARTVRAGEN) {
  return suggestionsFor(sector, { profiel })
    .slice(0, aantal)
    .map(({ category, questions }) => ({ category, vraag: questions[0] }))
}

// De placeholder van een lege chat (#1690): de eerste vraag voor deze sector, met de naam van de instelling, in plaats
// van een vaste mbo-vraag die een hogeschool of universiteit niets zegt.
export function voorbeeldPlaceholder(sector, instelling) {
  const naam = instelling?.trim()
  const vraag = suggestionsFor(sector, { profiel: Boolean(naam) })[0]?.questions[0]
  return vraag ? `Bijv.: ${personalizeQuestion(vraag, naam)}` : 'Stel je vraag...'
}
