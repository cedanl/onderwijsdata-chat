"""Gehashte assets worden één keer geladen; index.html altijd vers, zodat een deploy direct doorkomt (#110)."""

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from core.foutmeldingen import NIET_GEVONDEN
from frontend_static import mount_frontend
from tests.lokaal import LokaleTestClient


def _client(tmp_path) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-Dk14s_LX.js").write_text("console.log(1)")
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    app = FastAPI()
    mount_frontend(app, tmp_path)
    return LokaleTestClient(app)


def test_gehashte_asset_mag_een_jaar_in_de_cache(tmp_path):
    resp = _client(tmp_path).get("/assets/index-Dk14s_LX.js")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_index_html_wordt_altijd_opnieuw_gevraagd(tmp_path):
    client = _client(tmp_path)
    for pad in ("/", "/login", "/chat/123"):
        resp = client.get(pad)
        assert resp.status_code == 200
        assert "EDUdata" in resp.text
        assert resp.headers["cache-control"] == "no-cache"


def _client_met_pwa(tmp_path) -> TestClient:
    (tmp_path / "icons").mkdir()
    (tmp_path / "icons" / "icon-192.png").write_bytes(b"\x89PNG")
    (tmp_path / "manifest.webmanifest").write_text('{"name": "EDUdata"}')
    (tmp_path / "sw.js").write_text("self.addEventListener('fetch', () => {})")
    return _client(tmp_path)


def test_manifest_heeft_het_manifest_type_en_is_altijd_vers(tmp_path):
    """#669: zonder de route vangt de catch-all het pad en krijgt de browser index.html."""
    client = _client_met_pwa(tmp_path)
    for methode in (client.get, client.head):
        resp = methode("/manifest.webmanifest")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/manifest+json")
        assert resp.headers["cache-control"] == "no-cache"
    assert client.get("/manifest.webmanifest").json() == {"name": "EDUdata"}


def test_service_worker_is_javascript_en_wordt_bij_elke_start_vergeleken(tmp_path):
    """#670: een worker die de browser uit zijn http-cache haalt, wordt nooit bijgewerkt; met de catch-all is het HTML."""
    client = _client_met_pwa(tmp_path)
    for methode in (client.get, client.head):
        resp = methode("/sw.js")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/javascript")
        assert resp.headers["cache-control"] == "no-cache"
    assert "addEventListener" in client.get("/sw.js").text


def test_licentieoverzicht_is_tekst_en_geen_app_shell(tmp_path):
    """Het overzicht van de gebundelde npm-pakketten uit `vite build` komt als markdown, niet als index.html."""
    (tmp_path / "licenties.md").write_text("# Licenses\n\n## react - 19.3.1 (MIT)\n", encoding="utf-8")
    client = _client(tmp_path)
    for methode in (client.get, client.head):
        resp = methode("/licenties.md")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/markdown")
        assert resp.headers["cache-control"] == "no-cache"
    tekst = client.get("/licenties.md").text
    assert "react" in tekst
    assert "<!doctype html" not in tekst.lower()


def test_dist_zonder_licentieoverzicht_geeft_404_en_geen_html(tmp_path):
    resp = _client(tmp_path).get("/licenties.md")
    assert resp.status_code == 404
    assert resp.json() == {"detail": NIET_GEVONDEN}


def test_icoon_blijft_een_week_in_de_cache_maar_is_niet_immutable(tmp_path):
    resp = _client_met_pwa(tmp_path).get("/icons/icon-192.png")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "public, max-age=604800"


@pytest.mark.parametrize("pad", ["/manifest.webmanifest", "/sw.js"])
def test_dist_zonder_manifest_en_worker_start_en_geeft_geen_spa_als_script(tmp_path, pad):
    # Een dist van vóór #669: de app start nog, en een browser krijgt geen index.html als manifest of worker.
    resp = _client(tmp_path).get(pad)
    assert resp.status_code == 404
    assert resp.json() == {"detail": NIET_GEVONDEN}


def test_ontbrekende_asset_is_404_en_niet_de_spa(tmp_path):
    resp = _client(tmp_path).get("/assets/bestaat-niet.js")
    assert resp.status_code == 404
    assert "cache-control" not in resp.headers


def test_onbekende_api_route_is_json_404_en_niet_de_spa(tmp_path):
    """#482: een typfout in een API-pad gaf index.html met 200."""
    client = _client(tmp_path)
    for pad in ("/api", "/api/bestaat-niet", "/api/x/y/z"):
        resp = client.get(pad)
        assert resp.status_code == 404, pad
        assert resp.headers["content-type"].startswith("application/json"), pad
        # Nederlands en zonder het pad (#637); ook zonder geregistreerde foutafhandeling.
        assert resp.json() == {"detail": NIET_GEVONDEN}
        assert "bestaat-niet" not in resp.text
        assert "EDUdata" not in resp.text


def test_spa_route_die_op_api_lijkt_blijft_de_spa(tmp_path):
    # Alleen het segment /api is gereserveerd, niet elk pad dat met die letters begint.
    resp = _client(tmp_path).get("/apidocs")
    assert resp.status_code == 200
    assert "EDUdata" in resp.text


