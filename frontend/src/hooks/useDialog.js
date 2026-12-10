import { useEffect, useRef } from 'react'
import { focusEerste } from '../focusNa'

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

// Key handlers of the open dialogs, the topmost last. One document listener serves only the topmost,
// so with a dialog opened from another (privacy from settings, #572) Escape closes just the upper one
// and the Tab traps do not fight.
const openDialogs = []

function onDocumentKeyDown(e) {
  openDialogs.at(-1)?.(e)
}

// Zet de focus op het terugvaldoel: een ref, of kiezers waarvan het eerste element dat de focus aanneemt hem krijgt.
function focusTerugval(doel) {
  if (!doel) return
  if (typeof doel === 'string' || Array.isArray(doel)) focusEerste(...[doel].flat())
  else doel.current?.focus?.()
}

// Modal behaviour for the element the returned ref is attached to: focus moves in on open,
// Tab stays inside, Escape closes, and focus returns to whatever opened it.
// Een dialoog die vanzelf opent (de welkomstdialoog) heeft <body> als opener; ook een opener die weg of uitgeschakeld
// is neemt de focus niet terug. Dan gaat hij naar `fallbackFocus` (kiezer, lijst kiezers of ref), anders bleef hij op
// <body> en begon een toetsenbordgebruiker weer bovenaan (#1531, WCAG 2.4.3).
export function useDialog(onClose, { fallbackFocus } = {}) {
  const ref = useRef(null)
  const onCloseRef = useRef(onClose)
  const fallbackRef = useRef(fallbackFocus)
  useEffect(() => {
    onCloseRef.current = onClose
    fallbackRef.current = fallbackFocus
  })

  useEffect(() => {
    const dialog = ref.current
    const opener = document.activeElement
    const focusables = () => [...dialog.querySelectorAll(FOCUSABLE)]
    ;(focusables()[0] ?? dialog).focus()

    function onKeyDown(e) {
      if (e.key === 'Escape') {
        e.preventDefault()
        onCloseRef.current?.()
        return
      }
      if (e.key !== 'Tab') return
      const items = focusables()
      if (!items.length) {
        e.preventDefault()
        return
      }
      const first = items[0]
      const last = items[items.length - 1]
      const outside = !dialog.contains(document.activeElement)
      if (e.shiftKey && (outside || document.activeElement === first)) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && (outside || document.activeElement === last)) {
        e.preventDefault()
        first.focus()
      }
    }

    if (!openDialogs.length) document.addEventListener('keydown', onDocumentKeyDown)
    openDialogs.push(onKeyDown)
    return () => {
      openDialogs.splice(openDialogs.indexOf(onKeyDown), 1)
      if (!openDialogs.length) document.removeEventListener('keydown', onDocumentKeyDown)
      if (opener instanceof HTMLElement && opener !== document.body && opener.isConnected) opener.focus()
      if (document.activeElement === opener && opener !== document.body) return
      if (document.activeElement && document.activeElement !== document.body && !dialog.contains(document.activeElement)) return
      focusTerugval(fallbackRef.current)
    }
  }, [])

  return ref
}
