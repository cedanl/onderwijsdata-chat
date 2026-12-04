### Numerus fixus: `keren_meedoen` uitgelegd (#1392)
- Het voorbehoud van de weergave `numerus_fixus` van `get_studiekeuze` zegt nu wat `keren_meedoen` is: het maximale
  aantal keren dat een kandidaat over de jaren aan de selectie voor een opleiding mag meedoen (landelijk hoogstens 3, de
  instelling kan minder kiezen; bron: Studiekeuze123). Ook `voertaal` en `aanmelden_uiterlijk` staan erin. Een test
  faalt als de rij een nieuw veld krijgt zonder uitleg, en een eval-case toetst de vraag over de Hanzehogeschool.

### Studiekeuzedatabase één keer als bron, met sha256 (#1393)
- Een lege zoekslag in de Studiekeuzedatabase (0 rijen, geen tabel geladen) gaf een tweede bronregel zonder sha256 naast
  die van het gevulde resultaat. Zo'n lege stap geeft nu geen bronregel meer: de Studiekeuzedatabase staat één keer onder
  het antwoord, altijd met de sha256 van de geladen export.
