import { describe, it, expect } from 'vitest'
import { buildReportHtml, PRINT_BREEDTE, PRINT_CSS, PRINT_JS, PRINT_MAAT_CSS } from '../reportHtml.js'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { PLOTLY_URL } from '../plotlyBron'
import { metThema } from '../reportThema'
import { runPage, runPageNaTekenen, luminance, contrast } from './helpers/pageRun'
import { layout, data } from './fixtures/plotFigure'
import { parseRules } from './helpers/cssRegels'
import { NPULS } from '../npulsHuisstijl'
import { JSDOM, VirtualConsole } from 'jsdom'
import { figuurBeschrijving } from '../figuurBeschrijving'

const fullSpec = {
  title: 'Instroom ROC van Flevoland 2018–2024',
  onderzoeksvraag: 'Hoe ontwikkelt de eerstejaars instroom van ROC van Flevoland zich over de jaren?',
  definities: [
    { begrip: 'Eerstejaars', definitie: 'Student die voor het eerst staat ingeschreven bij een opleiding' },
    { begrip: 'Instroom', definitie: 'Aantal nieuw ingeschreven studenten in een kalenderjaar' },
  ],
  beantwoordt: ['De jaarlijkse ontwikkeling van de instroom', 'Het aantal mbo-studenten per sector'],
  beantwoordt_niet: ['De internationale studentenmigratie', 'De arbeidsmarktuitstroom van gediplomeerden'],
  visualisaties: [
    {
      titel: 'Instroom per jaar',
      toelichting: 'De instroom stijgt gestaag, met een uitschieter in 2022.',
      figure_json: '{"data":[],"layout":{"title":"x"}}',
    },
  ],
  conclusie: 'De instroom is tussen 2018 en 2024 met **18%** gestegen.',
  bronnen: ['DUO — Instroom in het mbo (p01hoinges)', 'CBS — Regionale arbeidsmarktcijfers'],
  auteur: 'jansen',
  datum: '1 september 2026',
}

// The one phone rule of the report stylesheet.
const phoneCss = html => {
  const phone = html.slice(html.indexOf('@media(max-width:640px)'))
  return phone.slice(0, phone.indexOf('}}') + 2)
}

describe('buildReportHtml', () => {
  // CH-34 kept the server's 100 px for a title note; the note is now a line under the chart (#651), so every chart
  // gets the export's own 48 px, a stored one with its note as subtitle too.
  it('gives every chart the top margin of the export, also a stored one with a note under its title', () => {
    const layout = { title: { text: 'HO', subtitle: { text: 'Afgerond op 10-tallen' } }, margin: { t: 100 } }
    const spec = { ...fullSpec, visualisaties: [{ titel: 'Studenten in het ho', figure_json: JSON.stringify({ data: [], layout }) }] }
    expect(buildReportHtml(spec)).toContain('margin:{t:48,')
    expect(buildReportHtml(spec)).not.toContain('margin:{t:100,')
    expect(buildReportHtml(fullSpec)).toContain('margin:{t:48,')
  })

  // Horizontal bars bring their own height; the fixed 360 px squashed 18 universities. The others get the
  // base height from the CSS, 420 px on a phone (#571).
  it('gives a chart the height it brings, and the base height from the CSS otherwise', () => {
    const spec = { ...fullSpec, visualisaties: [{ titel: 'WO', figure_json: JSON.stringify({ data: [], layout: { height: 526 } }) }] }
    expect(buildReportHtml(spec)).toContain('<div id="rp0" class="plot" style="height:526px">')
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('<div id="rp0" class="plot plot-auto">')
    expect(html).toContain('.plot-auto{height:360px}')
    expect(phoneCss(html)).toContain('.plot-auto{height:420px}')
  })

  // On a phone two nested card paddings left the chart 260 px; long names fell off the left. The chart now
  // also bleeds into the padding of the outer card (#571).
  it('gives a chart the full card width on a phone', () => {
    expect(phoneCss(buildReportHtml(fullSpec))).toContain('.vis .card{padding:0;margin:0 -16px}')
  })

  it('returns valid HTML with doctype and title', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('<!DOCTYPE html>')
    expect(html).toContain('<title>Instroom ROC van Flevoland 2018–2024</title>')
  })

  it('shows the research question prominently at the top', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Onderzoeksvraag')
    expect(html).toContain('Hoe ontwikkelt de eerstejaars instroom')
  })

  it('lists the chosen definitions', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Gekozen definities')
    expect(html).toContain('Eerstejaars')
    expect(html).toContain('Student die voor het eerst staat ingeschreven')
  })

  it('shows what the report does and does not answer', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Wat dit rapport wel beantwoordt')
    expect(html).toContain('De jaarlijkse ontwikkeling van de instroom')
    expect(html).toContain('Wat dit rapport niet beantwoordt')
    expect(html).toContain('De internationale studentenmigratie')
  })

  it('embeds visualisations with title, explanation and plotly figure', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Instroom per jaar')
    expect(html).toContain('De instroom stijgt gestaag')
    expect(html).toContain('plotly')
    expect(html).toContain('rp0')
  })

  // #486: geen verzoek naar een derde partij bij het openen van een rapport.
  it('laadt Plotly één keer in de head, van de eigen server, en alleen met een grafiek', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).not.toContain('cdn.plot.ly')
    expect(html.match(/<script src=/g)).toHaveLength(1)
    expect(html.indexOf(`<script src="${PLOTLY_URL}"></script>`)).toBeLessThan(html.indexOf('<style>'))
    expect(buildReportHtml({ ...fullSpec, visualisaties: [] })).not.toContain('<script src=')
  })

  it('renders a Conclusie heading with markdown', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Conclusie')
    expect(html).toContain('18%')
    expect(html).toContain('<strong>18%</strong>')
  })

  it('lists the sources', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('Bronnen')
    expect(html).toContain('DUO — Instroom in het mbo (p01hoinges)')
  })

  // AI Act art. 50 (docs/compliance/ai-act-art-50.md): machine-leesbaar in de head, zichtbaar in de auteursregel.
  it('markeert het rapport machine-leesbaar en zichtbaar als door AI geschreven', () => {
    const doc = new JSDOM(buildReportHtml(fullSpec)).window.document
    expect(doc.querySelector('head meta[name="ai-generated"]').getAttribute('content')).toBe('true')
    expect(doc.querySelector('head meta[name="generator"]').getAttribute('content')).toBe('openEDUdata+ (AI-assistent)')
    const chips = [...doc.querySelectorAll('.meta-chip')].map(el => el.textContent)
    expect(chips).toContain('Opgesteld door jansen met openEDUdata+ (AI-assistent)')
  })

  it('shows generation date and author', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain('1 september 2026')
    expect(html).toContain('jansen')
  })

  it('includes the instelling badge when provided', () => {
    const html = buildReportHtml(fullSpec, { instelling: 'Hogeschool Utrecht' })
    expect(html).toContain('Hogeschool Utrecht')
  })

  it('handles an empty spec gracefully', () => {
    const html = buildReportHtml({})
    expect(html).toContain('<!DOCTYPE html>')
  })

  it('escapes HTML to prevent XSS', () => {
    const evil = {
      title: '<img onerror=alert(1)>',
      onderzoeksvraag: '<script>alert("x")</script>',
      conclusie: 'nog <b>vet</b>',
      beantwoordt: ['<i>cursief</i>'],
      bronnen: ['<svg onload=alert(2)>'],
    }
    const html = buildReportHtml(evil, { instelling: '<b>evil</b>' })
    expect(html).not.toContain('<img onerror=alert(1)>')
    expect(html).not.toContain('<script>alert')
    expect(html).not.toContain('<svg onload=alert(2)>')
    expect(html).not.toContain('<b>evil</b>')
    expect(html).toContain('&lt;img onerror=alert(1)&gt;')
    expect(html).toContain('&lt;script&gt;')
    expect(html).toContain('&lt;svg onload=alert(2)&gt;')
    expect(html).toContain('&lt;b&gt;evil&lt;/b&gt;')
  })

  it('gives each section a heading under the single h1 (#424)', () => {
    const html = buildReportHtml({ ...fullSpec, conclusie: '# Kort\nDe instroom steeg.' })
    const kop = n => [...html.matchAll(new RegExp(`<h${n}[ >][^]*?</h${n}>`, 'g'))].map(m => m[0].replace(/<[^>]+>/g, ''))
    expect(kop(1)).toEqual(['Instroom ROC van Flevoland 2018–2024'])
    expect(kop(2)).toEqual(expect.arrayContaining(['Reikwijdte', 'Gekozen definities', 'Visualisaties', 'Conclusie', 'Bronnen']))
    expect(kop(3)).toEqual(expect.arrayContaining(['Instroom per jaar', 'Kort']))
  })
})

describe('figure JSON in an inline script (#474)', () => {
  const TITLE = '</script><img src=x onerror=alert(1)>'
  const figureJson = JSON.stringify({ data: [], layout: { title: TITLE } })
  const html = buildReportHtml({ ...fullSpec, visualisaties: [{ titel: 'Evil', figure_json: figureJson }] })

  it('leaves only the structural script tags in the report', () => {
    expect(html).not.toContain('</script><img')
    expect(html.match(/<script/g).length).toBe(html.match(/<\/script>/g).length)
  })

  it('renders a report title with </script> as chart text, not as markup', () => {
    const seen = runPage(html)
    expect(seen.images).toBe(0)
    expect(seen.dialogs).toEqual([])
    expect(seen.errors).toEqual([])
    expect(seen.plots).toHaveLength(1)
    expect(seen.plots[0][1]).toEqual([])
    expect(seen.plots[0][2].title).toBe(TITLE)
  })
})

