### Een gemelde fout-ID is ook na een herstart van de app na te gaan (#1305)
- Een interne fout ("Er ging intern iets mis (fout-ID …)") staat nu 30 dagen in de database, met tijdstip, waar de
  fout viel, het type, de plaats in de code en de versie; zonder fouttekst, vraag, antwoord of accountnaam. Tot nu toe
  stond dat alleen in het log van de pod, en dat is weg na elke uitrol: de vier fout-ID's uit de audit van 30-11 waren
  daardoor niet meer na te gaan. Opzoeken: `python -m persistence.interne_fout <fout-ID>` (zie docs/operatie.md).
