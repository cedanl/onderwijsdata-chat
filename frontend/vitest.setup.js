// jsdom 31 levert zelf matchMedia en rekent met de schermmaat (1024 breed). Dan geldt "(max-width: 1024px)" en
// rendert de chat als telefoon. De tests hadden altijd een stub die nooit matcht (`??=`): die zetten we
// hier voor alle tests vast, zodat een test die zelf matchMedia vervangt dat nog steeds kan.
if (typeof window !== 'undefined') {
  window.matchMedia = q => ({
    matches: false, media: q, onchange: null,
    addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false,
  })
}
