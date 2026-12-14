// #1634: de zijbalk en Ctrl+K zoeken in gesprekken langs één pad, zodat ze dezelfde treffers geven: beide gebruiken
// useConversationSearch, en alleen die hook vraagt GET /api/conversations met `q`. Het splitsen per woord en het
// wegvouwen van hoofdletters en accenten gebeurt op de server (persistence/db.py), niet in de browser.
import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const SRC = join(__dirname, '..')
const bron = pad => readFileSync(join(SRC, pad), 'utf8')

function bestanden(map) {
  return readdirSync(map).flatMap(naam => {
    const pad = join(map, naam)
    if (statSync(pad).isDirectory()) return naam === '__tests__' ? [] : bestanden(pad)
    return /\.(js|jsx)$/.test(naam) ? [relative(SRC, pad)] : []
  })
}

describe('één zoekpad voor gesprekken (#1634)', () => {
  it('de zijbalk (ChatPage) en het zoekpalet gebruiken allebei useConversationSearch', () => {
    for (const pad of ['pages/ChatPage.jsx', 'components/ZoekPalet.jsx']) {
      expect(bron(pad), pad).toMatch(/useConversationSearch\(\)/)
    }
  })

  it('alleen de hook zoekt met q in /api/conversations', () => {
    const metQ = bestanden(SRC).filter(pad => /fetchConversations\(\{[^}]*\bq:/.test(bron(pad)))
    expect(metQ).toEqual(['hooks/useConversationSearch.js'])
  })
})
