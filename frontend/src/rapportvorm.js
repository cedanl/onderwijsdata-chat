// De vorm van een rapport (#997, besluit 09-12-2026): Kort of Uitgebreid. De gebruiker kiest haar per rapport in de
// rapportdialoog; de functie uit het profiel vult daar alleen de beginkeuze in (Bestuurder en Directeur: Kort, elke andere
// functie of geen: Uitgebreid). De server leest de functie niet: hij krijgt de gekozen vorm in `generate_report`
// (agent/rapportvorm.py).
//
// De vorm leeft in code: welke secties het rapport heeft en in welke volgorde staat hier (VOLGORDE), voor de HTML
// (reportHtml.js) en de Markdown-export (rapportMarkdown.js). De Word-export heeft een Python-tweeling
// (tools/rapport_docx/render.py); tests/fixtures/rapport_docx/volgorde.json houdt de drie gelijk. Beide vormen hebben
// dezelfde onderdelen die tegen een verkeerde conclusie beschermen: Kort zet reikwijdte (met de voorbehouden),
// definities en bronnen compact achter de figuren, het laat er niets van weg.

export const KORT = 'kort'
export const UITGEBREID = 'uitgebreid'
export const VORMEN = [KORT, UITGEBREID]

// Zoveel figuren staan in de dialoog bij Kort standaard aan; de gebruiker kan er meer aanzetten, tot MAX_FIGUREN.
export const KORT_FIGUREN = 2

const KORTE_FUNCTIES = new Set(['Bestuurder', 'Directeur'])

// De beginkeuze in de dialoog. Alleen een functie uit de vaste lijst telt; een onbekende waarde geeft Uitgebreid.
export const standaardVorm = functie => (KORTE_FUNCTIES.has(functie) ? KORT : UITGEBREID)

// De vorm van een rapport; een ouder rapport zonder vorm, of een onbekende waarde, is Uitgebreid.
export const vormVan = vorm => (vorm === KORT ? KORT : UITGEBREID)

// De secties na de onderzoeksvraag, per vorm. De afwijking van de vraag (#734) en de onderzoeksvraag staan in beide
// vormen vooraan, de verantwoording in beide achteraan.
export const VOLGORDE = Object.freeze({
  [UITGEBREID]: Object.freeze(['reikwijdte', 'definities', 'visualisaties', 'tabellen', 'conclusie', 'bronnen']),
  [KORT]: Object.freeze(['conclusie', 'visualisaties', 'tabellen', 'reikwijdte', 'definities', 'bronnen']),
})

// Wat de gebruiker in de dialoog ziet, met één regel over wat de vorm doet.
export const VORM_OPTIES = Object.freeze([
  { vorm: KORT, label: 'Kort', uitleg: 'De conclusie eerst; reikwijdte, definities en bronnen compact achteraan.' },
  { vorm: UITGEBREID, label: 'Uitgebreid', uitleg: 'Reikwijdte en definities eerst, de conclusie na de toelichting.' },
])
