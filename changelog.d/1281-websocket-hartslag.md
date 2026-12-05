### WebSocket-hartslag expliciet en gedocumenteerd (#1281)
- De `Dockerfile` start uvicorn nu met `--ws-ping-interval 20 --ws-ping-timeout 20`. Dat zijn de waarden die al golden
  als uvicorn-standaard; ze staan nu vast, zodat een upgrade ze niet stil verandert. Geen gedragswijziging.
- `docs/api.md` beschrijft de hartslag (protocol-ping elke 20 s, timeout 20 s; de `ping`-actie is optioneel) en wat een
  client doet na een gesloten verbinding: opnieuw verbinden, bij `4001` met een nieuw token, en `history` opvragen. Een
  lopende run gaat niet door in de nieuwe verbinding.
