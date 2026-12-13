// @vitest-environment jsdom
// #1694: een stap die mislukte terwijl de app hem al opnieuw probeert, staat tijdens het wachten niet als rode fout.
// Pas als de run eindigt zonder geslaagde nieuwe poging is hij rood (#386, #1072); na herstel gedimd (#426).
import { describe, it, expect, afterEach } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import ReasoningStep from '../components/ReasoningStep'
import { ReasoningPanel } from '../components/MessageContent'
import { currentRunStep } from '../components/RunProgress'
import { markRecovered } from '../toolSteps'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const OPNIEUW = 'Lukte niet; wordt opnieuw geprobeerd'
const fout = { name: 'run_analysis', label: 'Analyse uitgevoerd', done: true, status: 'error', statusLabel: 'Analyse mislukt' }
const nieuwePoging = { name: 'run_analysis', label: 'Analyse uitvoeren', done: false }
const gelukt = { name: 'run_analysis', label: 'Analyse uitgevoerd', done: true }

let root
let container

async function render(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

afterEach(() => {
  if (root) act(() => root.unmount())
  container?.remove()
  root = null
  container = null
})

describe('markRecovered tijdens een run (#1694)', () => {
  it('markeert een mislukte stap als opnieuw geprobeerd zolang een latere stap van dezelfde tool loopt', () => {
    const [stap] = markRecovered([fout, nieuwePoging])
    expect(stap.retrying).toBe(true)
    expect(stap.recovered).toBeUndefined()
  })

  it('kijkt alleen naar dezelfde tool', () => {
    const [stap] = markRecovered([fout, { name: 'get_cbs_data', label: 'CBS data ophalen', done: false }])
    expect(stap.retrying).toBeUndefined()
  })

  it('zet niets als de run niet meer loopt, ook niet met een open stap', () => {
    const [stap] = markRecovered([fout, nieuwePoging], { loopt: false })
    expect(stap.retrying).toBeUndefined()
  })

  it('laat de stap rood als ook de nieuwe poging mislukte en de run eindigde', () => {
    const [stap] = markRecovered([fout, { ...fout }], { loopt: false })
    expect(stap.retrying).toBeUndefined()
    expect(stap.recovered).toBeUndefined()
  })

  it('maakt van een herstelde stap geen wachtende', () => {
    const [stap] = markRecovered([fout, gelukt, nieuwePoging])
    expect(stap.recovered).toBe(true)
    expect(stap.retrying).toBeUndefined()
  })
})

describe('ReasoningStep van een stap die opnieuw geprobeerd wordt (#1694)', () => {
  it('staat neutraal, zonder error-klasse, met de tekst dat het opnieuw geprobeerd wordt', async () => {
    await render(createElement(ReasoningStep, { tool: { ...fout, retrying: true } }))
    const stap = container.querySelector('.reasoning-step')
    expect(stap.className).not.toContain('error')
    expect(stap.className).toContain('retrying')
    expect(container.querySelector('.reasoning-step-dot').className).not.toContain('error')
    expect(container.textContent).toContain(OPNIEUW)
    expect(container.textContent).not.toContain('Analyse mislukt')
    expect(container.textContent).not.toContain('kon niet op de data')
  })

  it('is rood met de uitleg van nu als er geen nieuwe poging meer komt (#386, #1072)', async () => {
    await render(createElement(ReasoningStep, { tool: markRecovered([fout], { loopt: false })[0] }))
    expect(container.querySelector('.reasoning-step').className).toContain('error')
    expect(container.querySelector('.reasoning-step-dot').className).toContain('error')
    expect(container.querySelector('span').textContent).toBe('Analyse mislukt')
    expect(container.textContent).toContain('Het filter kon niet op de data worden uitgevoerd.')
    expect(container.textContent).not.toContain(OPNIEUW)
  })

  it('blijft gedimd met "Een volgende poging lukte" na herstel (#426)', async () => {
    await render(createElement(ReasoningStep, { tool: markRecovered([fout, gelukt])[0] }))
    expect(container.querySelector('.reasoning-step').className).toContain('recovered')
    expect(container.textContent).toContain('Een volgende poging lukte')
    expect(container.textContent).not.toContain(OPNIEUW)
  })
})

describe('de redeneerkaart terwijl de stappen binnenkomen (#1694)', () => {
  it('rekent de stand opnieuw uit bij elke nieuwe stap en bij het eind van de run', async () => {
    await render(createElement(ReasoningPanel, { tools: [fout], isDone: false }))
    // Alleen de mislukte stap, nog geen nieuwe poging: rood.
    expect(container.querySelector('.reasoning-step').className).toContain('error')

    await act(async () => { root.render(createElement(ReasoningPanel, { tools: [fout, nieuwePoging], isDone: false })) })
    const eerste = () => container.querySelectorAll('.reasoning-step')[0]
    expect(eerste().className).not.toContain('error')
    expect(eerste().textContent).toContain(OPNIEUW)

    // De nieuwe poging mislukte ook en de run is klaar: de eerste stap is weer rood.
    await act(async () => { root.render(createElement(ReasoningPanel, { tools: [fout, { ...fout }], isDone: true })) })
    // De kaart klapt dicht bij het eind; open hem om de stappen te zien.
    await act(async () => container.querySelector('.reasoning-toggle').click())
    expect(eerste().className).toContain('error')
    expect(eerste().textContent).not.toContain(OPNIEUW)
  })
})

describe('meldingen voor een schermlezer (#1654) noemen een herstelbare stap geen fout (#1694)', () => {
  it('de kaart heeft geen alert en geen live regio die de stap als fout voorleest', async () => {
    await render(createElement(ReasoningPanel, { tools: [fout, nieuwePoging], isDone: false }))
    expect(container.querySelector('[role="alert"], [aria-live="assertive"]')).toBeNull()
    for (const regio of container.querySelectorAll('[aria-live], [role="status"], [role="log"]')) {
      expect(regio.textContent).not.toMatch(/mislukt|fout/i)
    }
    const stap = container.querySelectorAll('.reasoning-step')[0]
    expect(stap.textContent).not.toMatch(/mislukt|fout/i)
  })

  it('de voortgang noemt de lopende nieuwe poging, niet de mislukte stap', () => {
    const messages = [
      { role: 'user', content: 'Hoeveel deeltijd?' },
      { role: 'assistant', tools: [fout, nieuwePoging] },
    ]
    expect(currentRunStep(messages)).toBe('Analyse uitvoeren')
  })
})
