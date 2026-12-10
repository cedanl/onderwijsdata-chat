import { focusEerste } from '../focusNa'

// Eerste focusbare element van de app (#687, WCAG 2.4.1): met het toetsenbord of een schermlezer meteen naar de
// inhoud, zonder eerst door de navigatie. De klik zet de focus zelf op <main>: een kale #main zou de URL veranderen
// en via de router een navigatie geven.
export const MAIN_ID = 'main'

// De tweede sprong op de chat (#1533): <main> begint daar met de zijbalk, dus het invoerveld lag tientallen Tab-stops
// verder. Doel is het invoerveld; staat dat er (nog) niet, dan het gesprek.
export const CHAT_INVOER_ID = 'chat-invoer'
export const GESPREK_ID = 'gesprek'

// `doelen`: ids in volgorde van voorkeur; de focus gaat naar het eerste dat hem aanneemt. Nooit een URL-wijziging.
// <main> schuift met zijn bovenkant in beeld; een ander doel (het invoerveld onderaan) alleen zover als nodig.
export default function SkipLink({ doelen = [MAIN_ID], children = 'Naar de inhoud' }) {
  const spring = (event) => {
    event.preventDefault()
    if (!focusEerste(...doelen.map(id => `#${id}`))) return
    const doel = document.activeElement
    doel.scrollIntoView?.(doel.id === MAIN_ID ? undefined : { block: 'nearest' })
  }
  return <a className="skip-link" href={`#${doelen[0]}`} onClick={spring}>{children}</a>
}
