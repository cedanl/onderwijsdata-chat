// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import ConfirmModal from '../components/ConfirmModal'
import { useDialog } from '../hooks/useDialog'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let host
let opener
let onCancel

const press = (key, opts = {}) =>
  act(async () => { document.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, ...opts })) })
const buttons = () => [...host.querySelectorAll('button')]

// Every element that gets focus while fn runs, including focus that moves on again before fn ends.
// Focus does not bubble, so listen in the capture phase.
async function focusedDuring(fn) {
  const focused = []
  const record = e => focused.push(e.target)
  document.addEventListener('focus', record, true)
  try {
    await fn()
  } finally {
    document.removeEventListener('focus', record, true)
  }
  return focused
}

beforeEach(async () => {
  opener = document.createElement('button')
  document.body.appendChild(opener)
  opener.focus()
  host = document.createElement('div')
  document.body.appendChild(host)
  root = createRoot(host)
  onCancel = vi.fn()
  await act(async () => {
    root.render(createElement(ConfirmModal, { message: 'Gesprek verwijderen?', onConfirm: vi.fn(), onCancel }))
  })
})

afterEach(() => {
  act(() => root.unmount())
  host.remove()
  opener.remove()
})

describe('dialog focus', () => {
  it('is announced as a dialog with its question', () => {
    const dialog = host.querySelector('[role="alertdialog"]')
    expect(dialog.getAttribute('aria-modal')).toBe('true')
    expect(document.getElementById(dialog.getAttribute('aria-describedby')).textContent).toBe('Gesprek verwijderen?')
  })

  it('moves focus into the dialog, to the safe choice', () => {
    expect(document.activeElement.textContent).toBe('Annuleren')
  })

  it('keeps Tab inside the dialog in both directions', async () => {
    const [first, last] = buttons()
    last.focus()
    await press('Tab')
    expect(document.activeElement).toBe(first)
    await press('Tab', { shiftKey: true })
    expect(document.activeElement).toBe(last)
  })

  it('closes on Escape', async () => {
    await press('Escape')
    expect(onCancel).toHaveBeenCalledOnce()
  })

  it('gives focus back to what opened it', () => {
    act(() => root.unmount())
    expect(document.activeElement).toBe(opener)
    root = createRoot(host)
  })
})

describe('stacked dialogs (#572)', () => {
  let upperHost
  let upperRoot
  let onUpperCancel

  beforeEach(async () => {
    upperHost = document.createElement('div')
    document.body.appendChild(upperHost)
    upperRoot = createRoot(upperHost)
    onUpperCancel = vi.fn()
    host.querySelector('button').focus()
    await act(async () => {
      upperRoot.render(createElement(ConfirmModal, { message: 'Bovenste?', onConfirm: vi.fn(), onCancel: onUpperCancel }))
    })
  })

  afterEach(() => {
    act(() => upperRoot.unmount())
    upperHost.remove()
  })

  it('Escape closes only the topmost dialog', async () => {
    await press('Escape')
    expect(onUpperCancel).toHaveBeenCalledOnce()
    expect(onCancel).not.toHaveBeenCalled()
  })

  it('Tab stays in the topmost dialog', async () => {
    const [first, last] = [...upperHost.querySelectorAll('button')]
    last.focus()
    const focused = await focusedDuring(() => press('Tab'))
    expect(focused.filter(el => host.contains(el)), 'focus in the lower dialog').toEqual([])
    expect(document.activeElement).toBe(first)
  })

  it('the lower dialog handles keys again once the upper one is gone', async () => {
    const lowerButton = host.querySelector('button')
    act(() => upperRoot.unmount())
    expect(document.activeElement).toBe(lowerButton)
    upperRoot = createRoot(upperHost)
    await press('Escape')
    expect(onCancel).toHaveBeenCalledOnce()
    expect(onUpperCancel).not.toHaveBeenCalled()
  })
})

// #1531: een dialoog die vanzelf opent (de welkomstdialoog) heeft <body> als opener. Sluiten liet de focus daar,
// en een toetsenbord- of schermlezergebruiker begon weer bovenaan. Dan gaat hij naar het opgegeven terugvaldoel.
describe('terugvaldoel als niets de dialoog opende', () => {
  let doelHost
  let doelRoot
  let main

  function Dialoog({ fallbackFocus }) {
    const ref = useDialog(() => {}, { fallbackFocus })
    return createElement('div', { ref, role: 'dialog' }, createElement('button', { type: 'button' }, 'Sluiten'))
  }

  beforeEach(() => {
    main = document.createElement('main')
    main.id = 'hoofd'
    main.tabIndex = -1
    main.innerHTML = '<h1 tabindex="-1">Home</h1>'
    document.body.appendChild(main)
    doelHost = document.createElement('div')
    document.body.appendChild(doelHost)
    doelRoot = createRoot(doelHost)
  })

  afterEach(() => {
    doelHost.remove()
    main.remove()
  })

  async function openEnSluitVanafBody(props) {
    document.activeElement?.blur()
    expect(document.activeElement).toBe(document.body)
    await act(async () => { doelRoot.render(createElement(Dialoog, props)) })
    act(() => doelRoot.unmount())
  }

  it('zet de focus op het eerste terugvaldoel dat hem aanneemt', async () => {
    await openEnSluitVanafBody({ fallbackFocus: ['#hoofd h1', '#hoofd'] })
    expect(document.activeElement).toBe(main.querySelector('h1'))
  })

  it('slaat een doel over dat de focus niet aanneemt', async () => {
    main.querySelector('h1').removeAttribute('tabindex')
    await openEnSluitVanafBody({ fallbackFocus: ['#hoofd h1', '#hoofd'] })
    expect(document.activeElement).toBe(main)
  })

  it('neemt ook een ref als doel', async () => {
    await openEnSluitVanafBody({ fallbackFocus: { current: main } })
    expect(document.activeElement).toBe(main)
  })

  it('zonder terugvaldoel blijft het gedrag zoals het was', async () => {
    await openEnSluitVanafBody({})
    expect(document.activeElement).toBe(document.body)
  })
})
