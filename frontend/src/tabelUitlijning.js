// De uitlijning van een tabel in een antwoord. Zonder `|---:|` in de markdown stond de kop gecentreerd (de standaard
// van de browser voor th) en de cellen links, en een kolom met getallen stond links. Deze rehype-stap bepaalt per kolom
// één uitlijning voor kop en cellen samen: een uitlijning uit de markdown wint; anders staat een kolom met alleen
// getallen rechts en de rest links. react-markdown maakt van `align` een inline text-align.
// De tabel krijgt de klasse `antwoord-tabel` (styles.css: cijfers even breed).

// Een getal zoals het model het schrijft: 1.234, 12,5, 12,5%, -3, +4,2 %, € 1.200. Leeg, "-", "–" en "—" betekenen
// "geen waarde" en tellen niet mee.
const GETAL = /^[+\-−]?(?:€\s?)?\d+(?:[.\s\u00A0]\d{3})*(?:,\d+)?(?:\.\d+)?\s?%?$/
const LEEG = /^(?:[-–—]|n\.?v\.?t\.?|\.)?$/i
// Een kolom met alleen jaartallen (2023, 2024) is een labelkolom, geen kolom met getallen: die blijft links.
const JAARTAL = /^(?:19|20)\d{2}$/

const tekstVan = knoop => {
  if (knoop.type === 'text') return knoop.value
  return (knoop.children ?? []).map(tekstVan).join('')
}

const elementen = (knoop, namen) => (knoop.children ?? []).filter(k => k.type === 'element' && namen.includes(k.tagName))

function tabellen(knoop, gevonden = []) {
  for (const kind of knoop.children ?? []) {
    if (kind.type === 'element' && kind.tagName === 'table') gevonden.push(kind)
    else tabellen(kind, gevonden)
  }
  return gevonden
}

// Per rij de cellen, met de vraag of de rij in de kop staat.
function rijen(tabel) {
  return elementen(tabel, ['thead', 'tbody', 'tfoot', 'tr']).flatMap(deel =>
    deel.tagName === 'tr'
      ? [{ kop: false, cellen: elementen(deel, ['th', 'td']) }]
      : elementen(deel, ['tr']).map(tr => ({ kop: deel.tagName === 'thead', cellen: elementen(tr, ['th', 'td']) })))
}

export function isGetalkolom(teksten) {
  const waarden = teksten.map(t => t.replace(/\s+/g, ' ').trim()).filter(t => !LEEG.test(t))
  if (!waarden.length || !waarden.every(t => GETAL.test(t))) return false
  return !waarden.every(t => JAARTAL.test(t))
}

export function rehypeTabelUitlijning() {
  return tree => {
    for (const tabel of tabellen(tree)) {
      const klassen = tabel.properties?.className ?? []
      tabel.properties = { ...tabel.properties, className: [...klassen, 'antwoord-tabel'] }
      const alle = rijen(tabel)
      const breedte = Math.max(0, ...alle.map(r => r.cellen.length))
      for (let i = 0; i < breedte; i++) {
        const kolom = alle.map(r => ({ kop: r.kop, cel: r.cellen[i] })).filter(c => c.cel)
        const gezet = kolom.map(c => c.cel.properties?.align).find(Boolean)
        const align = gezet
          ?? (isGetalkolom(kolom.filter(c => !c.kop).map(c => tekstVan(c.cel))) ? 'right' : 'left')
        for (const { cel } of kolom) cel.properties = { ...cel.properties, align }
      }
    }
  }
}