// The light colours tools/plot.py bakes into a figure stayed in the dark report (#567).
describe('chart colours in a dark report (#567)', () => {
  const CARD = '#1F2937'
  const PLOT_BG = '#111827'
  const figure = { data, layout }
  const report = (...figures) => buildReportHtml({
    ...fullSpec,
    visualisaties: figures.map((f, i) => ({ titel: `G${i}`, figure_json: JSON.stringify(f) })),
  })
  const plotted = (fig, dark) => {
    const seen = runPage(report(fig), { dark })
    expect(seen.errors).toEqual([])
    return { data: seen.plots[0][1], layout: seen.plots[0][2] }
  }

  it('gives title, grid, axis lines and legend dark colours', () => {
    const { layout: l } = plotted(figure, true)
    expect(l.title.font.color).not.toBe('#222')
    expect(contrast(l.title.font.color, CARD)).toBeGreaterThanOrEqual(4.5)
    for (const ax of [l.xaxis, l.yaxis]) {
      expect(ax.gridcolor).not.toBe('#f0f0f0')
      expect(ax.linecolor).not.toBe('#ccc')
      expect(luminance(ax.gridcolor)).toBeLessThan(luminance(ax.linecolor))
      expect(contrast(ax.gridcolor, PLOT_BG)).toBeGreaterThan(1.3)
      expect(contrast(ax.gridcolor, PLOT_BG)).toBeLessThan(3)
    }
    expect(l.legend.bgcolor).not.toBe('rgba(255,255,255,0.8)')
    expect(l.legend.bgcolor).toMatch(/^rgba\(\d+,\d+,\d+,0?\.\d+\)$/)
    expect(l.legend.bordercolor).not.toBe('#ddd')
  })

  it('keeps the other nested layout keys in dark mode', () => {
    const { layout: l } = plotted(figure, true)
    expect(l.title).toMatchObject({ text: 'Instroom per jaar', font: { size: 16 } })
    expect(l.meta).toEqual(layout.meta)
    expect(l.xaxis).toMatchObject({ title: { text: 'Jaar' }, type: 'category', showgrid: true, zeroline: false })
    expect(l.yaxis).toMatchObject({ title: { text: 'Aantal' }, tickformat: ',d' })
    expect(l.legend).toMatchObject({ orientation: 'h', borderwidth: 1 })
    expect(l.plot_bgcolor).toBe(PLOT_BG)
    expect(l.margin.t).toBe(48)
  })

  it('turns a black series light in dark mode and leaves the other colours', () => {
    const { data: d } = plotted(figure, true)
    expect(d[0].marker.color).toBe('#0072B2')
    expect(contrast(d[1].marker.color, PLOT_BG)).toBeGreaterThanOrEqual(4.5)
    expect(contrast(d[2].line.color, PLOT_BG)).toBeGreaterThanOrEqual(4.5)
    expect(d[2].line.width).toBe(2)
    expect(d[3].marker.color[0]).toBe('#B0B0B0')
    expect(d[3].marker.color.slice(1).every(c => contrast(c, PLOT_BG) >= 4.5)).toBe(true)
    expect(d[4].marker.colors.slice(0, 2)).toEqual(['#0072B2', '#F0E442'])
    expect(contrast(d[4].marker.colors[2], CARD)).toBeGreaterThanOrEqual(4.5)
    expect(d[4]).not.toHaveProperty('line')
    expect(d[4].marker).not.toHaveProperty('color')
  })

  it('passes the figure unchanged in light mode', () => {
    const { data: d, layout: l } = plotted(figure, false)
    expect(d).toEqual(data)
    expect(l).toEqual({
      ...layout,
      paper_bgcolor: 'transparent',
      plot_bgcolor: '#F9FAFB',
      margin: { t: 48, r: 24, b: 48, l: 60 },
      font: { color: '#374151', family: 'system-ui,sans-serif', size: 12 },
    })
  })

  it('gives every chart of a dark report the same dark colours', () => {
    const seen = runPage(report(figure, figure), { dark: true })
    expect(seen.errors).toEqual([])
    expect(seen.plots).toHaveLength(2)
    expect(seen.plots[1][1]).toEqual(seen.plots[0][1])
    expect(seen.plots[1][2]).toEqual(seen.plots[0][2])
  })

  it('handles a string title, no title and no axes in dark mode', () => {
    expect(plotted({ data: [], layout: { title: 'x' } }, true).layout.title).toBe('x')
    const bare = plotted({ data: [{ type: 'pie', values: [1] }], layout: {} }, true)
    expect(bare.layout).not.toHaveProperty('title')
    expect(bare.layout).not.toHaveProperty('xaxis')
    expect(bare.layout).not.toHaveProperty('legend')
    expect(bare.data).toEqual([{ type: 'pie', values: [1] }])
    expect(plotted({ layout: {} }, true).data).toBeUndefined()
  })
})

