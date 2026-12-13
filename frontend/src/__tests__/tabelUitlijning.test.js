// @vitest-environment jsdom
// Uitlijning van een tabel in een antwoord (#1645): de kop stond gecentreerd en de cellen links; een kolom met getallen
// stond links. Nu één uitlijning per kolom voor kop en cellen, getallen rechts, ook zonder `---:` in de markdown.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { isGetalkolom } from '../tabelUitlijning'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import { Message } from '../pages/ChatPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

let mounted = []
afterEach(() => {
  for (const { root, container } of mounted) {
    act(() => root.unmount())
    container.remove()
  }
  mounted = []
})

function render(content) {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  mounted.push({ root, container })
  act(() => root.render(createElement(Message, { msg: { id: 1, role: 'assistant', content, done: true } })))
  return container
}

// Per kolom de uitlijning van de kop en van elke cel.
function uitlijning(el) {
  const rijen = [...el.querySelectorAll('.message-bubble table tr')].map(tr => [...tr.children])
  return rijen[0].map((_, i) => rijen.map(r => r[i].style.textAlign))
}

const RIJEN = '| HvA | 12.345 | 12,5% | Amsterdam |\n| UvA | 1.234 | — | 7 locaties |\n| VU | 987 | -3,1% | 2 |'
const KOP = '| Instelling | Studenten | Groei | Plaats |'

describe('uitlijning per kolom in een antwoordtabel (#1645)', () => {
  it('zet zonder markdown-uitlijning getallen rechts en tekst links, kop gelijk aan de cellen', () => {
    const kolommen = uitlijning(render(`${KOP}\n|---|---|---|---|\n${RIJEN}`))
    expect(kolommen.map(k => [...new Set(k)])).toEqual([['left'], ['right'], ['right'], ['left']])
  })

  it('volgt de uitlijning uit de markdown, ook voor de kop', () => {
    const kolommen = uitlijning(render(`${KOP}\n|---:|:---|---|:---:|\n${RIJEN}`))
    expect(kolommen.map(k => [...new Set(k)])).toEqual([['right'], ['left'], ['right'], ['center']])
  })

  it('geeft de tabel de klasse voor even brede cijfers', () => {
    const tabel = render(`${KOP}\n|---|---|---|---|\n${RIJEN}`).querySelector('.message-bubble table')
    expect(tabel.classList.contains('antwoord-tabel')).toBe(true)
    expect(css).toMatch(/\.antwoord-tabel :is\(th, td\) \{[^}]*font-variant-numeric: tabular-nums/)
  })
})

describe('isGetalkolom', () => {
  it('herkent getallen zoals het model ze schrijft, met lege waarden', () => {
    expect(isGetalkolom(['1.234', '12,5%', '-', '—', '-3,1 %', '€ 1.200', '+4', '0'])).toBe(true)
  })

  it('houdt een tekstkolom met enkele getallen links', () => {
    expect(isGetalkolom(['Amsterdam', '12', '3.400'])).toBe(false)
    expect(isGetalkolom(['2024/25', '2023/24'])).toBe(false)
  })

  it('houdt een kolom met alleen jaartallen en een lege kolom links', () => {
    expect(isGetalkolom(['2022', '2023', '2024'])).toBe(false)
    expect(isGetalkolom(['—', '-', ''])).toBe(false)
  })
})
