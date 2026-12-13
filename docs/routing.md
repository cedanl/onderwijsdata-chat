---
icon: lucide/route
---

# Routing: app-shell of JSON

Met een gebouwde frontend (`frontend/dist`) serveert de server ook de React-app. Een pad dat geen eigen route heeft,
krijgt `index.html` met 200: de app kiest dan zelf de pagina (`/chat`, `/rapporten`, `/dashboards?id=…` voor een dashboard). Dat staat
in `frontend_static.py`.

## Rapporten en dashboards openen

Een rapport of dashboard openen vanuit de galerij voegt een regel aan de geschiedenis van de browser toe
(`/rapporten?id=…`, `/dashboards?id=…`). De terugknop van de browser brengt je dan weer bij de galerij.

- De knop "← Rapporten" of "← Dashboards" in de werkbalk gaat terug naar die galerij. Kwam je via een directe link
  binnen, dan vervangt de galerij het rapport of dashboard in de geschiedenis. Een tweede keer terug verlaat dus altijd
  de galerij, zonder lus.
- "Rapporten" in de navigatiebalk toont de galerij, ook als er een rapport open is. De focus staat dan op de kop
  "Rapporten".
- Een rapport dat net in de chat klaar is, opent zonder extra geschiedenisregel: het gaat mee als navigatiestate, niet
  in de URL.

## Gereserveerde paden

Een paar paden geven nooit de app-shell (`GERESERVEERDE_PADEN` in `frontend_static.py`). Zonder echte
route antwoorden ze met 404 en `{"detail": "Niet gevonden"}`, ook alles eronder:

| Pad | Waarom gereserveerd |
|---|---|
| `/api` en `/api/…` | De REST-API ([API](api.md)): een typfout in een API-pad hoort een fout te geven, geen HTML |
| `/mcp` en `/mcp/…` | De MCP-server (nog niet beschreven op deze site); `/mcp` en `/mcp/` hebben een eigen route in `server.py`, ook als MCP uit staat (dan JSON-404) |
| `/docs` | Hier zoeken clients Swagger UI; die is er niet |
| `/redoc` | Hier zoeken clients ReDoc; dat is er ook niet |
| `/openapi.json` | Hier zoeken clients het schema; dat staat onder `/api/openapi.json` |
| `/status`, `/session`, `/user` | Namen die op een API lijken; scanners en clients die ze proberen, horen geen 200 |
| `/.well-known` en `/.well-known/…` | Hier zoeken MCP-clients OAuth- en OIDC-metadata (`oauth-protected-resource`, `openid-configuration`). De app heeft geen OAuth-metadata; een 404 met JSON zegt dat, HTML met 200 gaf een parse-fout |

Wat er voor alle gereserveerde paden geldt:

- `HEAD` geeft dezelfde 404, zonder body.
- Een andere methode (`POST`, `PUT`, `PATCH`, `DELETE`) geeft ook 404, geen 405.
- Een echte route op zo'n pad wint: de router neemt de eerste route die past, en de gereserveerde paden staan pas na alle
  routes van de app. Zo geeft een app met het schema op `/openapi.json` gewoon het schema.
- Alleen het hele segment telt: `/apidocs`, `/users` of `/statusbalk` zijn gewone paden van de app-shell.

De frontend heeft geen pagina met een van deze namen. Komt er een, kies dan een andere naam of haal het pad uit de lijst
(met een test in `tests/test_frontend_static.py`).

## Uitzondering: dashboards met een onbekende instelling

De dashboard-eindpunten onder `/api/dashboard/` geven voor een instelling die ze niet kennen geen 404, maar 200 met
`gevonden: false` (bij `regio` en `opleidingen` met suggesties in `beschikbare_instellingen`). Het pad bestaat; alleen
de gevraagde instelling niet, en het dashboard toont dan de suggesties. Zie [Dashboards](dashboards.md). Een bron die niet laadt, geeft 503.
