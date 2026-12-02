### Voorbehouden in de eerste zin, uit code, en juistere herhaal- en ondergrensmeldingen (#1320)
- ROA (#1298): een antwoord op een hbo- of wo-vraag opent met "De ROA-cijfers gelden voor bacheloropleidingen, hbo en
  wo samen: ROA heeft geen afzonderlijk hbo-cijfer.", tenzij de eerste zin dat al zegt.
- UWV, actuele vraag (#1299): "UWV" alleen maakt een vacaturevraag geen archiefvraag meer; zo'n vraag krijgt het
  formulier met de actuele CBS-definities. Geeft het antwoord toch alleen het archief van mei 2023, dan opent het met
  een vaste zin: geen actuele UWV-stand, de CBS-stand als niet-gelijk alternatief, en de vraag welke je bedoelt.
- UWV, eigen weging (#1293): het sectorgetal heet in de eerste zin een berekening van de app, met de peildatum; de
  bronregel noemt de toeschrijving, en de antwoordcontrole markeert "volgens UWV" vóór dat getal.
- Correlatie en sommen (#1300): een correlatie op minder dan 30 punten opent met "In deze selectie is de lineaire
  samenhang zwak (r = …; n = …)" (of matig of sterk) en zegt niet meer "geen samenhang". Een grafiek die
  diplomasoorten optelt (bachelor, master, vervolg), zegt "som van …" in de titel.
- Herhaal deze analyse (#1290): een CBS-tabel uit `get_vacatures` of `get_ontstane_vacatures` wordt herhaald, met de
  stand van toen en nu; nooit meer "geen CBS-tabel" of "DUO en RIO volgen later" bij zo'n antwoord. Een andere bron
  (UWV, ROA) heet in de melding bij naam.
- Ondergrens (#1279): het antwoord van een vaste maat noemt een ondergrens alleen als er in de selectie een onderdrukte
  cel valt, niet op grond van het hele DUO-bestand. Zonder zo'n cel zeggen het antwoord (Telling), de CSV en de CSV bij
  een grafiek expliciet "geen ondergrens (0 onderdrukte cellen in de selectie)"; anders het aantal.
