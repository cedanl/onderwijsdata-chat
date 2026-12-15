### Beheer: foutmeldingen van een installatie buiten SDP naar GlitchTip, verkend (#1706)
- Nieuwe pagina `docs/foutmeldingen-buiten-sdp.md`: hoe een installatie buiten SDP fouten meldt aan de GlitchTip van
  CEDA (alleen uitgaand HTTPS, de DSN als geheim met één project per installatie, aan of uit per installatie), wat
  meegaat en wat nooit, `release`, `environment` en `installatie` per installatie, en het vervolg (gemaskeerde
  vraagtekst, tool-skelet, installatie-label).
- Geen wijziging in de app: alleen uitzonderingen en ERROR-regels gaan mee, zonder vraagtekst of veldnamen. Nieuwe
  tests (`tests/test_foutmelding_buiten_sdp.py`) pinnen die stand.
