### Privacy: het pseudoniem in het logboek en waar GlitchTip aan staat (#1664, #1714, #1710)
- De privacypagina in de app en `docs/privacy.md` zeggen nu dat per chatverbinding een vast pseudoniem van de
  accountnaam in het logboek kan staan (een controlecode met een geheim van de server, niet terug te rekenen), waarvoor
  het dient (verbruik per account, storing of misbruik opsporen) en dat "Verwijder al mijn gegevens" het logboek niet
  verwijdert.
- De privacypagina zegt niet meer dat GlitchTip uit staat: het staat alleen op playground aan, op de andere
  omgevingen niet. `docs/privacy.md` zegt hetzelfde, ook bij tracing.
- `docs/operatie.md` en `docs/deployment.md` noemen waar de MCP-extensie van SURF AI Chat en haar sleutel
  (`onderwijsdata-chat-mcp`, `MCP_API_KEYS`) beheerd worden, zonder de waarde.
