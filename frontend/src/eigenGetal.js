// De invoer bij "Wijkt af van je eigen cijfer?" (#1258), net als de server (agent/verschilverklaring.invoer): een heel
// getal van hoogstens 12 cijfers. Een punt of spatie mag alleen tussen groepen van drie cijfers (475.460, 475 460),
// zoals in het Nederlands: 1.5 of 475.46 is geen telling. De server toetst opnieuw; dit zegt het alleen eerder.
export const MAX_CIJFERS = 12
export const GEEN_GETAL = 'Geef alleen een heel getal, zonder tekst of decimalen: bijvoorbeeld 475.460.'
export const TE_LANG = `Dat getal is te lang: geef hoogstens ${MAX_CIJFERS} cijfers.`
export const GROEPERING =
  'Een punt of spatie staat alleen tussen groepen van drie cijfers, zoals in 475.460. Geef een heel getal, zonder decimalen.'

// Een spatie als scheiding: ook de harde spaties die een spreadsheet kopieert.
const TEKENS = /^[0-9. \u00a0\u202f]+$/
const HEEL = /^[0-9]+$/
const GEGROEPEERD = /^[0-9]{1,3}(?:\.[0-9]{3})+$|^[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+$/

// null als de invoer een getal is; anders de melding.
export function eigenGetalFout(tekst) {
  const schoon = String(tekst ?? '').trim()
  if (!schoon || !TEKENS.test(schoon)) return GEEN_GETAL
  const kaal = schoon.replace(/[. \u00a0\u202f]/g, '')
  if (!kaal) return GEEN_GETAL
  if (kaal.length > MAX_CIJFERS) return TE_LANG
  if (!HEEL.test(schoon) && !GEGROEPEERD.test(schoon)) return GROEPERING
  return null
}

// Hoeveel hoofdgetallen de server per sessie onthoudt (agent/verschilverklaring._MAX_HOOFDGETALLEN).
export const MAX_HOOFDGETALLEN = 20

// Werkt "Wijkt af van je eigen cijfer?" onder het antwoord met hoofdgetal `id` (#1276)? `ids`: de hoofdgetallen die de
// server nu kent (uit message_end en het frame `hoofdgetallen` na een geopend gesprek); `bekend`: of dat frame er sinds
// de laatste (her)verbinding al was. 'open': de knop werkt; 'wacht': nog niet bekend, de knop staat even uit; 'weg': de
// server kent het getal niet (meer), de knop staat uit met de reden, zodat invoer nooit op een fout uitloopt.
export function eigenGetalStatus(id, ids, bekend) {
  if (ids?.has(id)) return 'open'
  return bekend ? 'weg' : 'wacht'
}

// Waarom de knop uit staat bij 'weg': kort, met wat de gebruiker wel kan.
export const EIGEN_GETAL_WEG = 'Na heropenen kent de app het getal achter dit antwoord niet meer. Stel de vraag opnieuw om je eigen cijfer ernaast te leggen.'

// De ids met `id` erbij, achteraan; hoogstens de laatste MAX_HOOFDGETALLEN, zoals de server.
export function metHoofdgetal(ids, id) {
  const uit = new Set([...ids].filter(i => i !== id))
  uit.add(id)
  while (uit.size > MAX_HOOFDGETALLEN) uit.delete(uit.values().next().value)
  return uit
}

// Een hoofdgetal zoals de server het in message_end zet: { id, waarde }; anders null.
export function hoofdgetalUit(ev) {
  const h = ev?.hoofdgetal
  return h && typeof h.id === 'string' && h.id && typeof h.waarde === 'number' ? { id: h.id, waarde: h.waarde } : null
}
