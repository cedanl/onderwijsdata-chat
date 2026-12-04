"""De gebouwde React-app serveren, met caching die past bij Vite-uitvoer (#110).

Bestanden onder /assets dragen een inhoudshash in hun naam: een nieuwe build geeft
nieuwe namen, dus de browser mag ze een jaar bewaren zonder opnieuw te vragen.
index.html verwijst naar die namen en moet daarom bij elke load vers zijn, anders
draait een browser na een deploy nog de oude app.

Het manifest, de service worker en de iconen (frontend/public, #669, #670) maken de app installeerbaar. Ze
hebben geen hash in hun naam: manifest en worker zijn altijd vers (een browser vergelijkt de worker bij elke
start byte voor byte), de iconen blijven een week staan. licenties.md (het overzicht van de gebundelde npm-pakketten
dat `vite build` schrijft) komt als tekst, ook vers.

De gereserveerde paden (GERESERVEERDE_PADEN: /api, /docs, /redoc, /openapi.json, /status, /session, /user, /mcp en
/.well-known, elk met alles eronder) krijgen een JSON-404 in plaats van index.html (#482, #1239, #1277, #1371): een client
die een API-pad verkeerd spelt of een pad zoekt dat op een API lijkt, hoort een fout te zien en geen HTML met 200. Dat
geldt voor elke methode: een POST op een onbekend pad is een 404, geen 405 (#1156). Een echte route op zo'n pad (het
schema, /mcp uit server.py) staat ervoor en wint. Overzicht in docs/routing.md.

HEAD op een pad van de app-shell antwoordt als GET, zonder body (#654). Een pad dat een
andere route kent (/health, /api/config) houdt bij een andere methode zijn 405, zoals voorheen.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send

from core.foutmeldingen import NIET_GEVONDEN

_EEN_JAAR = "public, max-age=31536000, immutable"
_EEN_WEEK = "public, max-age=604800"
# Losse bestanden in de root van dist en hun MIME-type; een gewone route, want de catch-all geeft anders index.html.
_ROOT_BESTANDEN = {
    "manifest.webmanifest": "application/manifest+json",
    "sw.js": "text/javascript",
    # De licenties van de gebundelde npm-pakketten (build.license in vite.config.js): tekst, geen app-shell.
    "licenties.md": "text/markdown; charset=utf-8",
}
# Paden die nooit de app-shell geven, met alles eronder: zonder echte route een JSON-404 (#482, #1239, #1277). De frontend heeft
# geen client-route met een van deze namen; docs/routing.md noemt ze. /.well-known (#1371): daar zoeken MCP-clients OAuth- en
# OIDC-metadata; HTML met 200 gaf hun een parse-fout in plaats van "geen metadata".
GERESERVEERDE_PADEN = (
    "/api",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/status",
    "/session",
    "/user",
    "/mcp",
    "/.well-known",
)


class _StatischMetCache(StaticFiles):
    """Statische bestanden met één vaste Cache-Control op elk 200-antwoord."""

    def __init__(self, *, cache_control: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self._cache_control = cache_control

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = self._cache_control
        return response


class _CatchAllRoute(APIRoute):
    """Een catch-all die voor een andere methode dan de zijne een 404 geeft, geen 405 met `Allow: GET` (#1156).

    Starlette ziet een GET-route die het pad dekt als een bekend pad met een verkeerde methode. Daarmee kreeg een POST
    op een pad dat niet bestaat een 405, en dacht een client dat het eindpunt bestaat. Een route die het pad echt
    kent staat vóór deze, en houdt dus zijn 405: de router gebruikt de eerste route die op het pad past.
    """

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.methods and scope["method"] not in self.methods:
            raise HTTPException(status_code=404, detail=NIET_GEVONDEN)
        await super().handle(scope, receive, send)


class _SpaRoute(_CatchAllRoute):
    """De catch-all van de app-shell, die een HEAD beantwoordt als GET.

    FastAPI zet HEAD niet bij een GET-route. De router geeft een HEAD alleen aan deze route als
    geen eerdere route het pad kent; kent een wel het pad (/health, /api/ping, de JSON-404 onder
    /api), dan antwoordt die zelf met 405. Methods blijft GET: het schema krijgt er niets bij.
    """

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["method"] == "HEAD":
            # Een kopie: de server houdt HEAD in zijn eigen scope en stuurt dan geen body mee.
            scope = {**scope, "method": "GET"}
        await super().handle(scope, receive, send)


def mount_frontend(app: FastAPI, dist: Path) -> None:
    app.mount("/assets", _StatischMetCache(directory=dist / "assets", cache_control=_EEN_JAAR), name="assets")
    # Een dist van vóór #669 heeft geen icons: dan start de app zonder die mount in plaats van te falen.
    if (dist / "icons").is_dir():
        app.mount("/icons", _StatischMetCache(directory=dist / "icons", cache_control=_EEN_WEEK), name="icons")

    def root_bestand(naam: str, media_type: str) -> None:
        @app.api_route("/" + naam, methods=["GET", "HEAD"], include_in_schema=False)
        async def serveer() -> Response:
            pad = dist / naam
            if not pad.is_file():
                return JSONResponse({"detail": NIET_GEVONDEN}, status_code=404)
            return Response(content=pad.read_bytes(), media_type=media_type, headers={"Cache-Control": "no-cache"})

    for naam, media_type in _ROOT_BESTANDEN.items():
        root_bestand(naam, media_type)

    async def gereserveerd_pad() -> JSONResponse:
        return JSONResponse({"detail": NIET_GEVONDEN}, status_code=404)

    for basis in GERESERVEERDE_PADEN:
        for pad in (basis, basis + "/{rest:path}"):
            app.router.add_api_route(
                pad, gereserveerd_pad, methods=["GET"], include_in_schema=False, route_class_override=_CatchAllRoute
            )

    async def serve_spa(full_path: str) -> Response:
        return Response(
            content=(dist / "index.html").read_text(),
            media_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )

    app.router.add_api_route(
        "/{full_path:path}", serve_spa, methods=["GET"], include_in_schema=False, route_class_override=_SpaRoute
    )
