import { useState, useEffect, useRef, useId } from 'react'
import { suggereerInstellingen } from '../instellingenMatch'

const NIVEAUS = [
  { id: 'wo',  label: 'WO' },
  { id: 'hbo', label: 'HBO' },
  { id: 'mbo', label: 'MBO' },
]

// Exacte treffer op naam of afkorting eerst, dan namen of afkortingen die met de term beginnen, dan de rest (#1360).
function rang(inst, q) {
  const namen = [inst.naam, ...inst.aliassen].map(n => n.toLowerCase())
  if (namen.includes(q)) return 0
  if (namen.some(n => n.startsWith(q))) return 1
  return 2
}

// De lijst komt van App, die /api/instellingen één keer per paginalading ophaalt (#836).
// Een ARIA-combobox (#1358): het veld houdt de focus, de gemarkeerde optie gaat via aria-activedescendant.
export default function InstellingPicker({ inputId, value, onChange, instellingen: allInstellingen = [] }) {
  const [query, setQuery] = useState(value || '')
  const [niveauFilter, setNiveauFilter] = useState(new Set())
  const [open, setOpen] = useState(false)
  const [highlightIdx, setHighlightIdx] = useState(-1)
  const wrapperRef = useRef(null)
  const listRef = useRef(null)
  const inputRef = useRef(null)
  const id = useId()
  const lijstId = `${id}-lijst`
  const optieId = i => `${id}-optie-${i}`

  useEffect(() => { setQuery(value || '') }, [value])

  useEffect(() => {
    const handler = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const q = query.trim().toLowerCase()
  const filtered = allInstellingen.filter(inst => {
    if (niveauFilter.size > 0 && !niveauFilter.has(inst.type)) return false
    if (!q) return true
    if (inst.naam.toLowerCase().includes(q)) return true
    return inst.aliassen.some(a => a.toLowerCase().includes(q))
  })
  // sort is stabiel: binnen elke groep blijft de volgorde van de lijst.
  if (q) filtered.sort((a, b) => rang(a, q) - rang(b, q))

  // Niets gevonden: de dichtstbijzijnde namen aanbieden, binnen hetzelfde niveaufilter.
  const suggesties = filtered.length === 0 && query.trim()
    ? suggereerInstellingen(query, allInstellingen.filter(i => niveauFilter.size === 0 || niveauFilter.has(i.type)))
    : []

  const toggleNiveau = (id) => {
    setNiveauFilter(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
    setOpen(true)
    setHighlightIdx(-1)
  }

  const clearNiveauFilter = () => {
    setNiveauFilter(new Set())
    setHighlightIdx(-1)
    setOpen(true)
    inputRef.current?.focus()
  }

  const lijstOpen = open && filtered.length > 0
  const leegOpen = open && filtered.length === 0 && !!query.trim() && allInstellingen.length > 0

  const select = (inst) => {
    setQuery(inst.naam)
    onChange(inst.naam)
    setOpen(false)
    setHighlightIdx(-1)
  }

  const handleKeyDown = (e) => {
    if (!open && (e.key === 'ArrowDown' || e.key === 'Enter')) {
      setOpen(true)
      return
    }
    if (!open) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlightIdx(i => Math.min(i + 1, filtered.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlightIdx(i => Math.max(i - 1, 0))
    } else if (e.key === 'Enter' && highlightIdx >= 0 && highlightIdx < filtered.length) {
      e.preventDefault()
      select(filtered[highlightIdx])
    } else if (e.key === 'Escape' && (lijstOpen || leegOpen)) {
      // Eerst alleen de lijst dicht (#1359): stopPropagation houdt de Escape weg bij het dialoog (useDialog luistert op
      // document, React op de root), dus pas een tweede Escape sluit het dialoog.
      e.preventDefault()
      e.stopPropagation()
      setOpen(false)
      setHighlightIdx(-1)
    }
  }

  useEffect(() => {
    if (highlightIdx >= 0 && listRef.current) {
      const el = listRef.current.children[highlightIdx]
      if (el) el.scrollIntoView({ block: 'nearest' })
    }
  }, [highlightIdx])

  const niveauCounts = {}
  for (const inst of allInstellingen) {
    niveauCounts[inst.type] = (niveauCounts[inst.type] || 0) + 1
  }

  return (
    <div ref={wrapperRef} style={{ position: 'relative' }}>
      <div style={{ display: 'flex', gap: 6, marginBottom: 8 }}>
        {NIVEAUS.map(n => (
          <button
            key={n.id}
            type="button"
            onClick={() => toggleNiveau(n.id)}
            style={{
              padding: '4px 10px', borderRadius: 'var(--radius-sm)', fontSize: 'var(--font-klein)', fontWeight: 600,
              border: `1.5px solid ${niveauFilter.has(n.id) ? 'var(--blue-500)' : 'var(--gray-200)'}`,
              background: niveauFilter.has(n.id) ? 'var(--blue-50)' : 'var(--white)',
              color: niveauFilter.has(n.id) ? 'var(--blue-700)' : 'var(--gray-500)',
              cursor: 'pointer', transition: 'all .15s',
            }}
          >
            {n.label} {niveauCounts[n.id] ? `(${niveauCounts[n.id]})` : ''}
          </button>
        ))}
      </div>
      <input
        ref={inputRef}
        id={inputId}
        type="text"
        value={query}
        onChange={e => {
          setQuery(e.target.value)
          onChange(e.target.value)
          setOpen(true)
          setHighlightIdx(-1)
        }}
        onFocus={() => setOpen(true)}
        onBlur={e => {
          // Focus moving into the picker (list scrollbar, "Filter wissen") keeps it open.
          if (!wrapperRef.current?.contains(e.relatedTarget)) setOpen(false)
        }}
        onKeyDown={handleKeyDown}
        role="combobox"
        aria-autocomplete="list"
        aria-controls={lijstId}
        aria-expanded={lijstOpen}
        aria-activedescendant={lijstOpen && highlightIdx >= 0 && highlightIdx < filtered.length ? optieId(highlightIdx) : undefined}
        placeholder="Zoek op naam of afkorting..."
        autoComplete="off"
        className="instelling-search"
      />
      {leegOpen && (
        <div
          className="instelling-empty"
          role="status"
          style={{
            position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 10,
            marginTop: 4, padding: '10px 14px', fontSize: '.85rem', color: 'var(--gray-700)',
            background: 'var(--white)', border: '1.5px solid var(--gray-200)',
            borderRadius: 'var(--radius)', boxShadow: 'var(--shadow-lg)',
          }}
        >
          Geen instellingen gevonden voor &lsquo;{query.trim()}&rsquo;
          {niveauFilter.size > 0 && (
            <>
              {' '}binnen {NIVEAUS.filter(n => niveauFilter.has(n.id)).map(n => n.label).join(' of ')}.{' '}
              <button type="button" className="instelling-clear-filter" onClick={clearNiveauFilter}
                style={{ border: 'none', background: 'none', padding: 0, color: 'var(--blue-700)', textDecoration: 'underline', cursor: 'pointer', font: 'inherit' }}>
                Filter wissen
              </button>
            </>
          )}
          {suggesties.length > 0 && (
            <div className="instelling-suggesties" style={{ marginTop: 6 }}>
              Bedoel je{' '}
              {suggesties.map((inst, i) => (
                <span key={inst.naam}>
                  {i > 0 && (i === suggesties.length - 1 ? ' of ' : ', ')}
                  <button type="button" onClick={() => select(inst)}
                    style={{ border: 'none', background: 'none', padding: 0, color: 'var(--blue-700)', textDecoration: 'underline', cursor: 'pointer', font: 'inherit' }}>
                    {inst.naam}
                  </button>
                </span>
              ))}
              ?
            </div>
          )}
        </div>
      )}
      {lijstOpen && (
        <div
          ref={listRef}
          id={lijstId}
          role="listbox"
          aria-label="Onderwijsinstellingen"
          tabIndex={-1}
          style={{
            position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 10,
            marginTop: 4, maxHeight: 220, overflowY: 'auto',
            background: 'var(--white)', border: '1.5px solid var(--gray-200)',
            borderRadius: 'var(--radius)', boxShadow: 'var(--shadow-lg)',
          }}
        >
          {/* Kiezen op mousedown houdt de focus in het veld (preventDefault, geen blur); de click is voor schermlezers
              en spraakbediening, die alleen een click sturen (#1358). Het toetsenbord blijft in het veld
              (aria-activedescendant), daarom heeft de optie zelf geen toetsafhandeling. */}
          {filtered.map((inst, i) => (
            // eslint-disable-next-line jsx-a11y/click-events-have-key-events -- het toetsenbord bedient de lijst vanuit het veld
            <div
              key={inst.naam}
              id={optieId(i)}
              role="option"
              aria-selected={i === highlightIdx}
              tabIndex={-1}
              onMouseDown={e => { e.preventDefault(); select(inst) }}
              onClick={() => select(inst)}
              onMouseEnter={() => setHighlightIdx(i)}
              style={{
                padding: '8px 14px', cursor: 'pointer', fontSize: '.85rem',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                background: i === highlightIdx ? 'var(--blue-50)' : 'transparent',
              }}
            >
              <span style={{ fontWeight: 500, color: 'var(--gray-900)' }}>{inst.naam}</span>
              <span style={{
                fontSize: 'var(--font-klein)', fontWeight: 700, textTransform: 'uppercase',
                color: inst.type === 'wo' ? '#7C3AED' : inst.type === 'hbo' ? '#2563EB' : '#0F766E', // mbo: teal-700, 5,3:1 op de lichte achtergrond (teal-600 haalde 3,6:1)
                background: inst.type === 'wo' ? '#EDE9FE' : inst.type === 'hbo' ? '#EFF6FF' : '#F0FDFA',
                padding: '2px 6px', borderRadius: 4,
              }}>
                {inst.type}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
