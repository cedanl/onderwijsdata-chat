### Lokaal weigert de app een vreemde Host-header (#1348)
- Met `APP_ENV=local` (geen login) krijgt elk HTTP-verzoek en elke WebSocket-upgrade met een `Host` buiten
  `localhost`, IP-adressen en de hosts van `SERVER_URL` en `CORS_ORIGINS` een HTTP 400, voordat er code van de app
  draait. Zo kan een pagina via DNS-rebinding de lokale app niet meer lezen of de API-sleutel van de ontwikkelaar
  gebruiken, ook niet via `/mcp`.
- `make dev`, de Vite-devserver, `localhost`, `127.0.0.1`, `[::1]` en het IP van een devcontainer werken zoals eerder.
  Andere omgevingen veranderen niet.
