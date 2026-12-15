### Beheer: foutmeldingen naar GlitchTip aan op playground (#1700)
- Playground leest `GLITCHTIP_DSN` optioneel uit het eigen secret `onderwijsdata-chat-glitchtip`. Dat secret staat
  niet in git en is niet van Flux (zoals `onderwijsdata-chat-mcp`); de beheerder maakt het aan en herstart de pod.
  Zonder het secret blijft het melden uit en start de pod zoals nu. Aanzetten: docs/operatie.md.
