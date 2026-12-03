"""Eén productnaam buiten de UI (#1132, besluit #1183): /info, OpenAPI, MCP-serverInfo, manifest en CITATION.cff.

De naam stond op vijf plekken anders (openEDUdata+, EDUdata, Onderwijsdata Chat, onderwijscatalogus, EDUdata+). Elke
plek leest nu `core.productnaam.PRODUCTNAAM`, of wordt hier ertegen getoetst: een plek met een andere naam faalt.
"""

import json
import re
from pathlib import Path

import anyio
from mcp.client.session import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from core.productnaam import PRODUCTNAAM, PRODUCTNAAM_KORT
from tests.lokaal import LokaleTestClient

ROOT = Path(__file__).resolve().parent.parent


def _citation_titel() -> str:
    regel = re.search(r"^title:\s*(.+)$", (ROOT / "CITATION.cff").read_text(), re.MULTILINE)
    assert regel, "CITATION.cff heeft geen title"
    return regel[1].strip().strip("\"'")


def test_de_naam_is_het_besluit_van_1183():
    assert PRODUCTNAAM == "openEDUdata+"


def test_citation_cff_heeft_dezelfde_titel():
    assert _citation_titel() == PRODUCTNAAM


def test_info_en_openapi_noemen_de_productnaam(tmp_path):
    from server import create_app

    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "assets").mkdir()
    app = create_app(api_docs=True, frontend_dist=tmp_path)
    assert app.title == PRODUCTNAAM
    assert app.openapi()["info"]["title"] == PRODUCTNAAM
    assert LokaleTestClient(app).get("/info").json()["name"] == PRODUCTNAAM


def test_mcp_server_heeft_de_productnaam_als_titel_en_houdt_zijn_id():
    """De technische id blijft `onderwijscatalogus` (clientconfigs en de resource-URI's), de titel is de productnaam."""
    import mcp_server

    async def draai():
        server = mcp_server.maak_server()
        async with (
            create_client_server_memory_streams() as (client_streams, server_streams),
            anyio.create_task_group() as groep,
        ):
            groep.start_soon(server.run, *server_streams, server.create_initialization_options())
            async with ClientSession(*client_streams) as sessie:
                init = await sessie.initialize()
            groep.cancel_scope.cancel()
        return init

    init = anyio.run(draai)
    assert init.server_info.title == PRODUCTNAAM
    assert init.server_info.name == "onderwijscatalogus"


def test_manifest_en_index_html_volgen_de_naam():
    manifest = json.loads((ROOT / "frontend" / "public" / "manifest.webmanifest").read_text())
    assert manifest["name"] == PRODUCTNAAM
    # De korte naam is een bewuste inkorting (docs/product/over.md): zonder "open", zodat een launcher hem niet afkapt.
    assert manifest["short_name"] == PRODUCTNAAM_KORT
    assert PRODUCTNAAM.endswith(PRODUCTNAAM_KORT)
    html = (ROOT / "frontend" / "index.html").read_text()
    assert f'<meta name="apple-mobile-web-app-title" content="{PRODUCTNAAM_KORT}" />' in html
    assert f"<title>{PRODUCTNAAM}</title>" in html


def test_de_frontend_heeft_dezelfde_constante():
    """De frontend heeft zijn eigen constante (constants.js); ook die mag niet uit de pas lopen."""
    bron = (ROOT / "frontend" / "src" / "constants.js").read_text()
    regel = re.search(r"^export const PRODUCTNAAM = '([^']+)'", bron, re.MULTILINE)
    assert regel, "constants.js heeft geen PRODUCTNAAM"
    assert regel[1] == PRODUCTNAAM
