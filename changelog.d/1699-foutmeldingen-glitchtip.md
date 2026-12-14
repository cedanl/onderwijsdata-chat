### Beheer: fouten melden aan GlitchTip, zonder gegevens (#1699)
- De server en de MCP-server kunnen fouten melden aan GlitchTip, de foutenverzamelaar van CEDA, met `GLITCHTIP_DSN`.
  Het staat standaard uit, met `APP_ENV=local` altijd, en nog op geen enkele omgeving aan: aanzetten vraagt de sleutel
  in het secret en egress naar de GlitchTip-host (docs/operatie.md).
- Een melding bevat alleen het type van de fout, de plaatsen in de code, het niveau, de versie en de omgeving, en van
  een logregel het vaste sjabloon. Nooit de fouttekst, vraag- of gesprekstekst, variabelen, het verzoek, de gebruiker
  of een volledig pad: de app bouwt elke melding opnieuw op uit een vaste lijst van toegestane velden.
- Nieuwe dependency `sentry-sdk` (het protocol van GlitchTip). Test leest `GLITCHTIP_DSN` optioneel uit het secret.
