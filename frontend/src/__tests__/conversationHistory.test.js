// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

vi.mock('../api', () => ({
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: vi.fn().mockResolvedValue([]),
  putConversation: vi.fn(),
  renameConversationApi: vi.fn(),
  deleteConversationApi: vi.fn(),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import { ConversationHistory } from '../pages/ChatPage'
import { SEARCH_MAX_CHARS } from '../hooks/useConversationSearch'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

async function renderHistory(props) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(createElement(ConversationHistory, {
      history: [{ id: 'c1', title: 'Studenten HU', timestamp: Date.now() }],
      onLoad: vi.fn(), onDelete: vi.fn(), onRename: vi.fn(),
      ...props,
    }))
  })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

const moreButton = () => container.querySelector('.history-more-btn')

// #123: gesprek 16+ is bereikbaar via "meer laden".
describe('conversation history: load more', () => {
  it('offers "Meer laden" while the server has older conversations', async () => {
    const onLoadMore = vi.fn()
    await renderHistory({ hasMore: true, onLoadMore })
    expect(moreButton().textContent).toBe('Meer laden')
    await act(async () => { moreButton().click() })
    expect(onLoadMore).toHaveBeenCalledOnce()
  })

  it('shows no button on the last page', async () => {
    await renderHistory({ hasMore: false })
    expect(moreButton()).toBeNull()
  })

  it('cannot be clicked twice while a page is loading', async () => {
    await renderHistory({ hasMore: true, loadingMore: true, onLoadMore: vi.fn() })
    expect(moreButton().disabled).toBe(true)
  })
})

// #124: the search field filters the history; results replace the list while there is a query.
describe('conversation history: search', () => {
  const zoek = (props) => ({ query: '', setQuery: vi.fn(), results: null, searching: false, error: false, ...props })

  it('types into the search', async () => {
    const search = zoek()
    await renderHistory({ search })
    const input = container.querySelector('input[type="search"]')
    expect(input.getAttribute('aria-label')).toBe('Zoek in gesprekken')
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
      setter.call(input, 'uitval')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(search.setQuery).toHaveBeenCalledWith('uitval')
  })

  it('takes no more characters than the server searches with (#1634)', async () => {
    await renderHistory({ search: zoek() })
    expect(SEARCH_MAX_CHARS).toBe(200)
    expect(container.querySelector('input[type="search"]').maxLength).toBe(SEARCH_MAX_CHARS)
  })

  it('shows the results instead of the list, without "Meer laden"', async () => {
    await renderHistory({
      hasMore: true,
      search: zoek({ query: 'uitval', results: [{ id: 'c9', title: 'Uitval hbo', timestamp: Date.now() }] }),
    })
    const titels = [...container.querySelectorAll('.history-btn-title')].map(t => t.textContent)
    expect(titels).toEqual(['Uitval hbo'])
    expect(moreButton()).toBeNull()
  })

  it('says when nothing was found', async () => {
    await renderHistory({ search: zoek({ query: 'xyz', results: [] }) })
    expect(container.textContent).toContain('Geen gesprekken gevonden')
  })

  it('says when the search failed', async () => {
    await renderHistory({ search: zoek({ query: 'xyz', error: true }) })
    expect(container.textContent).toContain('Zoeken lukt nu niet')
  })

  // #779: de server geeft hoogstens 50 treffers, nieuwste eerst; zonder melding leek dat alles.
  it('says when older hits may be missing behind a full page', async () => {
    const results = [{ id: 'c9', title: 'Uitval hbo', timestamp: Date.now() }]
    await renderHistory({ search: zoek({ query: 'hbo', results, full: true }) })
    expect(container.querySelector('.history-search-note').textContent)
      .toBe('De 50 nieuwste treffers staan hier. Maak je zoekterm preciezer om oudere te vinden.')
  })

  it('says nothing extra when the page was not full', async () => {
    const results = [{ id: 'c9', title: 'Uitval hbo', timestamp: Date.now() }]
    await renderHistory({ search: zoek({ query: 'hbo', results, full: false }) })
    expect(container.querySelector('.history-search-note')).toBeNull()
  })
})

// #779: het hernoemveld stond binnen de gespreksknop; een <input> in een <button> is ongeldige HTML.
describe('conversation history: rename', () => {
  const hernoemKnop = () => container.querySelector('[aria-label="Hernoem gesprek Studenten HU"]')
  const veld = () => container.querySelector('.title-edit-input')
  const gespreksKnop = () => container.querySelector('.history-btn[data-conv-id="c1"]')

  async function typ(waarde) {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
    await act(async () => {
      set.call(veld(), waarde)
      veld().dispatchEvent(new Event('input', { bubbles: true }))
    })
  }
  const toets = key => act(async () => { veld().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })) })

  it('shows the field outside any button, with a name, and focuses it', async () => {
    await renderHistory()
    await act(async () => { hernoemKnop().click() })
    await act(async () => { await new Promise(r => setTimeout(r, 0)) })

    expect(veld()).not.toBeNull()
    expect(veld().closest('button')).toBeNull()
    expect(veld().getAttribute('aria-label')).toBe('Nieuwe naam voor gesprek Studenten HU')
    expect(document.activeElement).toBe(veld())
    expect(gespreksKnop()).toBeNull()
  })

  it('saves on Enter and puts the focus back on the conversation', async () => {
    const onRename = vi.fn()
    await renderHistory({ onRename })
    await act(async () => { hernoemKnop().click() })
    await typ('Studenten HU 2024')
    await toets('Enter')

    expect(onRename).toHaveBeenCalledWith('c1', 'Studenten HU 2024')
    expect(veld()).toBeNull()
    expect(document.activeElement).toBe(gespreksKnop())
  })

  it('drops the edit on Escape and puts the focus back on the conversation', async () => {
    const onRename = vi.fn()
    await renderHistory({ onRename })
    await act(async () => { hernoemKnop().click() })
    await typ('Iets anders')
    await toets('Escape')

    expect(onRename).not.toHaveBeenCalled()
    expect(veld()).toBeNull()
    expect(document.activeElement).toBe(gespreksKnop())
  })
})

