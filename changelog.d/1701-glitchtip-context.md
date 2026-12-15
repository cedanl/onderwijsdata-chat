### Beheer: GlitchTip-meldingen met structurele context, nog steeds zonder gegevens (#1701)
- Een melding aan GlitchTip noemt nu ook waar de fout viel (route-sjabloon, methode en status, de data-tool, de plek in
  de app uit een vaste lijst), de keten van uitzonderingstypen, een korte foutcode, de omgeving (Python, OS,
  architectuur, versies van de belangrijkste bibliotheken, installatiewijze, CPU en geheugen in klassen, commit) en het
  verloop (model, duur van de beurt of tool, latentie en tokens in klassen), met een toevallig run-id per proces.
- Dezelfde oorzaak met een andere fouttekst of padwaarde staat onder één issue: de `fingerprint` is type plus
  codeplaats (module, functie).
- Een toolfout wordt één melding met stacktrace en de naam van de tool, in plaats van alleen de logregel.
- Nog steeds nooit de fouttekst, vraag- of gesprekstekst, toolargumenten, variabelen, het verzoek of de gebruiker: de
  allowlist geldt per sleutel en per waardevorm, en getallen staan er alleen als klasse in. De volledige lijst staat in
  docs/privacy.md. Zonder `GLITCHTIP_DSN` of met `APP_ENV=local` gebeurt er niets, zoals voorheen.