def test_echte_api_route_wint_van_de_catch_all(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    app = FastAPI()

    @app.get("/api/ping")
    async def ping() -> dict:
        return {"pong": True}

    mount_frontend(app, tmp_path)
    resp = LokaleTestClient(app).get("/api/ping")
    assert resp.status_code == 200
    assert resp.json() == {"pong": True}


def test_websocket_onder_api_blijft_bereikbaar(tmp_path):
    # De catch-all is alleen GET over HTTP; /api/chat is een websocket.
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    app = FastAPI()

    @app.websocket("/api/chat")
    async def chat(ws: WebSocket) -> None:
        await ws.accept()
        await ws.send_text("hallo")
        await ws.close()

    mount_frontend(app, tmp_path)
    with LokaleTestClient(app).websocket_connect("/api/chat") as ws:
        assert ws.receive_text() == "hallo"


# ── HEAD (#654) ──────────────────────────────────────────────────────────────


def _app_met_eigen_routes(tmp_path) -> FastAPI:
    """Een app met de SPA en een paar echte routes ervoor, zoals server.create_app ze opbouwt."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    # Het schema onder /api en geen Swagger UI of ReDoc, zoals in server.create_app: /openapi.json en /docs hebben dan
    # geen eigen route.
    app = FastAPI(openapi_url="/api/openapi.json", docs_url=None, redoc_url=None)

    @app.get("/api/ping")
    async def ping() -> dict:
        return {"pong": True}

    @app.post("/api/bewaar")
    async def bewaar() -> dict:
        return {"ok": True}

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    mount_frontend(app, tmp_path)
    return app


@pytest.mark.parametrize("pad", ["/login", "/", "/chat/123", "/apidocs", "/dashboards/landelijk"])
def test_head_op_een_spa_pad_antwoordt_als_get(tmp_path, pad):
    """GET gaf de app-shell, HEAD een JSON-405: de HEAD-respons loog over de inhoud."""
    client = LokaleTestClient(_app_met_eigen_routes(tmp_path))

    get, head = client.get(pad), client.head(pad)

    assert get.status_code == head.status_code == 200
    assert head.headers["content-type"] == get.headers["content-type"]
    assert head.headers["content-type"].startswith("text/html")
    assert head.headers["content-length"] == get.headers["content-length"]
    assert head.headers["cache-control"] == get.headers["cache-control"] == "no-cache"
    assert head.content == b""


@pytest.mark.parametrize("pad, allow", [("/api/ping", "GET"), ("/api/bewaar", "POST"), ("/health", "GET")])
def test_head_op_een_pad_van_een_echte_route_blijft_405(tmp_path, pad, allow):
    # Een pad dat een andere route kent, krijgt geen app-shell: anders zou HEAD /health of
    # HEAD /api/ping met 200 en text/html antwoorden, terwijl GET JSON geeft.
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).head(pad)

    assert resp.status_code == 405
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.headers["allow"] == allow


def test_get_onder_api_blijft_ongewijzigd_naast_head(tmp_path):
    client = LokaleTestClient(_app_met_eigen_routes(tmp_path))

    assert client.get("/api/ping").json() == {"pong": True}
    onbekend = client.get("/api/bestaat-niet")
    assert onbekend.status_code == 404
    assert onbekend.json() == {"detail": NIET_GEVONDEN}


def test_head_komt_niet_in_het_schema(tmp_path):
    paden = _app_met_eigen_routes(tmp_path).openapi()["paths"]

    assert "/{full_path}" not in paden
    assert not [pad for pad, ops in paden.items() if "head" in ops]


# ── Een andere methode dan GET (#1156) ───────────────────────────────────────

_SCHRIJVEND = ["POST", "PUT", "PATCH", "DELETE"]


@pytest.mark.parametrize("methode", _SCHRIJVEND)
@pytest.mark.parametrize("pad", ["/api", "/api/bestaat-niet", "/api/x/y/z", "/bestaat-niet", "/login"])
def test_een_schrijvende_methode_op_een_onbekend_pad_is_een_404_en_geen_405(tmp_path, pad, methode):
    """De catch-alls zijn GET-routes: Starlette zag een bekend pad met een verkeerde methode (405, Allow: GET)."""
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).request(methode, pad)

    assert resp.status_code == 404
    assert "allow" not in resp.headers
    assert resp.json() == {"detail": NIET_GEVONDEN}


@pytest.mark.parametrize("pad", ["/api", "/api/bestaat-niet"])
def test_head_op_een_onbekend_api_pad_is_een_404(tmp_path, pad):
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).head(pad)

    assert resp.status_code == 404
    assert "allow" not in resp.headers


@pytest.mark.parametrize(
    "methode, pad, allow",
    [
        ("POST", "/health", "GET"),
        ("DELETE", "/health", "GET"),
        ("PUT", "/api/ping", "GET"),
        ("DELETE", "/api/ping", "GET"),
        ("PATCH", "/api/bewaar", "POST"),
    ],
)
def test_een_bestaand_pad_met_de_verkeerde_methode_blijft_405(tmp_path, methode, pad, allow):
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).request(methode, pad)

    assert resp.status_code == 405
    assert resp.headers["allow"] == allow


def test_de_echte_app_houdt_de_405_van_een_bestaand_pad_met_een_gebouwde_frontend(tmp_path):
    import server

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    client = LokaleTestClient(server.create_app(frontend_dist=tmp_path))

    assert client.post("/health").status_code == 405
    assert client.delete("/api/config").status_code == 405
    assert client.post("/api/bestaat-niet").status_code == 404


# ── Gereserveerde paden (#1239) ──────────────────────────────────────────────

_GERESERVEERD = ["/docs", "/openapi.json", "/status", "/session", "/user", "/docs/", "/user/123", "/redoc", "/redoc/x"]
# #1371: hier zoeken MCP-clients OAuth- en OIDC-metadata; HTML met 200 gaf hun een parse-fout.
_WELL_KNOWN = [
    "/.well-known",
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
    "/.well-known/oauth-authorization-server",
    "/.well-known/openid-configuration",
    "/.well-known/x",
]
_GERESERVEERD += _WELL_KNOWN


@pytest.mark.parametrize("pad", _GERESERVEERD)
def test_gereserveerd_pad_is_json_404_en_niet_de_spa(tmp_path, pad):
    """#1239: /docs, /status en de rest gaven index.html met 200, zodat een client dacht dat er een API stond."""
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).get(pad)

    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json() == {"detail": NIET_GEVONDEN}
    assert "EDUdata" not in resp.text


