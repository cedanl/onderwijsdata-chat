// De naam van een tabel in een antwoord (#1384). Elke tabel heette "Tabel"; met twee tabellen in een gesprek gaf axe
// landmark-unique, en een schermlezer kon ze in de lijst met regio's niet uit elkaar houden. De naam komt nu uit het
// onderschrift of de eerste kolomkop ("Tabel: Jaar"); binnen één antwoord krijgt een dubbele naam een volgnummer
// ("Tabel: Jaar (2)"). Zonder tekst: "Tabel". De rehype-stap zet de naam op de knoop; TabelScroll leest hem.
// Twee antwoorden met elk een tabel "Jaar" gaven nog steeds twee regio's met dezelfde naam (#1534): in de chat zet het
// bericht zijn vraagnummer in `VraagNummer`, en de naam krijgt ", bij vraag N" erachter.
import { createContext } from 'react'

export const VraagNummer = createContext(null)

export function metVraagNummer(naam, nummer) {
  return nummer ? `${naam}, bij vraag ${nummer}` : naam
}

const tekstVan = knoop => {
  if (knoop.type === 'text') return knoop.value
  return (knoop.children ?? []).map(tekstVan).join('')
}

const elementen = (knoop, naam) => (knoop.children ?? []).filter(k => k.type === 'element' && k.tagName === naam)

function eersteKop(tabel) {
  const caption = elementen(tabel, 'caption')[0]
  if (caption) return caption
  const rij = [...elementen(tabel, 'thead'), ...elementen(tabel, 'tbody'), tabel]
    .flatMap(deel => elementen(deel, 'tr'))[0]
  return rij && elementen(rij, 'th')[0]
}

export function tabelBasisnaam(tabel) {
  const kop = eersteKop(tabel)
  const tekst = kop ? tekstVan(kop).replace(/\s+/g, ' ').trim() : ''
  return tekst ? `Tabel: ${tekst}` : 'Tabel'
}

function tabellen(knoop, gevonden = []) {
  for (const kind of knoop.children ?? []) {
    if (kind.type === 'element' && kind.tagName === 'table') gevonden.push(kind)
    else tabellen(kind, gevonden)
  }
  return gevonden
}

export function rehypeTabelNamen() {
  return tree => {
    const geteld = new Map()
    for (const tabel of tabellen(tree)) {
      const basis = tabelBasisnaam(tabel)
      const n = (geteld.get(basis) ?? 0) + 1
      geteld.set(basis, n)
      tabel.data = { ...tabel.data, tabelNaam: n === 1 ? basis : `${basis} (${n})` }
    }
  }
}
