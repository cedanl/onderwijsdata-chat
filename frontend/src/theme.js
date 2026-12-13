// Explicit choices get their own class, so the prefers-color-scheme fallback
// in styles.css (html:not(.dark):not(.light)) only applies before this runs
// or in system mode.
// De statusbalk van een geïnstalleerde app (#672): de kleur van de navbar in het thema dat de gebruiker koos. Zonder
// keuze ('system') houdt elke meta zijn eigen kleur voor zijn media-query, zoals index.html ze zet.
export const THEME_COLOR = { light: '#FFFFFF', dark: '#1A1F2E' }

function zetThemeColor(mode, isDark) {
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    const voorDonker = mode === 'system' ? (meta.getAttribute('media') || '').includes('dark') : isDark
    meta.setAttribute('content', THEME_COLOR[voorDonker ? 'dark' : 'light'])
  }
}

// In modus 'system' volgt de app een wissel van het OS zonder herladen (#1639). Er hangt hooguit één luisteraar: elke
// applyMode haalt de vorige weg, ook bij een wissel naar licht of donker. Grafieken volgen de klasse zelf
// (useDarkMode observeert <html>). Oude Safari kent alleen addListener/removeListener; zonder beide geen luisteraar.
let systeemLuisteraar = null

export function stopSysteemLuisteraar() {
  if (!systeemLuisteraar) return
  const { mql, f } = systeemLuisteraar
  if (typeof mql.removeEventListener === 'function') mql.removeEventListener('change', f)
  else if (typeof mql.removeListener === 'function') mql.removeListener(f)
  systeemLuisteraar = null
}

function zetKlassen(mode, prefersDark) {
  const isDark = mode === 'dark' || (mode === 'system' && prefersDark)
  document.documentElement.classList.toggle('dark', isDark)
  document.documentElement.classList.toggle('light', mode === 'light')
  zetThemeColor(mode, isDark)
}

export function applyMode(mode) {
  stopSysteemLuisteraar()
  const mql = window.matchMedia('(prefers-color-scheme: dark)')
  zetKlassen(mode, mql.matches)
  if (mode !== 'system') return
  const f = e => zetKlassen('system', e.matches)
  if (typeof mql.addEventListener === 'function') mql.addEventListener('change', f)
  else if (typeof mql.addListener === 'function') mql.addListener(f)
  else return
  systeemLuisteraar = { mql, f }
}
