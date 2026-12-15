// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import { SuggestedQuestions } from '../pages/ChatPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

async function renderIn(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

async function shownQuestions(props) {
  await renderIn(createElement(SuggestedQuestions, { onSend: vi.fn(), busy: false, ...props }))
  for (const btn of container.querySelectorAll('.suggested-category-btn')) await act(async () => btn.click())
  return [...container.querySelectorAll('.suggested-btn')].map(b => b.textContent)
}

// #447: hbo and wo have no student place of residence, so the origin question is mbo-only.
describe('SuggestedQuestions', () => {
  it('shows the origin question to an mbo institution, named', async () => {
    const shown = await shownQuestions({ instelling: 'ROC Midden Nederland', sector: 'mbo' })
    expect(shown.some(q => q.includes('woongemeenten') && q.includes('ROC Midden Nederland'))).toBe(true)
  })

  it('does not show it to a university of applied sciences', async () => {
    const shown = await shownQuestions({ instelling: 'Hogeschool Utrecht', sector: 'hbo' })
    expect(shown.length).toBeGreaterThan(0)
    expect(shown.filter(q => q.includes('woongemeente'))).toEqual([])
  })

  // #956: the questions about the finances and WOPI follow `bronnen` from /api/config.
  it('shows the finance and WOPI questions to a university where those sources answer', async () => {
    const shown = await shownQuestions({ instelling: 'Universiteit Utrecht', sector: 'wo', bronnen: { financien: true, wo_personeel: true } })
    expect(shown).toContain('Hoeveel fte wetenschappelijk personeel heeft Universiteit Utrecht?')
    expect(shown).toContain('Hoe staat Universiteit Utrecht er financieel voor?')
  })

  it('does not show them where the sources do not answer', async () => {
    const shown = await shownQuestions({ instelling: 'Universiteit Utrecht', sector: 'wo', bronnen: { financien: false, wo_personeel: false } })
    expect(shown.length).toBeGreaterThan(0)
    expect(shown.filter(q => /personeel|financieel/.test(q))).toEqual([])
  })

  // #957: the Studiekeuzedatabase questions follow `bronnen.studiekeuze` from /api/config. A hogeschool or
  // universiteit sees its own programmes named, an mbo institution the doorstroom to the hbo, no profile the general ones.
  it('shows the Studiekeuzedatabase questions only where that source answers', async () => {
    const hbo = await shownQuestions({ instelling: 'Hogeschool Utrecht', sector: 'hbo', bronnen: { studiekeuze: true } })
    expect(hbo).toContain('Hoe tevreden zijn studenten over de opleidingen van Hogeschool Utrecht, vergeleken met landelijk?')
    expect(hbo).toContain('Welke vooropleidingen (havo, vwo of mbo) geven toegang tot de opleidingen van Hogeschool Utrecht?')
    act(() => root.unmount())
    container.remove()
    const wo = await shownQuestions({ instelling: 'Universiteit Leiden', sector: 'wo', bronnen: { studiekeuze: true } })
    expect(wo).toContain('Welke opleidingen van Universiteit Leiden hebben een numerus fixus, en hoeveel plaatsen zijn er?')
    expect(wo).toContain('Welke vwo-profielen geven toegang tot de opleidingen van Universiteit Leiden?')
    act(() => root.unmount())
    container.remove()
    const mbo = await shownQuestions({ instelling: 'ROC Midden Nederland', sector: 'mbo', bronnen: { studiekeuze: true } })
    expect(mbo).toContain('Naar welke hbo-opleidingen stromen gediplomeerden van de mbo-opleiding Software Developer het vaakst door?')
    expect(mbo.filter(q => /numerus fixus|tevreden|toegang/.test(q))).toEqual([])
    act(() => root.unmount())
    container.remove()
    const algemeen = await shownQuestions({ instelling: '', sector: null, bronnen: { studiekeuze: true } })
    expect(algemeen).toContain('Naar welke hbo-opleidingen stromen mbo-verpleegkundigen door?')
    expect(algemeen).toContain('Welk profiel heb ik met havo nodig voor Verpleegkunde?')
    act(() => root.unmount())
    container.remove()
    const zonder = await shownQuestions({ instelling: 'Hogeschool Utrecht', sector: 'hbo', bronnen: { financien: true } })
    expect(zonder.length).toBeGreaterThan(0)
    expect(zonder.filter(q => /numerus fixus|oordeel van studenten|stromen|tevreden|toegang/.test(q))).toEqual([])
  })

  // CH-42 (#465): a demo without a profile clicked "onze instelling" into a scope refusal.
  it('without an institution, shows only questions about the open data in general', async () => {
    const shown = await shownQuestions({ instelling: '', sector: null })
    expect(shown.length).toBeGreaterThanOrEqual(4)
    expect(shown.filter(q => /\b(ons|onze|mijn)\b/i.test(q))).toEqual([])
  })

  // #1655: een schermlezer hoort of een categorie open is en waar de vragen staan.
  it('tells assistive tech whether a category is open and which list it controls', async () => {
    await renderIn(createElement(SuggestedQuestions, { onSend: vi.fn(), busy: false, instelling: '', sector: null }))
    const knoppen = [...container.querySelectorAll('.suggested-category-btn')]
    expect(knoppen.length).toBeGreaterThan(1)
    for (const knop of knoppen) {
      expect(knop.getAttribute('aria-expanded')).toBe('false')
      expect(knop.querySelector('svg').getAttribute('aria-hidden')).toBe('true')
    }
    const ids = knoppen.map(k => k.getAttribute('aria-controls'))
    expect(ids.every(Boolean)).toBe(true)
    expect(new Set(ids).size).toBe(ids.length)
    await act(async () => knoppen[0].click())
    expect(knoppen[0].getAttribute('aria-expanded')).toBe('true')
    const lijst = document.getElementById(ids[0])
    expect(lijst).not.toBeNull()
    expect(lijst.querySelectorAll('.suggested-btn').length).toBeGreaterThan(0)
    expect(knoppen[1].getAttribute('aria-expanded')).toBe('false')
  })
})
