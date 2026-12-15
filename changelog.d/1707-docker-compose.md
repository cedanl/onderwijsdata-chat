### Installatie: Docker Compose voor een instelling buiten SDP (#1707)
- `docker-compose.yml` start de chat met PostgreSQL en een reverse proxy (Caddy, met de WebSocket van de chat): kopieer
  `.env.example` naar `.env`, vul model, sleutel, `CHAT_SECRET`, `POSTGRES_PASSWORD` en een login in en draai
  `docker compose up -d`. Alleen de proxy heeft een poort; app en database zitten op een intern netwerk, met
  healthchecks en `restart: unless-stopped`. De app draait afgeschermd zoals in de Helm-chart: niet-root, alleen-lezen
  bestandssysteem met alleen `/tmp` schrijfbaar, geen capabilities en `no-new-privileges`. Het image staat op een vaste release (`IMAGE_TAG`, nooit `latest`), gelijk
  aan playground; `scripts/promotie.py promote` zet beide tegelijk.
- Eigen aanpassingen (een extra poort, https, een eigen proxy, een externe database) horen in
  `docker-compose.override.yml`, dat in `.gitignore` staat; `docker-compose.override.example.yml` is het voorbeeld.
- `.env.example` noemt nu alle variabelen die de app leest, elk met uitleg en de standaardwaarde uit de code; een test
  houdt dat gelijk. Uitleg staat in `docs/hosting.md` ("Docker Compose").
