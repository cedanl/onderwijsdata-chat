### Verwijzing naar de Prompt Library in de lege chat en de voettekst (#1324, #1325)
- Nieuwe instelling `PROMPT_LIBRARY_BASE_URL` (standaard leeg): het adres van de Prompt Library, alleen
  `https://<host>`. Een andere waarde (`http://`, een pad, query, fragment of inloggegevens) laat de app niet starten,
  met een Nederlandse melding. `GET /api/config` geeft het adres door als `prompt_library_base_url`.
- Met een adres staat in de lege chat onder de startvragen "Weet je niet welke vraag je moet stellen? Bekijk de
  sjablonen in de Prompt Library." met een link naar de sjablonen van deze app (`?tag=tag%3AEDUdata`). Op desktop in de
  zijbalk, op een telefoon in het welkomstblok, nooit twee keer; zodra er berichten zijn, is de regel weg (#1324).
- Met een adres heeft de voettekst van de startpagina een blok "Meer van Npuls" met de link "Prompt Library: prompts
  voor het onderwijs" (#1325). Beide links openen in een nieuw tabblad en zeggen dat tegen de schermlezer; de app
  roept de library zelf nooit aan. Zonder adres verandert er niets.
