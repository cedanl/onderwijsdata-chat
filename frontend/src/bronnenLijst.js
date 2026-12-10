import { useSyncExternalStore } from 'react'

// De bronnen die de welkomsttekst van de chat, de intro van de homepage en de privacy-informatie noemen (#1006): één
// lijst. De vaste bronnen, plus wat /api/config `bronnen` hier als aan meldt (tools/beschikbaarheid.py): de
// Studiekeuzedatabase alleen met haar sleutel, WOPI van UNL alleen met zijn vlag. `financien` is data van DUO en voegt
// geen naam toe.
// - `sleutel`: vaste korte naam, voor wie per bron iets toevoegt (de rijen van het venster Databronnen, #1149);
// - `alleenMet`: de sleutel in /api/config `bronnen` die true moet zijn;
// - `opvraag: false`: de app vraagt daar niets op (het collegegeld staat als vaste tabel in tools/collegegeld.py);
// - `gelicentieerd`: geen open data;
// - `privacynoot`: wat de privacy-informatie over die bron zegt, naast de opsomming.
const BRONNEN = Object.freeze([
  { sleutel: 'cbs', naam: 'CBS' },
  { sleutel: 'duo', naam: 'DUO' },
  { sleutel: 'rio', naam: 'RIO' },
  { sleutel: 'uwv', naam: 'UWV' },
  { sleutel: 'roa', naam: 'ROA' },
  { sleutel: 'inspectie', naam: 'de Onderwijsinspectie' },
  {
    sleutel: 'lcsk', naam: 'de Studiekeuzedatabase (LCSK)', alleenMet: 'studiekeuze', gelicentieerd: true,
    privacynoot: 'De Studiekeuzedatabase is gelicentieerde data van LCSK, geen open data; de app vraagt haar op met een eigen sleutel.',
  },
  { sleutel: 'unl', naam: 'UNL (WOPI)', alleenMet: 'wo_personeel' },
  {
    sleutel: 'wetten', naam: 'wetten.nl (collegegeld)', opvraag: false,
    privacynoot: 'Het wettelijk collegegeld staat als vaste tabel in de app, overgenomen van wetten.nl; daarheen gaat geen opvraag.',
  },
].map(Object.freeze))

// De bronnen voor deze omgeving, uit /api/config `bronnen`; alleen een echte true zet een bron aan.
export function bronnenLijst(bronnen) {
  const aan = bronnen && typeof bronnen === 'object' ? bronnen : {}
  return Object.freeze(BRONNEN.filter(b => !b.alleenMet || aan[b.alleenMet] === true))
}

// De naam van één bron op haar sleutel, voor een tekst die een bron noemt buiten de opsomming (de verwijzing naar het
// dashboard Opleidingen op Mijn instelling): zo staat de naam alleen hier.
export const bronNaam = sleutel => BRONNEN.find(b => b.sleutel === sleutel)?.naam ?? ''

// "CBS, DUO en RIO".
export const opsomming = namen => (namen.length < 2 ? (namen[0] ?? '') : `${namen.slice(0, -1).join(', ')} en ${namen.at(-1)}`)

export const bronnamen = lijst => opsomming(lijst.map(b => b.naam))

// Staat er een gelicentieerde bron in de lijst, dan is niet alle data open (#1010): de teksten die "open" zeggen,
// volgen deze vlag.
export const heeftGelicentieerd = lijst => lijst.some(b => b.gelicentieerd === true)

// "open onderwijsdata", of zonder "open" als er een gelicentieerde bron bij staat (#1010).
export const onderwijsdata = lijst => (heeftGelicentieerd(lijst) ? 'onderwijsdata' : 'open onderwijsdata')

// Het aantal bronnen dat de app bevraagt, voor de teller op de homepage (#1010); wetten.nl telt niet mee.
export const aantalBronnen = lijst => lijst.filter(b => b.opvraag !== false).length

// Tot /api/config antwoordt, alleen de vaste bronnen. App zet de lijst uit dat antwoord, zodat ook /privacy vóór het
// inloggen en de popup haar zonder props lezen (zoals termijnen.js).
export const VASTE_BRONNEN = bronnenLijst({})

let huidig = VASTE_BRONNEN
const luisteraars = new Set()

export function zetBronnenLijst(bronnen) {
  huidig = bronnenLijst(bronnen)
  luisteraars.forEach(l => l())
}

function abonneer(luisteraar) {
  luisteraars.add(luisteraar)
  return () => luisteraars.delete(luisteraar)
}

export function useBronnenLijst() {
  return useSyncExternalStore(abonneer, () => huidig, () => VASTE_BRONNEN)
}
