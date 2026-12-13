import { useState, useEffect } from 'react'

// Een miniatuur in een galerijkaart (rapporten #633, dashboards #933): de bovenkant van een pagina van 960 px breed,
// verkleind tot de breedte van de kaart en 155 px hoog.
export const MINIATUUR_BREEDTE = 960
export const MINIATUUR_HOOGTE = 155

// Near the viewport: a card this close to the screen loads its thumbnail before it scrolls in.
const IN_BEELD_MARGE = '300px'

// True while the element is on or near the screen. Without IntersectionObserver (old browser, tests)
// everything counts as in view, as before #633.
// `marge`: how far outside the screen counts as near. `blijvend`: once near, it stays true and the observer stops; for
// something that is drawn once and must not disappear when it scrolls away again (a Plotly chart or map).
export function useInBeeld(ref, aan = true, { marge = IN_BEELD_MARGE, blijvend = false } = {}) {
  const [inBeeld, setInBeeld] = useState(() => typeof IntersectionObserver === 'undefined')
  const klaar = blijvend && inBeeld
  useEffect(() => {
    const el = ref.current
    if (!aan || klaar || !el || typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(([entry]) => {
      if (blijvend && !entry.isIntersecting) return
      setInBeeld(entry.isIntersecting)
    }, { rootMargin: marge })
    obs.observe(el)
    return () => obs.disconnect()
  }, [ref, aan, marge, blijvend, klaar])
  return inBeeld
}

// De schaal van de pagina in de kaart: de breedte van het element gedeeld door MINIATUUR_BREEDTE, ook na een resize.
export function useMiniatuurSchaal(ref, aan = true) {
  const [schaal, setSchaal] = useState(0.25)
  useEffect(() => {
    const el = ref.current
    if (!aan || !el || typeof ResizeObserver === 'undefined') return
    const obs = new ResizeObserver(([entry]) => setSchaal(entry.contentRect.width / MINIATUUR_BREEDTE))
    obs.observe(el)
    return () => obs.disconnect()
  }, [ref, aan])
  return schaal
}
