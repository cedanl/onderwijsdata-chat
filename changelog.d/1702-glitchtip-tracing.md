### Beheer: tracing (Performance) naar GlitchTip, standaard uit en zonder gegevens (#1702)
- Met `GLITCHTIP_TRACES_SAMPLE_RATE` (van 0 tot en met 1, standaard 0 = uit) krijgt een steekproef van de verzoeken aan
  de API en `/mcp` en van de chatbeurten een transactie in GlitchTip, met het route-sjabloon als naam en een span per
  data-tool en per modelaanroep. Zo zijn trage routes, tools en modelaanroepen te zien. Alleen als het melden van
  fouten aanstaat (`GLITCHTIP_DSN`, niet lokaal).
- Ook hier een allowlist: de methode en status, het route-sjabloon, de naam van de tool, het model, de tokens in
  klassen en de duur. Nooit een URL met waarden of query, SQL, de vraag, prompt of het antwoord, toolargumenten, de
  gebruiker, een IP-adres of de opdrachtregel. `/health`, `/ready`, `/metrics`, `/version`, `/info` en de frontend
  krijgen geen transactie.
- Test en playground zetten de steekproef op 0.1 als gewone variabele; de andere omgevingen niet.
- Een melding aan GlitchTip noemt nu de tokens van de laatste modelaanroep, niet het totaal van de beurt tot dan.
