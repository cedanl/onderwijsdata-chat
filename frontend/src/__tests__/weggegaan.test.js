// @vitest-environment jsdom
// #772: de markering van een antwoord of rapport dat stopte omdat de gebruiker wegging, en hoe die een herstel overleeft.
import { describe, it, expect, beforeEach } from 'vitest'
import { bijVertrek, eindigtWeggegaan, markeerWeggegaan, RAPPORT_WEGGEGAAN } from '../weggegaan'
import { buildHistory } from '../hooks/useChat'
import { loadCurrentChat, persistCurrentChat } from '../conversationStore'

const VRAAG = { id: 1, role: 'user', content: 'Hoeveel studenten?', done: true }

describe('markeerWeggegaan (#772)', () => {
  it('sluit het lopende antwoord af als gestopt, met de tekst uit de deltabuffer', () => {
    const [, antwoord] = markeerWeggegaan([VRAAG, { id: 2, role: 'assistant', content: 'Het aantal', done: false }], { deeltekst: ' is' })
    expect(antwoord).toMatchObject({ id: 2, content: 'Het aantal is', done: true, stopped: true, weggegaan: true })
    expect(antwoord.interrupted).toBeUndefined()
  })

  it('geeft een antwoord zonder eigen tekst zijn laatste tussentekst terug', () => {
    const [, antwoord] = markeerWeggegaan([VRAAG, { id: 2, role: 'assistant', content: '', tussentekst: ['Ik zoek de dataset op.'], done: false }])
    expect(antwoord.content).toBe('Ik zoek de dataset op.')
  })

  it('zet de markering in een leeg antwoord als er nog geen antwoord was', () => {
    const berichten = markeerWeggegaan([VRAAG], { id: 9 })
    expect(berichten).toHaveLength(2)
    expect(berichten[1]).toMatchObject({ id: 9, role: 'assistant', content: '', done: true, weggegaan: true })
  })

  it('voegt bij een rapport een eigen regel toe met de weg terug, geen modelbeurt', () => {
    const klaar = { id: 2, role: 'assistant', content: 'Antwoord', done: true }
    const berichten = markeerWeggegaan([VRAAG, klaar], { rapport: true, id: 3 })
    expect(berichten.slice(0, 2)).toEqual([VRAAG, klaar])
    expect(berichten[2]).toMatchObject({ content: RAPPORT_WEGGEGAAN, isError: true, herstel: 'rapport', weggegaan: true })
    expect(buildHistory(berichten)).toHaveLength(2)
  })

  it('gaat als afgebroken beurt naar de server, zodat die de beurt afsluit (#548)', () => {
    const berichten = markeerWeggegaan([VRAAG])
    expect(buildHistory(berichten).at(-1)).toEqual({ role: 'assistant', content: '', afgebroken: true })
  })
})

describe('eindigtWeggegaan (#772)', () => {
  it('kijkt over een grafiek van de gestopte run heen', () => {
    const berichten = [...markeerWeggegaan([VRAAG, { id: 2, role: 'assistant', content: 'x', done: false }]), { id: 3, role: 'assistant', figures: [{}], done: true }]
    expect(eindigtWeggegaan(berichten)).toBe(true)
  })

  it('is onwaar zodra er daarna verder gevraagd is', () => {
    expect(eindigtWeggegaan([...markeerWeggegaan([VRAAG]), { id: 4, role: 'user', content: 'En nu?', done: true }])).toBe(false)
    expect(eindigtWeggegaan([])).toBe(false)
  })
})

describe('herstel na verversen of terugkeer (#772)', () => {
  beforeEach(() => localStorage.clear())

  it('houdt de markering, ook van een leeg antwoord, en maakt er geen "Verbinding verbroken" van', () => {
    persistCurrentChat('g1', markeerWeggegaan([VRAAG], { id: 2 }))
    const { messages } = loadCurrentChat()
    expect(messages).toHaveLength(2)
    expect(messages[1]).toMatchObject({ weggegaan: true, stopped: true })
    expect(messages[1].interrupted).toBeUndefined()
  })
})

// #1625: herladen of het tabblad sluiten tijdens een antwoord gaf bij terugkeer "Verbinding verbroken — antwoord
// onvolledig". De pagina bewaart bij pagehide wat er staat; liep er een run, dan stopte de gebruiker die zelf.
describe('bijVertrek: bewaren bij pagehide (#1625)', () => {
  beforeEach(() => localStorage.clear())
  const LOPEND = [VRAAG, { id: 2, role: 'assistant', content: 'Half antwoord', done: false }]

  it('markeert een lopend antwoord als weggegaan, zodat het herstel "Gestopt omdat je wegging" toont', () => {
    persistCurrentChat('g1', bijVertrek(LOPEND, 'antwoord'))
    const { messages } = loadCurrentChat()
    expect(messages[1]).toMatchObject({ content: 'Half antwoord', done: true, stopped: true, weggegaan: true })
    expect(messages[1].interrupted).toBeUndefined()
  })

  it('markeert een lopend rapport met zijn eigen regel', () => {
    const klaar = [VRAAG, { id: 2, role: 'assistant', content: 'Antwoord', done: true }]
    expect(bijVertrek(klaar, 'rapport').at(-1)).toMatchObject({ content: RAPPORT_WEGGEGAAN, weggegaan: true })
  })

  it('laat het gesprek zoals het is zonder lopende run: een afgebroken antwoord blijft "Verbinding verbroken"', () => {
    expect(bijVertrek(LOPEND, null)).toBe(LOPEND)
    persistCurrentChat('g1', bijVertrek(LOPEND, null))
    const { messages } = loadCurrentChat()
    expect(messages[1]).toMatchObject({ interrupted: true })
    expect(messages[1].weggegaan).toBeUndefined()
  })
})