// #1533: met 20 gesprekken kostte de lijst 60 Tab-stops (gesprek, Hernoem, Verwijder). Nu is de lijst één stop (roving
// tabindex): pijl omhoog/omlaag en Home/End kiezen het gesprek, pijl rechts gaat naar zijn actieknoppen.
describe('conversation history: keyboard (#1533)', () => {
  const twintig = Array.from({ length: 20 }, (_, i) => ({ id: `c${i + 1}`, title: `Gesprek ${i + 1}`, timestamp: Date.now() }))
  const knop = id => container.querySelector(`.history-btn[data-conv-id="${id}"]`)
  const actie = (soort, id) => container.querySelector(`[aria-label="${soort} gesprek Gesprek ${id.slice(1)}"]`)
  // De elementen van de lijst die Tab bereikt: focusbaar, niet uitgeschakeld en niet uit de tabvolgorde.
  const tabStops = () => [...container.querySelectorAll('.history-list button, .history-list input, .history-more-btn')]
    .filter(el => !el.disabled && el.tabIndex >= 0)
  const toets = (key, el = document.activeElement) => act(async () => {
    el.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  })

  it('has one Tab stop for twenty conversations, plus "Meer laden"', async () => {
    await renderHistory({ history: twintig, hasMore: true, onLoadMore: vi.fn() })
    expect(container.querySelectorAll('.history-btn[data-conv-id]')).toHaveLength(20)
    expect(tabStops()).toEqual([knop('c1'), moreButton()])
  })

  it('makes the open conversation the stop', async () => {
    await renderHistory({ history: twintig, activeId: 'c7' })
    expect(tabStops()).toEqual([knop('c7')])
  })

  it('keeps the search field a stop of its own', async () => {
    await renderHistory({ history: twintig, search: { query: '', setQuery: vi.fn(), results: null } })
    expect(container.querySelector('input[type="search"]').tabIndex).toBe(0)
    expect(tabStops()).toEqual([knop('c1')])
  })

  it('moves with the arrow keys, Home and End, and the stop moves along', async () => {
    await renderHistory({ history: twintig })
    await act(async () => { knop('c1').focus() })
    await toets('ArrowDown')
    expect(document.activeElement).toBe(knop('c2'))
    await toets('ArrowDown')
    await toets('ArrowUp')
    expect(document.activeElement).toBe(knop('c2'))
    expect(tabStops()).toEqual([knop('c2')])
    await toets('End')
    expect(document.activeElement).toBe(knop('c20'))
    await toets('ArrowDown')
    expect(document.activeElement).toBe(knop('c20'))
    await toets('Home')
    expect(document.activeElement).toBe(knop('c1'))
    await toets('ArrowUp')
    expect(document.activeElement).toBe(knop('c1'))
    expect(tabStops()).toEqual([knop('c1')])
  })

  it('stops the page from scrolling on a handled key', async () => {
    await renderHistory({ history: twintig })
    await act(async () => { knop('c1').focus() })
    const ev = new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true })
    await act(async () => { knop('c1').dispatchEvent(ev) })
    expect(ev.defaultPrevented).toBe(true)
  })

  it('reaches Hernoem and Verwijder with arrow right, labelled, and goes back with arrow left', async () => {
    await renderHistory({ history: twintig })
    await act(async () => { knop('c3').focus() })
    await toets('ArrowRight')
    expect(document.activeElement).toBe(actie('Hernoem', 'c3'))
    await toets('ArrowRight')
    expect(document.activeElement).toBe(actie('Verwijder', 'c3'))
    await toets('ArrowRight')
    expect(document.activeElement).toBe(actie('Verwijder', 'c3'))
    // Vanaf een actieknop blijft de lijst één stop: het gesprek zelf.
    expect(tabStops()).toEqual([knop('c3')])
    await toets('ArrowLeft')
    expect(document.activeElement).toBe(actie('Hernoem', 'c3'))
    await toets('ArrowLeft')
    expect(document.activeElement).toBe(knop('c3'))
    await toets('ArrowRight')
    await toets('ArrowDown')
    expect(document.activeElement).toBe(knop('c4'))
  })

  it('tells a screen reader about the arrow keys', async () => {
    await renderHistory({ history: twintig })
    const uitleg = document.getElementById(knop('c1').getAttribute('aria-describedby'))
    expect(uitleg.textContent).toContain('pijl rechts')
    expect(knop('c1').getAttribute('aria-keyshortcuts')).toBe('ArrowUp ArrowDown Home End ArrowRight')
  })

  it('deletes from the keyboard', async () => {
    const onDelete = vi.fn()
    await renderHistory({ history: twintig, onDelete })
    await act(async () => { knop('c2').focus() })
    await toets('ArrowRight')
    await toets('ArrowRight')
    await act(async () => { document.activeElement.click() })
    expect(onDelete).toHaveBeenCalledWith('c2')
  })

  it('renames from the keyboard and lands back on the conversation, the stop of the list (#776)', async () => {
    await renderHistory({ history: twintig })
    await act(async () => { knop('c5').focus() })
    await toets('ArrowRight')
    await act(async () => { document.activeElement.click() })
    await act(async () => { await new Promise(r => setTimeout(r, 0)) })
    const veld = container.querySelector('.title-edit-input')
    expect(document.activeElement).toBe(veld)
    // De pijltjes horen in het veld bij de tekst, niet bij de lijst.
    const pijl = new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true })
    await act(async () => { veld.dispatchEvent(pijl) })
    expect(pijl.defaultPrevented).toBe(false)
    expect(document.activeElement).toBe(veld)
    await toets('Escape', veld)
    expect(document.activeElement).toBe(knop('c5'))
    expect(tabStops()).toEqual([knop('c5')])
  })

  it('falls back to the first conversation when the stop is gone from the list', async () => {
    await renderHistory({ history: twintig })
    await act(async () => { knop('c4').focus() })
    await act(async () => {
      root.render(createElement(ConversationHistory, {
        history: twintig.filter(c => c.id !== 'c4'), onLoad: vi.fn(), onDelete: vi.fn(), onRename: vi.fn(),
      }))
    })
    expect(tabStops()).toEqual([knop('c1')])
  })
})
