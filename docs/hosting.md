---
icon: lucide/hard-drive
---

# Professioneel hosten

Deze pagina beschrijft hoe je `onderwijsdata-chat` productierijp maakt. De lokale standaardinstelling (SQLite, wachtwoordlogin) is bedoeld voor ontwikkeling en demo's.

---

## Overzicht

| Component | Lokaal (standaard) | Productie |
|-----------|-------------------|-----------|
| Database | SQLite (`onderwijsdata.db`) | PostgreSQL (beheerde cloud-service) |
| Authenticatie | Gebruikersnaam/wachtwoord in `.env` | SURF SRAM-login via OIDC (wachtwoordlogin blijft mogelijk als fallback) |

---

## 1. Database — PostgreSQL

SQLite ondersteunt meerdere gelijktijdige lezers en één schrijver tegelijk. Voor de multi-user-uitrol van deze app kiezen we PostgreSQL vanwege schrijfconcurrentie, beheer en het deploymentprofiel; dat is een keuze voor de app, geen algemene beperking van SQLite.

### Kies een aanbieder

| Aanbieder | Geschikt voor |
|-----------|---------------|
| **Azure Database for PostgreSQL** | Azure-omgevingen, SURF Research Cloud |
| **Supabase** | Snel opzetten, gratis tier beschikbaar |
| **AWS RDS** | AWS-omgevingen |
| **Self-hosted** | On-premise of eigen server |

### Instellen

De app leest de `POSTGRES_URI` omgevingsvariabele (een gewone libpq-URI; de app gebruikt `psycopg2`):

```dotenv
POSTGRES_URI=postgresql://gebruiker:wachtwoord@host:5432/onderwijsdata_chat
```

Zonder `POSTGRES_URI` valt de app terug op SQLite (`DATABASE_PATH`, standaard `onderwijsdata.db`).

Postgres-verbindingen worden hergebruikt: het proces houdt er hoogstens `POSTGRES_POOL_SIZE` (standaard 8) tegelijk open en een aanroep daarboven wacht op een vrije. Houd dat onder `max_connections` van de server, maal het aantal pods. Na een herstart of failover van PostgreSQL liggen er dode verbindingen in de pool. Faalt het eerste statement van een aanroep daarop, dan vervangt de app die verbinding en gaat dat statement opnieuw, zonder fout voor de aanvraag (in het log: "Dode verbinding uit de pool vervangen"). Een nieuwe verbinding krijgt `connect_timeout=5` en TCP-keepalives (30 s rust, daarna 3 keer elke 10 s), tenzij `POSTGRES_URI` die zelf zet.

De app maakt de tabellen automatisch aan bij de start (`CREATE TABLE IF NOT EXISTS` in `persistence/db.py`). Alleen de database en de databasegebruiker moeten al bestaan; op een eigen Postgres-server kun je die aanmaken met `scripts/db-init.sql` (als superuser, met het wachtwoord als variabele: `psql -U postgres -v wachtwoord='…' -f scripts/db-init.sql`). Op SURF SDP levert het platform de database en de URI al — zie `docs/deployment.md` in de repository.

!!! warning "Nooit `onderwijsdata.db` committen"
    Het SQLite-bestand staat in `.gitignore`. Houd dat zo — databasebestanden horen niet in de repo.

---

## 2. Authenticatie

Er zijn twee manieren van inloggen, die naast elkaar kunnen bestaan:

- **SURF SRAM via OIDC** — institutionele accounts. Actief zodra `OIDC_PROVIDER` en de overige OIDC-variabelen zijn ingesteld (zie [Configuratie → Authenticatie](configuratie/index.md#chatgeschiedenis-authenticatie)). De implementatie staat in `auth/oidc.py` en `routes/auth.py`; de testomgeving draait hiermee.
- **Gebruikersnaam/wachtwoord** via `CHAT_USERS`, met HMAC-tokens. Handig lokaal, voor demo-accounts en als fallback.

Beide vereisen `CHAT_SECRET` voor het ondertekenen van tokens.

---

## 3. Deployment

### Docker

Gebruik de `Dockerfile` in de repo; die bouwt in drie stappen:

1. de frontend (de in de `Dockerfile` vastgepinde `node:26-alpine`, `npm ci && npm run build`; de digest in de `Dockerfile` is leidend);
2. de Python-afhankelijkheden (`python:3.14-slim`, uv gepind, `uv sync --frozen --no-dev --no-editable --extra
   postgres`), met de compiler alleen in deze stap. De bronpakketten uit `packages/` worden eerst gekopieerd en komen als
   gewone (niet-editable) pakketten in de `.venv`, inclusief hun catalogusdata;
3. het runtime-image (`python:3.14-slim`): alleen de `.venv`, de code en de gebouwde frontend, als non-root `appuser`,
   gestart met `.venv/bin/uvicorn server:app --no-server-header --timeout-graceful-shutdown 45`.

`npm run build` schrijft naast de app `frontend/dist/licenties.md`: de gebundelde npm-pakketten met naam, versie,
licentie en licentietekst (`build.license` in `frontend/vite.config.js`). De app serveert het op de vaste URL
`/licenties.md` als `text/markdown`, nooit als de app-shell; de voet van de homepage linkt ernaar. CI faalt als het
overzicht na de build ontbreekt of React, Plotly of Chart.js niet noemt (`frontend/scripts/licentieOverzicht.js`).

```bash
docker build -t onderwijsdata-chat .
```

Geef omgevingsvariabelen mee via Docker of je platform — nooit in de image zelf:

```bash
docker run -p 8000:8000 \
  -e CHAT_SECRET="..." \
  -e CHAT_USERS="admin:wachtwoord" \
  -e AZURE_AI_API_KEY="..." \
  -e MODEL="azure_ai/claude-sonnet-5-5" \
  -e AVAILABLE_MODELS="azure_ai/claude-sonnet-5-5,azure_ai/claude-opus-5-5" \
  onderwijsdata-chat
```

### SURF Research Cloud

1. Maak een component aan met het Docker-image dat je hierboven bouwt (de pipeline pusht alleen naar de eigen
   Harbor-registry van SDP; er is geen openbaar image)
2. Koppel een managed PostgreSQL-instantie
3. Stel omgevingsvariabelen in via de SURF-interface

---

## Checklist productiedeployment

- [ ] `CHAT_SECRET` ingesteld als omgevingsvariabele (niet in repo)
- [ ] `CHAT_USERS` ingesteld met sterke wachtwoorden
- [ ] API keys als secrets in het hostingplatform, niet in code
- [ ] `AVAILABLE_MODELS` ingesteld als de provider meerdere model-deployments heeft
- [ ] `onderwijsdata.db` (SQLite, alleen zonder `POSTGRES_URI`) staat in `.gitignore`
- [ ] PostgreSQL via `POSTGRES_URI`, met TLS (`sslmode=require` of strenger)
- [ ] Inloggen via SRAM (OIDC). De `CHAT_USERS`-fallback vergelijkt wachtwoorden als platte tekst en kent geen wachtwoordhashverificatie: gebruik hem alleen voor lokaal gebruik of een demo, met de waarden als secret (SECURITY.md S21)
- [ ] `APP_ENV=production`: JSON-logs en geen API-documentatie
- [ ] `LOG_LEVEL=INFO` (niet `DEBUG`) en `LOG_HASH_SECRET` als secret
- [ ] Back-ups en een geteste herstelprocedure