@pytest.mark.parametrize("pad", _GERESERVEERD)
def test_head_op_een_gereserveerd_pad_is_een_404_zonder_body(tmp_path, pad):
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).head(pad)

    assert resp.status_code == 404
    assert "allow" not in resp.headers
    assert resp.content == b""


@pytest.mark.parametrize("methode", _SCHRIJVEND)
@pytest.mark.parametrize("pad", ["/status", "/session", "/redoc", "/redoc/x", "/.well-known/x"])
def test_een_schrijvende_methode_op_een_gereserveerd_pad_is_een_404(tmp_path, pad, methode):
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).request(methode, pad)

    assert resp.status_code == 404
    assert "allow" not in resp.headers
    assert resp.json() == {"detail": NIET_GEVONDEN}


@pytest.mark.parametrize(
    "pad", ["/chat", "/dashboards/landelijk", "/statusbalk", "/users", "/documenten", "/.well-knownx"]
)
def test_een_spa_pad_naast_een_gereserveerd_pad_blijft_de_spa(tmp_path, pad):
    # Alleen het segment is gereserveerd, niet elk pad dat met die letters begint.
    resp = LokaleTestClient(_app_met_eigen_routes(tmp_path)).get(pad)

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "EDUdata" in resp.text


def test_een_echte_route_op_een_gereserveerd_pad_wint(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    # FastAPI's eigen schema op /openapi.json en een eigen route op /status, beide vóór de catch-alls.
    app = FastAPI()

    @app.get("/status")
    async def status() -> dict:
        return {"status": "eigen"}

    mount_frontend(app, tmp_path)
    client = LokaleTestClient(app)

    assert client.get("/status").json() == {"status": "eigen"}
    assert client.head("/status").status_code == 405
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/status" in schema.json()["paths"]
    assert client.get("/session").json() == {"detail": NIET_GEVONDEN}


def test_een_echte_route_onder_well_known_wint(tmp_path):
    # #1371: komt er later OAuth-metadata (#1302), dan staat die route vóór mount_frontend en antwoordt zelf.
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/.well-known/oauth-protected-resource")
    async def metadata() -> dict:
        return {"resource": "eigen"}

    mount_frontend(app, tmp_path)
    client = TestClient(app)

    resp = client.get("/.well-known/oauth-protected-resource")
    assert resp.status_code == 200
    assert resp.json() == {"resource": "eigen"}
    assert client.get("/.well-known/openid-configuration").json() == {"detail": NIET_GEVONDEN}


def test_zonder_schema_is_openapi_json_de_json_404(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    mount_frontend(app, tmp_path)
    client = LokaleTestClient(app)

    for pad in ("/openapi.json", "/docs", "/redoc"):
        resp = client.get(pad)
        assert resp.status_code == 404, pad
        assert resp.json() == {"detail": NIET_GEVONDEN}


@pytest.mark.parametrize(
    "pad", ["/docs", "/openapi.json", "/status", "/session", "/user", "/redoc", "/.well-known/oauth-protected-resource"]
)
def test_de_echte_app_geeft_op_een_gereserveerd_pad_de_json_404(tmp_path, pad):
    import server

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EDUdata</title>")
    client = LokaleTestClient(server.create_app(api_docs=False, frontend_dist=tmp_path))

    resp = client.get(pad)
    assert resp.status_code == 404
    assert resp.json() == {"detail": NIET_GEVONDEN}
    assert client.get("/chat").status_code == 200
