### Toegankelijkheid en laadfouten: profielknop, rapporttitel, lettertype en lijsten die niet laden (#1658, #1663, #1621, #1622)
- De profielknop in de navigatiebalk heet nu "<naam>, Instellingen" (met de instelling ervoor als die er is), en de kop van een eigen rapport bevat alleen de titel; bewerken gaat met een eigen knop "Titel bewerken", ook met het toetsenbord (#1658).
- Het lettertype Inter wordt vooraf geladen (`<link rel="preload">` in `index.html`), zodat de tekst minder verspringt wanneer het font binnenkomt (#1663).
- Laadt de lijst met rapporten niet, dan staat er "De rapporten laden nu niet." met "Opnieuw proberen", in plaats van "Nog geen rapporten opgeslagen."; een lokale kopie blijft staan, met de zin dat die misschien niet actueel is (#1621).
- Laadt de lijst met gesprekken niet, dan zegt de zijbalk "De gesprekken laden nu niet." met "Opnieuw proberen"; een lokale kopie blijft eronder staan (#1622).
