import { AI_VELD, PRODUCTNAAM } from './constants'
import { VOLGORDE, vormVan } from './rapportvorm'

// Het rapport als Markdown (#746): de tekst om in een eigen document aan te vullen, naast "Download als HTML" en
// "Opslaan als PDF". Dezelfde volgorde als het rapport (reportHtml.js), per vorm (rapportvorm.js, #997); een lege
// sectie valt weg. Een grafiek kan
// niet mee (die zit in "Download als Word", #1038): per visualisatie staat dat er een grafiek stond, met titel,
// noot, bron en toelichting. De invoer komt uit rapportUitHtml.js; de server leest het rapport voor Word met een
// Python-tweeling daarvan (tools/rapport_docx/uit_html.py).
export const GRAFIEK_REGEL = '_Hier staat in het rapport een grafiek. Die zit in de HTML-download, in "Download als Word" en in "Opslaan als PDF"._'

const opsomming = items => items.map(item => `- ${item}`).join('\n')
const sectie = (kop, ...blokken) => (blokken.some(Boolean) ? [`## ${kop}`, ...blokken.filter(Boolean)] : [])
const deel = (kop, items) => (items.length ? `### ${kop}\n\n${opsomming(items)}` : '')

// Haakjes en spaties in een adres breken de Markdown-link; gecodeerd blijft het hetzelfde adres.
const linkAdres = url => url.replace(/[()\s<>]/g, teken => `%${teken.charCodeAt(0).toString(16).toUpperCase().padStart(2, '0')}`)

function definitieRegels({ begrip, delen }) {
  const kop = begrip ? `**${begrip}**` : ''
  if (delen.length === 1) return `- ${[kop, delen[0]].filter(Boolean).join(': ')}`
  return [`- ${kop}`, ...delen.map(d => `  - ${d}`)].join('\n')
}

function bronMarkdown({ regel, url, linkTekst }) {
  const link = url ? `[${linkTekst || 'Bekijk de bron'}](${linkAdres(url)})` : ''
  return [regel, link].filter(Boolean).join(' · ')
}

function visualisatieMarkdown(v, i) {
  return [`### ${v.titel || `Visualisatie ${i + 1}`}`, GRAFIEK_REGEL, v.noot, bronMarkdown(v.bron), v.toelichting]
    .filter(Boolean).join('\n\n')
}

// Een tabel uit het gesprek (#1535) als pipetabel, cel voor cel zoals in het rapport; een | in een cel breekt de tabel.
const pipecel = cel => String(cel).replace(/\|/g, '/')
function chattabelMarkdown(t, i) {
  const regel = cellen => `| ${t.kop.map((_, k) => pipecel(cellen[k] ?? '')).join(' | ')} |`
  const tabel = t.kop.length ? [regel(t.kop), `|${t.kop.map(() => '---').join('|')}|`, ...t.rijen.map(regel)].join('\n') : ''
  return [`### ${t.titel || `Tabel ${i + 1}`}`, tabel, t.bron, t.toelichting].filter(Boolean).join('\n\n')
}

// AI Act art. 50 (docs/compliance/ai-act-art-50.md): de eerste regel markeert de tekst machine-leesbaar als door AI
// geschreven, net als `<meta name="ai-generated">` in de HTML. Een commentaar: een Markdown-lezer toont het niet, de
// auteursregel onder de titel zegt het zichtbaar.
export const AI_COMMENTAAR = `<!-- ${AI_VELD}: true; generator: ${PRODUCTNAAM} (AI-assistent) -->`

export function rapportMarkdown(rapport) {
  const r = rapport
  const secties = {
    reikwijdte: () => sectie('Reikwijdte', deel('Wat dit rapport wel beantwoordt', r.beantwoordt), deel('Wat dit rapport niet beantwoordt', r.beantwoordtNiet)),
    definities: () => sectie('Gekozen definities', r.definities.map(definitieRegels).join('\n')),
    visualisaties: () => sectie('Visualisaties', ...r.visualisaties.map(visualisatieMarkdown)),
    tabellen: () => sectie('Tabellen', ...(r.tabellen ?? []).map(chattabelMarkdown)),
    conclusie: () => sectie('Conclusie', r.conclusie),
    bronnen: () => sectie('Bronnen', r.bronnen.map((b, i) => `${i + 1}. ${b}`).join('\n')),
  }
  const blokken = [
    AI_COMMENTAAR,
    `# ${r.title || 'Rapport'}`,
    [...r.meta, r.instelling && `Instelling: ${r.instelling}`].filter(Boolean).join(' · '),
    ...sectie('Afwijking van je vraag', opsomming(r.afwijkingen)),
    ...sectie('Onderzoeksvraag', r.onderzoeksvraag),
    ...VOLGORDE[vormVan(r.vorm)].flatMap(k => secties[k]()),
    ...sectie('Herkomst', ...r.herkomst),
  ]
  return blokken.filter(Boolean).join('\n\n') + '\n'
}
