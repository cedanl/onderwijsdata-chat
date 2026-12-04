// Eén spelling in de dashboards: "en" in plaats van "&", en geen hoofdletter midden in een naam.
import { describe, it, expect } from 'vitest'
import { SECTOR_LABELS, labelRegels } from '../components/dashboards/shared/chart-opts'
import { bronBadge } from '../components/dashboards/shared/shell'

describe('sectornamen', () => {
  it('hebben geen "&" en alleen een hoofdletter vooraan', () => {
    for (const label of Object.values(SECTOR_LABELS)) {
      expect(label).not.toContain('&')
      expect(label.slice(1)).toBe(label.slice(1).toLowerCase())
    }
    expect(SECTOR_LABELS.GEDRAG_EN_MAATSCHAPPIJ).toBe('Gedrag en maatschappij')
    expect(SECTOR_LABELS.TAAL_EN_CULTUUR).toBe('Taal en cultuur')
  })

  it('breken in een smalle kolom op een spatie', () => {
    expect(labelRegels(SECTOR_LABELS.GEDRAG_EN_MAATSCHAPPIJ)).toEqual(['Gedrag en', 'maatschappij'])
  })
})

describe('bronBadge', () => {
  it('somt de bronnen op met "en" voor de laatste', () => {
    expect(bronBadge([{ bron: 'DUO' }, { bron: 'CBS' }, { bron: 'ROA' }])).toBe('DUO, CBS en ROA')
    expect(bronBadge([{ bron: 'DUO' }, { bron: 'CBS' }])).toBe('DUO en CBS')
    expect(bronBadge([{ bron: 'DUO' }, { bron: 'DUO' }])).toBe('DUO')
  })
})