// Under each chart its own source line from code, with a link to the open-data source (#569).
describe('bronregel onder een grafiek (#569)', () => {
  const cbs = {
    bron: 'CBS', dataset: '85423NED',
    tekst: 'CBS · Hoger onderwijs; ingeschrevenen (85423NED), 2019/20 t/m 2024/25, status Voorlopig',
    url: 'https://opendata.cbs.nl/ODataApi/OData/85423NED',
  }
  const duo = {
    bron: 'DUO', dataset: 'p01hoinges',
    tekst: 'DUO · Ingeschrevenen hoger onderwijs (p01hoinges), bestand Ingeschrevenen hbo, 2023/24',
    url: 'https://onderwijsdata.duo.nl/datasets/p01hoinges',
  }
  const report = (...bronnen) => buildReportHtml({
    ...fullSpec,
    visualisaties: bronnen.map((bron, i) => ({ titel: `G${i}`, figure_json: '{"data":[],"layout":{}}', toelichting: `T${i}`, bron })),
  })
  const regels = html => [...html.matchAll(/<p class="vis-bron">([^]*?)<\/p>/g)].map(m => m[1])

  it('toont onder elke grafiek de regel van haar eigen dataset, met de link', () => {
    const html = report(cbs, duo)
    const [eerste, tweede] = regels(html)
    expect(regels(html)).toHaveLength(2)
    expect(eerste).toContain('Bron: CBS · Hoger onderwijs; ingeschrevenen (85423NED), 2019/20 t/m 2024/25, status Voorlopig')
    expect(eerste).toContain('<a href="https://opendata.cbs.nl/ODataApi/OData/85423NED" target="_blank" rel="noopener noreferrer">Bekijk de bron bij CBS</a>')
    expect(tweede).toContain('Bron: DUO · Ingeschrevenen hoger onderwijs (p01hoinges), bestand Ingeschrevenen hbo, 2023/24')
    expect(tweede).toContain('href="https://onderwijsdata.duo.nl/datasets/p01hoinges"')
    expect(tweede).toContain('Bekijk de bron bij DUO')
  })

  it('staat direct onder de grafiek, vóór de toelichting', () => {
    const html = report(cbs)
    expect(html.indexOf('id="rp0"')).toBeLessThan(html.indexOf('class="vis-bron"'))
    expect(html.indexOf('class="vis-bron"')).toBeLessThan(html.indexOf('class="vis-note"'))
  })

  it.each([[null], [undefined], [{}], [{ tekst: '' }]])('zegt "Bron niet vastgesteld" voor bron %j', bron => {
    const [regel] = regels(report(bron))
    expect(regel).toBe('Bron niet vastgesteld')
  })

  it('toont de regel zonder link als de catalogus geen link kent', () => {
    const [regel] = regels(report({ ...cbs, url: null }))
    expect(regel).toBe(`Bron: ${cbs.tekst}`)
    expect(regel).not.toContain('<a ')
  })

  it('maakt alleen van een http(s)-adres een link en escapet aanhalingstekens erin', () => {
    const [vreemd] = regels(report({ ...cbs, url: 'javascript:alert(1)' }))
    expect(vreemd).not.toContain('<a ')
    expect(vreemd).not.toContain('javascript:')
    const [quotes] = regels(report({ ...cbs, url: 'https://example.org/data?q="x"&y=\'z\'' }))
    expect(quotes).toContain('href="https://example.org/data?q=&quot;x&quot;&amp;y=&#39;z&#39;"')
    expect(quotes).not.toContain('"x"')
  })

  it('escapet de tekst van de regel', () => {
    const [regel] = regels(report({ ...cbs, tekst: '<img src=x onerror=alert(1)>', bron: '<b>CBS</b>' }))
    expect(regel).not.toContain('<img')
    expect(regel).toContain('&lt;img src=x onerror=alert(1)&gt;')
    expect(regel).toContain('bij &lt;b&gt;CBS&lt;/b&gt;')
  })

  it('leest in beide thema\'s met genoeg contrast op de kaart', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toMatch(/\.vis-bron\{[^}]*color:#6B7280/)
    expect(contrast('#6B7280', '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
    expect(contrast('#2563EB', '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
    const donker = html.slice(html.indexOf('@media(prefers-color-scheme:dark)'))
    expect(donker).toContain('.vis-bron{color:#9CA3AF}')
    expect(donker).toContain('.vis-bron a{color:#60A5FA}')
    expect(contrast('#9CA3AF', '#1F2937')).toBeGreaterThanOrEqual(4.5)
    expect(contrast('#60A5FA', '#1F2937')).toBeGreaterThanOrEqual(4.5)
  })
})

// The app's theme choice wins over the OS preference (#568): a class on <html> picks the theme, no class
// leaves it to prefers-color-scheme, as before.
describe('rapportthema volgt de app-keuze (#568)', () => {
  const html = buildReportHtml(fullSpec)
  const css = html.slice(html.indexOf('<style>'), html.indexOf('</style>'))
  const donker = css.slice(css.indexOf('@media(prefers-color-scheme:dark)'))

  it('heeft donkere regels voor html.dark, en als terugval voor de OS-voorkeur alleen zonder html.light', () => {
    expect(css).toContain('html.dark body{color:#F9FAFB;background:#111827}')
    expect(css).toContain('html.dark .card{background:#1F2937}')
    expect(donker).toContain('html:not(.light) body{color:#F9FAFB;background:#111827}')
    expect(donker).toContain('html:not(.light) .card{background:#1F2937}')
    // Every dark rule exists in both forms, and a selector list gets the prefix on each part.
    const regels = blok => [...blok.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(m => [m[1].trim(), m[2]])
    const expliciet = regels(css.slice(css.indexOf('html.dark'), css.indexOf('@media(prefers-color-scheme:dark)')))
    const terugval = regels(donker.slice(donker.indexOf('{') + 1))
    expect(expliciet.length).toBeGreaterThan(10)
    expect(terugval.map(([sel, decl]) => [sel.replaceAll('html:not(.light) ', 'html.dark '), decl])).toEqual(expliciet)
    expect(expliciet.every(([sel]) => sel.split(',').every(s => s.startsWith('html.dark ')))).toBe(true)
    expect(donker).not.toMatch(/\{\s*body\{/)
  })

  it('geeft de grafiek donkere kleuren bij html.dark, ook als het OS licht is', () => {
    const seen = runPage(metThema(html, 'dark'), { dark: false })
    expect(seen.errors).toEqual([])
    expect(seen.plots[0][2].plot_bgcolor).toBe('#111827')
    expect(seen.plots[0][2].font.color).toBe('#D1D5DB')
  })

  it('houdt de grafiek licht bij html.light, ook als het OS donker is', () => {
    const seen = runPage(metThema(html, 'light'), { dark: true })
    expect(seen.errors).toEqual([])
    expect(seen.plots[0][2].plot_bgcolor).toBe('#F9FAFB')
    expect(seen.plots[0][2].font.color).toBe('#374151')
  })

  it('volgt zonder klasse de OS-voorkeur, zoals voorheen', () => {
    expect(runPage(html, { dark: true }).plots[0][2].plot_bgcolor).toBe('#111827')
    expect(runPage(html, { dark: false }).plots[0][2].plot_bgcolor).toBe('#F9FAFB')
  })

  // #1685: in modus "Systeem" (geen klasse) volgde de CSS een OS-wissel, de grafiek niet. Een nep-matchMedia met
  // een `change`-listener; `wissel(donker)` zet de voorkeur om en roept de listeners aan, zoals de browser.
  function metWissel(pagina, { donker = false, oudeApi = false, breedte = 1024 } = {}) {
    const seen = { plots: [], react: [], errors: [] }
    const luisteraars = []
    const virtualConsole = new VirtualConsole()
    virtualConsole.on('jsdomError', err => seen.errors.push(err.message))
    const dom = new JSDOM(pagina, {
      runScripts: 'dangerously',
      virtualConsole,
      beforeParse(window) {
        const mq = { matches: donker, media: '(prefers-color-scheme:dark)' }
        if (oudeApi) mq.addListener = fn => luisteraars.push(fn)
        else mq.addEventListener = (type, fn) => { if (type === 'change') luisteraars.push(fn) }
        window.matchMedia = () => mq
        window.innerWidth = breedte
        window.Plotly = {
          newPlot: (el, ...args) => seen.plots.push([el.id, ...args]),
          react: (el, ...args) => seen.react.push([el.id, ...args]),
        }
        seen.wissel = nieuw => {
          mq.matches = nieuw
          luisteraars.forEach(fn => fn({ matches: nieuw, media: mq.media }))
        }
      },
    })
    seen.luisteraars = luisteraars
    seen.dom = dom
    return seen
  }
  const zwart = { data: [{ type: 'bar', x: ['a'], y: [1], marker: { color: '#000000' } }], layout: { title: { text: 'T' } } }
  const metZwart = buildReportHtml({ ...fullSpec, visualisaties: [{ titel: 'G', figure_json: JSON.stringify(zwart) }] })

  it('#1685: tekent zonder klasse de grafiek opnieuw bij een OS-wissel, beide richtingen', () => {
    const seen = metWissel(metZwart, { donker: false })
    expect(seen.errors).toEqual([])
    expect(seen.plots[0][2].plot_bgcolor).toBe('#F9FAFB')
    seen.wissel(true)
    expect(seen.react).toHaveLength(1)
    const [id, data, layout, config] = seen.react[0]
    expect(id).toBe('rp0')
    expect(layout.plot_bgcolor).toBe('#111827')
    expect(layout.font.color).toBe('#D1D5DB')
    expect(data[0].marker.color).toBe('#F9FAFB')
    expect(config).toEqual(seen.plots[0][3])
    seen.wissel(false)
    expect(seen.react).toHaveLength(2)
    expect(seen.react[1][2].plot_bgcolor).toBe('#F9FAFB')
    expect(seen.react[1][2].font.color).toBe('#374151')
    // Uit de figuur zelf opnieuw opgebouwd, niet uit de omgezette data: de zwarte staaf is weer zwart.
    expect(seen.react[1][1][0].marker.color).toBe('#000000')
    expect(seen.errors).toEqual([])
    seen.dom.window.close()
  })

  it('#1685: valt terug op addListener in een oudere browser', () => {
    const seen = metWissel(metZwart, { donker: true, oudeApi: true })
    expect(seen.luisteraars).toHaveLength(1)
    seen.wissel(false)
    expect(seen.react[0][2].plot_bgcolor).toBe('#F9FAFB')
    seen.dom.window.close()
  })

  it('#1685: laat modi Licht en Donker staan bij een OS-wissel', () => {
    for (const [mode, os] of [['light', true], ['dark', false]]) {
      const seen = metWissel(metThema(metZwart, mode), { donker: !os })
      seen.wissel(os)
      expect(seen.react, mode).toEqual([])
      seen.dom.window.close()
    }
  })

  it('#1685: leest de klasse bij elke wissel opnieuw', () => {
    const seen = metWissel(metZwart, { donker: false })
    seen.dom.window.document.documentElement.classList.add('light')
    seen.wissel(true)
    expect(seen.react).toEqual([])
    seen.dom.window.document.documentElement.classList.remove('light')
    seen.wissel(true)
    expect(seen.react[0][2].plot_bgcolor).toBe('#111827')
    seen.dom.window.close()
  })

  it('#1685: houdt op een telefoon de smalle opmaak na een wissel', () => {
    const lang = { ...zwart, layout: { title: { text: 'Een lange titel die op een telefoon zeker over twee regels moet afbreken' } } }
    const pagina = buildReportHtml({ ...fullSpec, visualisaties: [{ titel: 'G', figure_json: JSON.stringify(lang) }] })
    const seen = metWissel(pagina, { donker: false, breedte: 390 })
    // Na de eerste tekenbeurt liet _ng de figuur groeien (Plotly.relayout met height): die hoogte blijft staan.
    seen.dom.window.document.getElementById('rp0').layout = { height: 601 }
    seen.wissel(true)
    const voor = seen.plots[0][2]
    const na = seen.react[0][2]
    expect(na.dragmode).toBe(false)
    expect(na.title.text).toBe(voor.title.text)
    expect(na.title.text).toContain('<br>')
    expect(na.margin).toEqual(voor.margin)
    expect(na.height).toBe(601)
    seen.dom.window.close()
  })
})

// Measured on 390 px (#571): the chart title fell off the right, the legend title beside the items made the
// legend wider than the chart, and the names on the y-axis of horizontal bars left 64 px of plot area.
describe('grafiek op een telefoon (#571)', () => {
  const axis = { showgrid: true, gridcolor: '#f0f0f0', linecolor: '#ccc', zeroline: false }
  const lijn = {
    data: [
      { type: 'scatter', mode: 'lines', name: 'Economie en bedrijfskunde', x: ['2015', '2016'], y: [1, 2] },
      { type: 'scatter', mode: 'lines', name: 'Landbouw en natuurlijke omgeving', x: ['2015', '2016'], y: [2, 3] },
    ],
    layout: {
      title: { text: 'Ingeschrevenen per sector 2015/16–2024/25 naar onderdeel', font: { size: 16, color: '#222' } },
      xaxis: { ...axis, title: { text: 'Studiejaar' }, type: 'category', tickfont: { color: '#333' } },
      yaxis: { ...axis, title: { text: 'Aantal' }, tickformat: ',' },
      legend: { bgcolor: 'rgba(255,255,255,0.8)', bordercolor: '#ddd', borderwidth: 1, orientation: 'h', title: { text: 'Onderdeel' } },
      margin: { t: 60, b: 50, l: 70, r: 20 },
    },
  }
  const namen = ['Hogeschool van Amsterdam', 'HAN University of Applied Sciences', 'Avans']
  const staven = {
    data: [{ type: 'bar', orientation: 'h', x: [3, 2, 1], y: namen, text: ['3', '2', '1'] }],
    layout: { title: { text: 'Kort' }, yaxis: { ...axis, autorange: 'reversed', automargin: true }, xaxis: axis, height: 300, showlegend: false },
  }
  const report = fig => buildReportHtml({ ...fullSpec, visualisaties: [{ titel: 'G', figure_json: JSON.stringify(fig) }] })
  const plotted = (fig, width) => {
    const seen = runPage(report(fig), { width })
    expect(seen.errors).toEqual([])
    return { id: seen.plots[0][0], data: seen.plots[0][1], layout: seen.plots[0][2], dom: seen }
  }

  it('breekt een lange titel af, maakt hem kleiner en geeft de marge erboven ruimte per extra regel', () => {
    const { layout: l } = plotted(lijn, 390)
    expect(l.title.text).toBe('Ingeschrevenen per sector 2015/16–2024/25<br>naar onderdeel')
    expect(l.title.font).toEqual({ size: 14, color: '#222' })
    expect(l.title).not.toHaveProperty('pad')
    expect(l.margin.t).toBe(48 + 17)
  })

  // The title of a stored chart with a note hangs from the top edge (CH-34); wrapped, its first line stuck out above
  // the chart. The note itself is a line under the chart now (#651).
  it('houdt een afgebroken titel met noot binnen de figuur', () => {
    const metNoot = { ...lijn, layout: { ...lijn.layout, title: { ...lijn.layout.title, yref: 'container', yanchor: 'top', y: 0.98, subtitle: { text: 'Afgerond op 10-tallen', font: { size: 11, color: '#666' } } }, margin: { t: 100 } } }
    const { layout: l } = plotted(metNoot, 390)
    expect(l.title).toMatchObject({ yref: 'container', yanchor: 'top', y: 0.98, pad: { t: 10 } })
    expect(l.title).not.toHaveProperty('subtitle')
    expect(l.margin.t).toBe(48 + 17)
    const kort = { ...metNoot, layout: { ...metNoot.layout, title: { ...metNoot.layout.title, text: 'Kort' } } }
    expect(plotted(kort, 390).layout.title).not.toHaveProperty('pad')
  })

  it('zet de legendatitel boven de items en maakt legenda- en tickletters kleiner', () => {
    const { layout: l } = plotted(lijn, 390)
    expect(l.legend.title).toEqual({ text: 'Onderdeel', side: 'top' })
    expect(l.legend.font).toEqual({ size: 11 })
    expect(l.legend).toMatchObject({ orientation: 'h', borderwidth: 1 })
    expect(l.xaxis.tickfont).toEqual({ color: '#333', size: 11 })
    expect(l.yaxis.tickfont).toEqual({ size: 11 })
    expect(l.xaxis).toMatchObject({ title: { text: 'Studiejaar' }, type: 'category', showgrid: true })
  })

  it('breekt lange namen op de y-as van liggende staven af', () => {
    const { layout: l, data: d, id } = plotted(staven, 390)
    expect(l.yaxis.tickvals).toEqual(namen)
    expect(l.yaxis.ticktext).toEqual(['Hogeschool van Amsterdam', 'HAN University of<br>Applied Sciences', 'Avans'])
    expect(l.yaxis).toMatchObject({ autorange: 'reversed', automargin: true })
    expect(d).toEqual([{ ...staven.data[0], textfont: { size: 11 } }])
    expect(id).toBe('rp0')
  })

  it('laat een korte titel, een legenda zonder titel en staande staven met rust', () => {
    const kort = { data: [{ type: 'bar', x: ['HU', 'UU'], y: [1, 2] }], layout: { title: { text: 'Kort' }, legend: { orientation: 'h' }, xaxis: axis } }
    const { layout: l } = plotted(kort, 390)
    expect(l.title).toEqual({ text: 'Kort', font: { size: 14 } })
    expect(l.margin.t).toBe(48)
    expect(l.legend).toEqual({ orientation: 'h', font: { size: 11 } })
    expect(l.xaxis).not.toHaveProperty('tickvals')
  })

  // #740: een veeg over een rapportgrafiek zoomde in waar de lezer wilde scrollen; de chat zette dit al uit (#614).
  it('zet op een telefoon de sleepzoom uit, zodat een veeg de pagina scrolt', () => {
    expect(plotted(lijn, 390).layout.dragmode).toBe(false)
    expect(plotted(staven, 390).layout.dragmode).toBe(false)
    expect(plotted(lijn, 1024).layout).not.toHaveProperty('dragmode')
  })

  it('verandert niets op een breed scherm', () => {
    const { layout: l, data: d } = plotted(lijn, 1024)
    expect(l.title).toEqual(lijn.layout.title)
    expect(l.legend).toEqual(lijn.layout.legend)
    expect(l.xaxis).toEqual(lijn.layout.xaxis)
    expect(d).toEqual(lijn.data)
    expect(plotted(staven, 1024).layout.yaxis).toEqual(staven.layout.yaxis)
  })

  it('zet op een telefoon de badge onder de titel, breekt lange woorden en vergroot de kleinste letters', () => {
    const html = buildReportHtml(fullSpec)
    expect(phoneCss(html)).toContain('.header-top{flex-direction:column}')
    expect(phoneCss(html)).toContain('.header-label,.section-label,.manifest,.footer{font-size:.75rem}')
    expect(html).toContain('.header h1,.vraag-text,.scope-col li,.def-desc,.vis-note,.vis-noot,.vis-bron,.prose,.bronnen li,.manifest{overflow-wrap:anywhere}')
  })
})

describe('manifest (#345)', () => {
  const manifest = {
    model: 'anthropic/claude-sonnet-4-6',
    model_naam: 'Claude Sonnet',
    model_versie: 'claude-sonnet-4-6-20250929',
    sampling: { seed: 42, seed_toegepast: false, temperature: 0, temperature_toegepast: true },
    prompt_hash: 'abc123def456',
    catalogus: 'bd4942907ddd',
    app: '2.2.0',
    data_as_of: [
      { bron: 'cbs', dataset: '85423NED', laatste_update: '2026-09-15', periodestatus: ['Voorlopig'] },
      { bron: 'duo', dataset: 'p01hoinges', herladen_op: '11-10-2026' },
      { bron: 'uwv', dataset: 'uwv-open-match-data', peilmoment: 'peildatum 2023-05-16' },
    ],
    gemaakt_op: '12-10-2026',
  }

  it('toont de verantwoording compact in rapport en export', () => {
    const html = buildReportHtml({ ...fullSpec, manifest })
    expect(html).toContain('Verantwoording:')
    expect(html).toContain('model Claude Sonnet (claude-sonnet-4-6-20250929)')
    expect(html).not.toContain('anthropic/')
    expect(html).toContain('seed niet toegepast')
    expect(html).toContain('prompt abc123def456')
    expect(html).toContain('catalogus bd4942907ddd')
    expect(html).toContain('CBS 85423NED (bijgewerkt 2026-09-15, status Voorlopig)')
    expect(html).toContain('DUO p01hoinges (herladen 11-10-2026)')
    expect(html).toContain('UWV uwv-open-match-data (peildatum 2023-05-16)')
  })

  it('noemt de commit kort na de appversie, en zonder commit blijft de regel zoals ze was (#1123)', () => {
    const met = buildReportHtml({ ...fullSpec, manifest: { ...manifest, commit: '7d3488aa' } })
    expect(met).toContain('catalogus bd4942907ddd · app 2.2.0 (commit 7d3488aa)')
    const zonder = buildReportHtml({ ...fullSpec, manifest })
    expect(zonder).toContain('catalogus bd4942907ddd · app 2.2.0<')
    expect(zonder).not.toContain('commit')
  })

  it('een ouder manifest zonder model_naam toont het id zonder provider (BEV-10)', () => {
    const { model_naam: _weg, ...ouder } = manifest
    const html = buildReportHtml({ ...fullSpec, manifest: { ...ouder, model: 'azure_ai/claude-sonnet-5-5' } })
    expect(html).toContain('model claude-sonnet-5-5 (claude-sonnet-4-6-20250929)')
    expect(html).not.toContain('azure_ai/')
  })

  it('zonder manifest geen verantwoordingsblok', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).not.toContain('Verantwoording:')
  })
})

describe('rapportgrafiek op een telefoon, restpunten (#579)', () => {
  const noot = 'De aantallen zijn door CBS afgerond op 10-tallen: een<br>som, verschil of percentage daarvan is niet exact.'
  const metTitel = (text, extra = {}) => ({
    data: [{ type: 'scatter', mode: 'lines+markers+text', x: [2019, 2020], y: [2350, 2060], text: ['2.350', '2.060'] }],
    layout: { title: { text, font: { size: 16, color: '#222' }, yref: 'container', yanchor: 'top', y: 0.98, ...extra }, margin: { t: 100, b: 50, l: 70, r: 20 } },
  })
  const rapport = (titel, fig) => buildReportHtml({ ...fullSpec, visualisaties: [{ titel, figure_json: JSON.stringify(fig) }] })
  const getekend = (html, width) => {
    const seen = runPage(html, { width })
    expect(seen.errors).toEqual([])
    return { data: seen.plots[0][1], layout: seen.plots[0][2] }
  }
  const vis = html => html.slice(html.indexOf('<div class="vis">'), html.indexOf('<div class="card"><div class="plot-img"'))
  const onderGrafiek = html => html.slice(html.indexOf('</script>', html.indexOf('<div id="rp0"')), html.indexOf('<p class="vis-bron">'))

  describe('punt 1: de titel één keer', () => {
    it('laat een figuurtitel die gelijk is aan de kop weg en zet de noot als tekst onder de grafiek', () => {
      const html = rapport("Studenten mbo 3 handel 2019/'20-2025/'26", metTitel("Studenten mbo 3 handel 2019/'20–2025/'26", { subtitle: { text: noot } }))
      expect(vis(html)).toMatch(/<h3 class="vis-title">[^<]*<\/h3>\s*$/)
      expect(onderGrafiek(html)).toMatch(/^<\/script>\s*<p class="vis-noot">De aantallen zijn door CBS afgerond op 10-tallen: een som, verschil of percentage daarvan is niet exact\.<\/p>\s*$/)
      for (const width of [390, 1024]) {
        const { layout: l } = getekend(html, width)
        expect(l).not.toHaveProperty('title')
        expect(l.margin.t).toBe(16)
      }
    })

    it('negeert hoofdletters, witruimte, streepjes en een punt aan het eind', () => {
      const html = rapport('Instroom  per jaar.', metTitel('instroom per jaar'))
      expect(getekend(html, 390).layout).not.toHaveProperty('title')
      expect(html).not.toContain('class="vis-noot"')
    })

    it('laat een figuurtitel die meer zegt dan de kop staan, met de noot als tekst onder de grafiek', () => {
      const html = rapport('Ingeschrevenen per hogeschool 2024/25', metTitel('Ingeschrevenen per hogeschool 2024/25 (afgerond op tientallen)', { subtitle: { text: noot } }))
      const { layout: l } = getekend(html, 1024)
      expect(l.title.text).toBe('Ingeschrevenen per hogeschool 2024/25 (afgerond op tientallen)')
      expect(l.title).not.toHaveProperty('subtitle')
      expect(l.margin.t).toBe(48)
      expect(onderGrafiek(html)).toContain('<p class="vis-noot">De aantallen zijn door CBS afgerond op 10-tallen: een som,')
    })

    it('houdt de figuurtitel als het model geen kop gaf (de kop is dan "Visualisatie 1")', () => {
      const html = rapport('', metTitel('Instroom per jaar'))
      expect(html).toContain('<h3 class="vis-title">Visualisatie 1</h3>')
      expect(getekend(html, 1024).layout.title.text).toBe('Instroom per jaar')
    })

    it('zet de noot als platte tekst neer', () => {
      const html = rapport('HO', metTitel('HO', { subtitle: { text: 'a<img src=x onerror=alert(1)>b "c"' } }))
      expect(onderGrafiek(html)).toContain('<p class="vis-noot">ab &quot;c&quot;</p>')
      expect(html).not.toContain('<img src=x')
    })

    it('geeft de noot in een donker rapport een gedempte kleur', () => {
      expect(rapport('HO', metTitel('HO', { subtitle: { text: noot } }))).toMatch(/html\.dark \.vis-noot\{color:#9CA3AF\}/)
    })
  })

  describe('punt 2: jaartallen niet gekanteld', () => {
    const jaren = (x, extra = {}) => ({
      data: [{ type: 'scatter', mode: 'lines', x, y: x.map((_, i) => i) }],
      layout: { title: { text: 'T' }, xaxis: { type: 'category', categoryorder: 'category ascending', ...extra } },
    })
    const tien = Array.from({ length: 10 }, (_, i) => 2015 + i)

    it('toont op een telefoon om het andere jaar een label, met het laatste jaar erbij', () => {
      expect(getekend(rapport('G', jaren(tien)), 390).layout.xaxis).toMatchObject({ tickmode: 'linear', tick0: 1, dtick: 2, type: 'category' })
      const schooljaren = ["2019/'20", "2020/'21", "2021/'22", "2022/'23", "2023/'24", "2024/'25", "2025/'26"]
      expect(getekend(rapport('G', jaren(schooljaren)), 390).layout.xaxis).toMatchObject({ tickmode: 'linear', tick0: 0, dtick: 2 })
    })

    it('slaat meer jaren over naarmate er meer zijn', () => {
      const twintig = Array.from({ length: 20 }, (_, i) => `${2005 + i}/${String(6 + i).padStart(2, '0')}`)
      const { xaxis } = getekend(rapport('G', jaren(twintig)), 390).layout
      expect(xaxis.dtick).toBeGreaterThan(2)
      expect((twintig.length - 1 - xaxis.tick0) % xaxis.dtick).toBe(0)
    })

    it('laat weinig jaren, namen, een breed scherm en een eigen tickkeuze met rust', () => {
      expect(getekend(rapport('G', jaren([2023, 2024, 2025])), 390).layout.xaxis).not.toHaveProperty('dtick')
      const namen = ['Avans', 'Fontys', 'HAN', 'HvA', 'HR', 'HU', 'Saxion', 'Windesheim', 'Zuyd', 'Inholland']
      expect(getekend(rapport('G', jaren(namen)), 390).layout.xaxis).not.toHaveProperty('dtick')
      expect(getekend(rapport('G', jaren(tien)), 1024).layout.xaxis).not.toHaveProperty('dtick')
      expect(getekend(rapport('G', jaren(tien, { tickvals: [2015, 2024] })), 390).layout.xaxis).not.toHaveProperty('dtick')
    })
  })

  describe('punt 3 en 4: het plotvlak groeit mee', () => {
    const lijn = { data: [{ type: 'scatter', mode: 'lines', x: [1, 2], y: [1, 2] }], layout: { title: { text: 'T' } } }

    it('maakt een te laag plotvlak op een telefoon minstens 220 px hoog', async () => {
      const seen = await runPageNaTekenen(rapport('G', lijn), { plotH: 159 })
      expect(seen.errors).toEqual([])
      expect(seen.relayout).toEqual([{ height: 420 + 220 - 159 }])
      expect(seen.height).toBe(`${420 + 220 - 159}px`)
    })

    it('laat een plotvlak dat hoog genoeg is, en een breed scherm, met rust', async () => {
      expect((await runPageNaTekenen(rapport('G', lijn), { plotH: 240 })).relayout).toEqual([])
      expect((await runPageNaTekenen(rapport('G', lijn), { width: 1024, plotH: 120 })).relayout).toEqual([])
    })

    it('geeft elke rij liggende staven ruimte voor de langste afgebroken naam', async () => {
      const namen = Array.from({ length: 12 }, (_, i) => (i === 3 ? 'HAN University of Applied Sciences' : `Hogeschool ${i}`))
      const staven = {
        data: [{ type: 'bar', orientation: 'h', x: namen.map((_, i) => i), y: namen }],
        layout: { title: { text: 'T' }, yaxis: { autorange: 'reversed', automargin: true }, height: 466 },
      }
      // Twaalf rijen van twee regels: 12 × (2 × 14 + 4) = 384 px plotvlak.
      const seen = await runPageNaTekenen(rapport('G', staven), { plotH: 300 })
      expect(seen.errors).toEqual([])
      expect(seen.relayout).toEqual([{ height: 420 + 384 - 300 }])
    })
  })

  it('maakt waardelabels op een telefoon even groot als de ticks', () => {
    const fig = { data: [{ type: 'scatter', mode: 'lines+text', x: [1, 2], y: [1, 2], text: ['1', '2'] }, { type: 'scatter', x: [1, 2], y: [2, 3] }], layout: {} }
    const { data } = getekend(rapport('G', fig), 390)
    expect(data[0].textfont).toEqual({ size: 11 })
    expect(data[1]).not.toHaveProperty('textfont')
    expect(getekend(rapport('G', fig), 1024).data).toEqual(fig.data)
  })
})

// #651: de afrondingsnoot stond als ondertitel van 11 px in de figuur, of (titel gelijk aan de kop) als tekst boven de
// grafiek. Nu altijd als tekstregel onder de grafiek, vóór de bronregel; de figuur zelf draagt hem niet meer.
describe('afrondingsnoot onder een rapportgrafiek (#651)', () => {
  const NOOT = 'De aantallen zijn door CBS afgerond op 10-tallen: een som, verschil of percentage daarvan is niet exact.'
  const BRON = { bron: 'CBS', dataset: '85423NED', tekst: 'CBS · Hoger onderwijs; ingeschrevenen (85423NED)' }
  const figuur = (titel, meta = { afrondingsnoot: NOOT }) => ({
    data: [{ type: 'bar', x: ['2023', '2024'], y: [1, 2] }],
    layout: { title: { text: titel, font: { size: 16, color: '#222' } }, margin: { t: 60 }, meta },
  })
  const rapport = (kop, fig) => buildReportHtml({ ...fullSpec, visualisaties: [{ titel: kop, figure_json: JSON.stringify(fig), bron: BRON }] })
  const naGrafiek = new RegExp(`</script>\\s*<p class="vis-noot">${NOOT}</p>\\s*<p class="vis-bron">`)

  it('zet de noot na de grafiek en vóór de bronregel als de figuurtitel gelijk is aan de kop', () => {
    const html = rapport('Ingeschrevenen HO', figuur('Ingeschrevenen HO'))
    expect(html).toMatch(naGrafiek)
    expect(html.match(/class="vis-noot"/g)).toHaveLength(1)
    const seen = runPage(html)
    expect(seen.errors).toEqual([])
    expect(seen.plots[0][2]).not.toHaveProperty('title')
  })

  it('doet hetzelfde als de figuurtitel blijft staan', () => {
    const html = rapport('Ingeschrevenen', figuur('Ingeschrevenen HO per jaar'))
    expect(html).toMatch(naGrafiek)
    expect(runPage(html).plots[0][2].title).toEqual({ text: 'Ingeschrevenen HO per jaar', font: { size: 16, color: '#222' } })
  })

  it('haalt de ondertitel uit een bewaarde figuur, ook in het ingebedde figuurJSON', () => {
    const oud = figuur('Ingeschrevenen HO per jaar', undefined)
    oud.layout.title.subtitle = { text: 'De aantallen zijn door CBS afgerond op 10-tallen: een<br>som, verschil of percentage daarvan is niet exact.', font: { size: 11, color: '#666' } }
    oud.layout.margin = { t: 100 }
    for (const kop of ['Ingeschrevenen HO per jaar', 'Ingeschrevenen']) {
      const html = rapport(kop, oud)
      expect(html).toMatch(naGrafiek)
      expect(html).not.toContain('subtitle')
      for (const dark of [false, true]) {
        const seen = runPage(html, { dark })
        expect(seen.plots[0][2].title?.subtitle).toBeUndefined()
        expect(seen.plots[0][2].margin.t).toBeLessThanOrEqual(48)
      }
    }
  })

  it('zet de noot geëscaped neer', () => {
    const html = rapport('HO', figuur('HO', { afrondingsnoot: '<img src=x onerror=alert(1)> & "c"' }))
    expect(html).toContain('<p class="vis-noot">&lt;img src=x onerror=alert(1)&gt; &amp; &quot;c&quot;</p>')
    expect(runPage(html).images).toBe(0)
  })

  it('heeft zonder afronding geen noot', () => {
    expect(rapport('HO', figuur('HO', { data: [] }))).not.toContain('class="vis-noot"')
    expect(buildReportHtml(fullSpec)).not.toContain('class="vis-noot"')
  })

  it('geeft de noot de maat van de bronregel, afbreken in lange woorden en een donkere regel', () => {
    const html = rapport('HO', figuur('HO'))
    const regel = sel => html.match(new RegExp(`\\n\\s*\\${sel}\\{([^}]*)\\}`))?.[1] ?? ''
    expect(regel('.vis-noot')).toContain('font-size:.8rem')
    expect(regel('.vis-bron')).toContain('font-size:.8rem')
    expect(regel('.vis-noot')).toContain('margin-top:8px')
    expect(html).toMatch(/[,\n ]\.vis-noot,[^{]*\{overflow-wrap:anywhere\}/)
    expect(html).toMatch(/html\.dark \.vis-noot\{color:#9CA3AF\}/)
    expect(html).toMatch(/html:not\(\.light\) \.vis-noot\{color:#9CA3AF\}/)
  })
})

// De PDF in Npuls-huisstijl (#1037): logo en de productnaam (#1122) in de kop, Npuls-kleuren en -letter, alleen in print.
describe('printstijl in Npuls-huisstijl (#1037)', () => {
  const bron = {
    bron: 'CBS', tekst: 'CBS · Hoger onderwijs (85423NED)', url: 'https://opendata.cbs.nl/ODataApi/OData/85423NED',
  }
  const html = buildReportHtml({
    ...fullSpec,
    visualisaties: [{ ...fullSpec.visualisaties[0], bron }],
    manifest: { model: 'x/y', app: '2.2.0' },
  }, { instelling: 'ROC van Flevoland' })
  const css = html.slice(html.indexOf('<style>') + 7, html.indexOf('</style>'))
  const regels = parseRules(css)
  const print = regels.filter(r => r.media === '@media print')
  const scherm = regels.filter(r => r.media === null)
  const decl = (body, eigenschap) => body.match(new RegExp(`(?:^|;)${eigenschap}:([^;]+)`))?.[1]
  const printRegel = selector => print.filter(r => r.selectors.includes(selector)).map(r => r.body).join(';')

  it('zet het Npuls-logo inline in de kop, met de productnaam openEDUdata+ ernaast (#1122)', () => {
    const doc = new JSDOM(html).window.document
    const merk = doc.querySelector('.header > .print-merk')
    const svg = merk.querySelector('svg')
    expect(svg.getAttribute('aria-hidden')).toBe('true')
    expect(svg.getAttribute('viewBox')).toBe('0 0 72 72')
    expect(svg.querySelector('g').getAttribute('fill')).toBe('#000000')
    expect(svg.querySelectorAll('circle')).toHaveLength(70)
    expect(merk.textContent.trim()).toBe('openEDUdata+')
    // Het label "Rapport" blijft.
    expect(doc.querySelector('.header-label').textContent).toBe('Rapport')
  })

  it('toont het logoblok alleen in print', () => {
    expect(scherm.filter(r => r.selectors.includes('.print-merk')).map(r => r.body)).toEqual(['display:none'])
    expect(decl(printRegel('.print-merk'), 'display')).toBe('flex')
  })

  it('zet in print de Npuls-letter, zonder lettertypebestand: body 400, koppen 600', () => {
    expect(decl(printRegel('body'), 'font-family')).toBe('"General Sans",Inter,Arial,sans-serif')
    expect(decl(printRegel('body'), 'font-weight')).toBe('400')
    for (const kop of ['.header h1', '.section-label', '.vis-title', '.scope-title', '.prose h3']) {
      expect(decl(printRegel(kop), 'font-weight')).toBe('600')
    }
    expect(css).not.toContain('@font-face')
    expect(css).not.toContain('url(')
    expect(css).not.toContain('@import')
  })

  it('vraagt geen lettertype of logo van buiten op: alleen de bronlink noemt een adres', () => {
    expect(html).not.toContain('<link')
    expect(html).not.toContain('<img')
    expect(html).not.toMatch(/src="https?:/)
    const zonderBronlinks = html.replace(/<a href="https:\/\/opendata\.cbs\.nl\/[^"]*"/g, '<a')
    expect(zonderBronlinks).not.toMatch(/https?:\/\//)
    expect(runPage(html).images).toBe(0)
  })

  it('kleurt in print de titel oranje en groot, links en nadruk blauw, tekst zwart, chips en bronblok roze', () => {
    expect(decl(printRegel('.header h1'), 'color')).toBe(NPULS.oranje)
    expect(parseInt(decl(printRegel('.header h1'), 'font-size'), 10)).toBeGreaterThanOrEqual(24)
    expect(decl(printRegel('a'), 'color')).toBe(NPULS.blauw)
    expect(decl(printRegel('strong'), 'color')).toBe(NPULS.blauw)
    expect(decl(printRegel('body'), 'color')).toBe('#000000')
    for (const vlak of ['.meta-chip', '.vis-bron', '.manifest']) {
      expect(decl(printRegel(vlak), 'background')).toBe(NPULS.roze)
      expect(decl(printRegel(vlak), 'color')).toBe(NPULS.zwart)
      // Zonder deze regel laat Chrome de achtergrond in de PDF weg.
      expect(decl(printRegel(vlak), 'print-color-adjust')).toBe('exact')
    }
  })

  // Elke tekstkleur van de printregels op de achtergrond waar ze staat: die van de regel zelf, roze binnen een
  // roze vlak, anders wit. Grote tekst (vanaf 18 pt = 24 px) hoeft alleen 3:1.
  const rozeVlakken = print.filter(r => decl(r.body, 'background') === NPULS.roze).flatMap(r => r.selectors)
  const achtergrond = (selector, body) => decl(body, 'background')
    || (rozeVlakken.some(v => selector === v || selector.startsWith(`${v} `)) ? NPULS.roze : NPULS.wit)
  const paren = print.flatMap(r => r.selectors.map(selector => ({
    selector,
    tekst: decl(r.body, 'color'),
    grond: achtergrond(selector, r.body),
    groot: (parseInt(decl(r.body, 'font-size'), 10) || 0) >= 24,
  }))).filter(p => p.tekst)

  it('haalt met elke tekstkleur van de printstijl 4,5:1, behalve op tekst van 18 pt of groter', () => {
    expect(paren.length).toBeGreaterThan(20)
    for (const { selector, tekst, grond, groot } of paren) {
      expect(contrast(tekst, grond), `${selector}: ${tekst} op ${grond}`).toBeGreaterThanOrEqual(groot ? 3 : 4.5)
    }
  })

  it('gebruikt oranje alleen op grote tekst, blauw alleen op wit en op roze alleen zwart', () => {
    expect(contrast(NPULS.oranje, NPULS.wit)).toBeLessThan(4.5)
    expect(contrast(NPULS.blauw, NPULS.roze)).toBeLessThan(4.5)
    expect(contrast(NPULS.zwart, NPULS.roze)).toBeGreaterThanOrEqual(15)
    expect(paren.filter(p => p.tekst === NPULS.oranje).every(p => p.groot)).toBe(true)
    expect(paren.filter(p => p.tekst === NPULS.blauw).every(p => p.grond === NPULS.wit)).toBe(true)
    expect(paren.filter(p => p.grond === NPULS.roze).every(p => p.tekst === NPULS.zwart)).toBe(true)
  })

  // Een lichte schermkleur die de printstijl niet overschrijft, komt in de PDF op wit (de browser drukt zonder
  // print-color-adjust geen achtergrond af). De donkere regels gelden niet: de printhandler zet html.light.
  it('laat in print alleen schermkleuren staan die op wit 4,5:1 halen', () => {
    const inPrint = new Set(paren.map(p => p.selector))
    const over = scherm.flatMap(r => r.selectors.map(selector => ({ selector, tekst: decl(r.body, 'color') })))
      .filter(p => p.tekst && !p.selector.startsWith('html.dark ') && !inPrint.has(p.selector))
    expect(over.length).toBeGreaterThan(0)
    for (const { selector, tekst } of over) {
      expect(contrast(tekst, NPULS.wit), `${selector}: ${tekst}`).toBeGreaterThanOrEqual(4.5)
    }
  })
})

// #1075: een pipetabel, een genummerde lijst en punten in de conclusie stonden als ruwe tekst in de viewer, de
// HTML-download en de PDF (en <li> zonder <ul>). Nu echte <table>, <ol> en <ul>, zoals de Word-export al deed.
// De vaste conclusie staat ook in tests/fixtures/rapport_docx: de Python-lezer krijgt dezelfde HTML.
describe('tabel en lijsten in de conclusie (#1075)', () => {
  const fixture = naam => readFileSync(join(__dirname, '..', '..', '..', 'tests', 'fixtures', 'rapport_docx', naam), 'utf-8')
  const conclusie = fixture('conclusie-tabel.md').trimEnd()
  const html = buildReportHtml({ ...fullSpec, conclusie })
  const prose = new JSDOM(html).window.document.querySelector('.conf .prose')

  it('maakt de HTML die de lezers van een bewaard rapport verwachten', () => {
    expect(prose.innerHTML).toBe(fixture('conclusie-tabel.html').trimEnd())
  })

  it('maakt van een pipetabel een <table> met kopcellen en datacellen, zonder de ruwe regels', () => {
    expect([...prose.querySelectorAll('thead th')].map(th => th.textContent)).toEqual(['Sector', 'Instroom'])
    expect([...prose.querySelectorAll('tbody tr')].map(tr => [...tr.querySelectorAll('td')].map(td => td.textContent)))
      .toEqual([['Economie', '1.200'], ['Techniek', '950'], ['Zorg <b>x</b>', '1.100']])
    expect(prose.querySelector('tbody td:nth-child(2)').style.textAlign).toBe('right')
    expect(prose.querySelector('tbody td:nth-child(2) strong').textContent).toBe('1.200')
    expect(prose.textContent).not.toContain('|')
    expect(html).not.toContain('|---')
  })

  it('accepteert elke uitlijning en vult een korte rij aan tot de breedte van de kop', () => {
    const t = buildReportHtml({ ...fullSpec, conclusie: '| a | b | c |\n|:--|:-:|--:|\n| 1 |\n| 1 | 2 | 3 | 4 |' })
    const tabel = new JSDOM(t).window.document.querySelector('.prose table')
    expect([...tabel.querySelectorAll('th')].map(th => th.style.textAlign)).toEqual(['left', 'center', 'right'])
    expect([...tabel.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => td.textContent)))
      .toEqual([['1', '', ''], ['1', '2', '3']])
  })

  it('laat pipe-regels zonder scheidingsregel tekst', () => {
    const t = buildReportHtml({ ...fullSpec, conclusie: '| a | b |\n| 1 | 2 |' })
    expect(t).toContain('<div class="prose"><p>| a | b |<br>| 1 | 2 |</p></div>')
  })

  it('maakt van 1./2) regels een <ol> en van -/* regels een <ul>, zonder losse <li>', () => {
    expect(prose.querySelector('ol').outerHTML).toBe('<ol><li>Eerst economie</li><li>Dan zorg</li></ol>')
    expect([...prose.querySelectorAll('ul li')].map(li => li.textContent)).toEqual(['Een punt', 'Nog een <script>'])
    expect([...prose.querySelectorAll('li')].every(li => ['UL', 'OL'].includes(li.parentElement.tagName))).toBe(true)
    const kort = buildReportHtml({ ...fullSpec, conclusie: '1. a\n2. b' })
    expect(kort).toContain('<div class="prose"><ol><li>a</li><li>b</li></ol></div>')
  })

  it('zet geen blok in een <p>', () => {
    expect(prose.querySelectorAll('p table, p ol, p ul, p h3, p p')).toHaveLength(0)
    expect([...prose.children].map(el => el.tagName)).toEqual(['H3', 'P', 'DIV', 'OL', 'UL', 'P'])
  })

  it('laat tekst van het model ge-escapet in cellen, punten en alinea’s; vet en koppen werken', () => {
    const t = buildReportHtml({ ...fullSpec, conclusie: '### Kop <i>\n| <script>x</script> | **a & b** |\n|---|---|\n| <b>c</b> | d |\n\n- <img src=x onerror=1> **vet**\n1. & <svg>\n\ntekst <b>niet</b> & meer' })
    const p = new JSDOM(t).window.document.querySelector('.conf .prose')
    expect(p.querySelectorAll('script, img, svg, i, b')).toHaveLength(0)
    expect(t).toContain('<h3>Kop &lt;i&gt;</h3>')
    expect(t).toContain('<th>&lt;script&gt;x&lt;/script&gt;</th><th><strong>a &amp; b</strong></th>')
    expect(t).toContain('<td>&lt;b&gt;c&lt;/b&gt;</td>')
    expect(t).toContain('<ul><li>&lt;img src=x onerror=1&gt; <strong>vet</strong></li></ul><ol><li>&amp; &lt;svg&gt;</li></ol>')
    expect(t).toContain('<p>tekst &lt;b&gt;niet&lt;/b&gt; &amp; meer</p>')
  })

  // Leesbaar in donker, in print en op een telefoon: randen, een vette kop, scrollen in plaats van uit de kaart
  // lopen, en in print geen rij over twee pagina's.
  it('heeft randen en een vette kop, scrolt op een telefoon en breekt in print geen rij af', () => {
    const scherm = html.slice(html.indexOf('<style>'), html.indexOf('@media print{'))
    expect(scherm).toContain('.tabel-scroll{overflow-x:auto;')
    expect(scherm).toMatch(/\.prose th,\.prose td\{border:1px solid #E5E7EB;/)
    expect(scherm).toMatch(/\.prose th\{font-weight:700;/)
    expect(html).toContain('html.dark .prose th,html.dark .prose td{border-color:#374151}')
    expect(html).toContain('html:not(.light) .prose th{color:#F9FAFB;background:#111827}')
    expect(PRINT_CSS).toContain('.prose tr{break-inside:avoid;page-break-inside:avoid}')
    expect(PRINT_CSS).toContain('.prose thead{display:table-header-group}')
    expect(PRINT_CSS).toContain(`.prose th,.prose td{border-color:${NPULS.zwart}}`)
  })
})

// Een grafiek in het rapport heeft een tekstalternatief, zoals in de chat (figuurBeschrijving.js): één afbeelding met
// die naam, waarbinnen Plotly's SVG presentational is (#1409).
describe('tekstalternatief van een rapportgrafiek (#1409)', () => {
  const figuur = {
    data: [{ type: 'bar', name: 'Instroom', x: ['2022', '2023', '2024'], y: [1200, 1350, 1410] }],
    layout: { title: { text: 'Instroom per jaar' }, xaxis: { title: { text: 'Jaar' } }, yaxis: { title: { text: 'Studenten' } } },
  }
  const metFiguur = (f, titel = 'Instroom per jaar') => buildReportHtml({
    ...fullSpec, visualisaties: [{ titel, figure_json: JSON.stringify(f) }],
  })
  const imgs = html => new JSDOM(html).window.document.querySelectorAll('.vis [role="img"]')

  it('geeft de grafiek precies één role="img" met de beschrijving van haar figuur als naam, om de plot heen', () => {
    const gevonden = imgs(metFiguur(figuur))
    expect(gevonden).toHaveLength(1)
    expect(gevonden[0].querySelector('#rp0')).not.toBeNull()
    expect(gevonden[0].getAttribute('aria-label')).toBe(figuurBeschrijving(figuur))
    expect(gevonden[0].getAttribute('aria-label')).toContain('Staafdiagram: Instroom per jaar')
  })

  it('escapet de naam, en noemt een figuur zonder data naar haar kop', () => {
    const lastig = { ...figuur, layout: { title: { text: 'A "B" & <C>' } } }
    expect(imgs(metFiguur(lastig))[0].getAttribute('aria-label')).toBe(figuurBeschrijving(lastig))
    expect(imgs(metFiguur({ data: [], layout: {} }, 'Leeg'))[0].getAttribute('aria-label')).toBe('Grafiek: Leeg')
  })

  // Een getagde PDF van Chromium maakte van elk SVG-deel van Plotly een /Figure zonder /Alt; daarom na elke tekenbeurt
  // role="none" op alles wat Plotly tekent (de browsertest staat in tests/e2e/rapport-toegankelijkheid.spec.js).
  it('maakt na elke tekenbeurt wat Plotly tekent presentational', () => {
    const html = metFiguur(figuur)
    expect(html).toContain("_e.querySelectorAll('*'),function(n){n.setAttribute('role','none')}")
    expect(html).toContain("_e.on('plotly_afterplot',_pr)")
  })
})

// Contrast van het rapport op het scherm (#1411): de kop, de reikwijdte in het donkere thema en de voet in het lichte.
describe('contrast van het rapport (#1411)', () => {
  const html = buildReportHtml({ ...fullSpec, manifest: { model: 'x/y', app: '2.2.0' } })
  const css = html.slice(html.indexOf('<style>') + 7, html.indexOf('</style>'))
  const regels = parseRules(css)
  const kleur = (selector, media) => regels
    .filter(r => r.media === media && r.selectors.includes(selector))
    .map(r => r.body.match(/(?:^|;)color:([^;]+)/)?.[1]).filter(Boolean).at(-1)

  it('haalt in het donkere thema 4,5:1 voor kop-label en reikwijdte op de kaart', () => {
    for (const selector of ['.header-label', '.scope-yes', '.scope-no']) {
      for (const [prefix, media] of [['html.dark', null], ['html:not(.light)', '@media(prefers-color-scheme:dark)']]) {
        const tekst = kleur(`${prefix} ${selector}`, media)
        expect(tekst, `${prefix} ${selector}`).toBeDefined()
        expect(contrast(tekst, '#1F2937'), `${selector}: ${tekst}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('haalt voor verantwoording en voet 4,5:1 op de grijze achtergrond, licht en donker', () => {
    for (const selector of ['.manifest', '.footer']) {
      expect(contrast(kleur(selector, null), '#F3F4F6'), selector).toBeGreaterThanOrEqual(4.5)
      expect(contrast(kleur(`html.dark ${selector}`, null), '#111827'), selector).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('geeft het instellingslabel in het donkere thema een donker vlak met tekst van 4,5:1', () => {
    const rapport = buildReportHtml(fullSpec, { instelling: 'Hogeschool Utrecht' })
    expect(rapport).toContain('class="instelling-badge"')
    const eigen = parseRules(rapport.slice(rapport.indexOf('<style>') + 7, rapport.indexOf('</style>')))
    for (const [prefix, media] of [['html.dark', null], ['html:not(.light)', '@media(prefers-color-scheme:dark)']]) {
      const body = eigen.filter(r => r.media === media && r.selectors.includes(`${prefix} .instelling-badge`))
        .map(r => r.body).join(';')
      const tekst = body.match(/(?:^|;)color:([^;]+)/)?.[1]
      const vlak = body.match(/(?:^|;)background:([^;]+)/)?.[1]
      expect(tekst, prefix).toBeDefined()
      expect(vlak, prefix).toBeDefined()
      expect(luminance(vlak), `${prefix}: ${vlak} is een donker vlak`).toBeLessThan(0.1)
      expect(contrast(tekst, vlak), `${prefix}: ${tekst} op ${vlak}`).toBeGreaterThanOrEqual(4.5)
      expect(contrast(tekst, '#1F2937'), `${prefix}: ${tekst} op de kop`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('laat de printstijl van het instellingslabel ongewijzigd: zwart op roze', () => {
    const print = regels.filter(r => r.media === '@media print' && r.selectors.includes('.instelling-badge'))
      .map(r => r.body).join(';')
    expect(print).toContain(`background:${NPULS.roze};color:${NPULS.zwart}`)
  })

  it('laat de printstijl van verantwoording en voet ongewijzigd: zwart, de verantwoording op roze', () => {
    const print = selector => regels.filter(r => r.media === '@media print' && r.selectors.includes(selector))
      .map(r => r.body).join(';')
    expect(print('.manifest')).toContain(`background:${NPULS.roze};color:${NPULS.zwart}`)
    expect(print('.footer')).toContain(`color:${NPULS.zwart}`)
  })
})

// Bundel #1549: grafieken in het rapport passen in hun kader. De meting met de echte Plotly in Chromium staat in
// tests/e2e/rapport-grafiekmaat.spec.js; hier wat het rapport aan Plotly geeft.
describe('grafiek past in haar kader (#1503, #1504, #1505)', () => {
  const LANG = 'Landelijk: mbo-studenten zonder diploma die een jaar later niet meer in het onderwijs staan (% van alle mbo-studenten in het basisjaar)'
  const lijn = (name, mode = 'lines+markers+text') => ({ type: 'scatter', mode, name, x: ['2021', '2022'], y: [9.8, 8.9], text: ['9,8', '8,9'] })
  const fig = (data, title = { text: LANG, font: { size: 16, color: '#222' } }) => ({ data, layout: { title } })
  const rapport = (kop, figuur) => buildReportHtml({ ...fullSpec, visualisaties: [{ titel: kop, figure_json: JSON.stringify(figuur) }] })
  const getekend = (html, width) => {
    const seen = runPage(html, { width })
    expect(seen.errors).toEqual([])
    return { data: seen.plots[0][1], layout: seen.plots[0][2] }
  }

  it('#1503: breekt een lange titel ook op een breed scherm af, op de breedte van de grafiek', () => {
    // jsdom kent geen opmaak: de grafiek is er innerWidth - 32 px breed. 1000 px geeft hier 968 px, zoals de 940 px
    // die de grafiek op een scherm van 1400 px heeft (.body hoogstens 1100 px, min padding en kaart).
    const { layout: l } = getekend(rapport('Zonder diploma', fig([lijn('A')])), 1000)
    const regels = l.title.text.split('<br>')
    expect(regels.length).toBeGreaterThan(1)
    expect(regels.join(' ')).toBe(LANG)
    // Per regel past (breedte - marges) / (0,56 × 16) tekens.
    for (const r of regels) expect(r.length).toBeLessThanOrEqual(Math.floor((1000 - 32 - 84) / (16 * 0.56)))
    expect(l.title).toMatchObject({ yref: 'container', y: 1, yanchor: 'top', font: { size: 16, color: '#222' } })
    expect(l.margin.t).toBe(48 + Math.round((regels.length - 1) * 16 * 1.3))
  })

  it('#1503: een titel gelijk aan de kop valt weg, ook als hij lang is; een afwijkende blijft en breekt af', () => {
    expect(getekend(rapport(LANG, fig([lijn('A')])), 1000).layout).not.toHaveProperty('title')
    expect(getekend(rapport('Zonder diploma', fig([lijn('A')])), 1000).layout.title.text).toContain('<br>')
  })

  it('#1503: laat een korte titel op één regel', () => {
    expect(getekend(rapport('G', fig([lijn('A')], { text: 'Kort' })), 1400).layout.title).toEqual({ text: 'Kort' })
  })

  it('#1504: haalt bij twee lijnen met waardelabels de labels weg, op elke breedte; text blijft voor de hover', () => {
    for (const width of [1400, 390]) {
      const { data: d } = getekend(rapport('G', fig([lijn('A'), lijn('B', 'lines+text')], { text: 'T' })), width)
      expect(d.map(t => t.mode)).toEqual(['lines+markers', 'lines'])
      expect(d.map(t => t.text)).toEqual([['9,8', '8,9'], ['9,8', '8,9']])
    }
  })

  it('#1504: laat de labels van één lijn staan', () => {
    const { data: d } = getekend(rapport('G', fig([lijn('A'), { type: 'bar', x: ['2021'], y: [1] }], { text: 'T' })), 1400)
    expect(d[0].mode).toBe('lines+markers+text')
  })

  // PRINT_JS in een document met een nep-Plotly: .plot-img meet 628 px (de printopmaak), de plot draagt __titelOp.
  function afdrukken() {
    const seen = { relayout: [], titelOp: [] }
    const dom = new JSDOM('<html><body><div class="plot-img"><div class="js-plotly-plot"></div></div></body></html>', {
      runScripts: 'outside-only',
      beforeParse(window) { window.Plotly = { relayout: (el, update) => seen.relayout.push(update) } },
    })
    const w = dom.window
    const kader = w.document.querySelector('.plot-img')
    let breedte = 628
    Object.defineProperty(kader, 'clientWidth', { get: () => breedte })
    w.document.querySelector('.js-plotly-plot').__titelOp = b => (seen.titelOp.push(b), { title: { text: `t${b}` }, 'margin.t': b })
    w.eval(PRINT_JS)
    return { seen, w, opScherm: b => { breedte = b } }
  }

  it('#1505: voorbereiden() geeft Plotly de breedte van .plot-img, met de titel voor die breedte', () => {
    const { seen, w } = afdrukken()
    w.__edudataPrint.voorbereiden()
    expect(seen.relayout).toEqual([{ width: 628, height: 330, title: { text: 't628' }, 'margin.t': 628 }])
    expect(w.document.documentElement.hasAttribute('data-print-thema')).toBe(true)
    expect(w.document.body.style.width).toBe(`${PRINT_BREEDTE}px`)
  })

  it('#1505: voorbereiden() gaat nooit breder dan PRINT_BREEDTE, ook zonder maat', () => {
    const { seen, w, opScherm } = afdrukken()
    opScherm(900)
    w.__edudataPrint.voorbereiden()
    expect(seen.relayout[0].width).toBe(PRINT_BREEDTE)
    opScherm(0)
    w.__edudataPrint.voorbereiden()
    expect(seen.relayout[1].width).toBe(PRINT_BREEDTE)
  })

  it('#1505: herstellen() zet de breedte terug (autosize) en breekt de titel af voor het scherm', () => {
    const { seen, w, opScherm } = afdrukken()
    w.__edudataPrint.voorbereiden()
    opScherm(940)
    w.__edudataPrint.herstellen()
    expect(seen.relayout[1]).toEqual({ width: null, height: null, autosize: true, title: { text: 't940' }, 'margin.t': 940 })
    expect(w.document.documentElement.hasAttribute('data-print-thema')).toBe(false)
    expect(w.document.body.style.width).toBe('')
  })

  it('#1505: de maten van de printopmaak gelden ook zolang het rapport voor afdrukken klaarstaat', () => {
    const html = buildReportHtml(fullSpec)
    expect(html).toContain(PRINT_MAAT_CSS)
    const regels = parseRules(PRINT_MAAT_CSS)
    expect(regels.every(r => r.media === null && r.selectors.every(sel => sel.startsWith('html[data-print-thema] ')))).toBe(true)
    const printBody = parseRules(PRINT_CSS).find(r => r.media === '@media print' && r.selectors.includes('.body'))
    expect(regels.find(r => r.selectors.includes('html[data-print-thema] .body')).body).toBe(printBody.body)
  })
})
