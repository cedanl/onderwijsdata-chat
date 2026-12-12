"""Welke bronnen nu niet live zijn (#1057): de probe, de herpoging, de lijst en het eindpunt."""

import asyncio

import httpx
import pytest

import server
from core import bronstatus
from tests.lokaal import LokaleTestClient


@pytest.fixture(autouse=True)
def schone_stand(monkeypatch):
    """Elke test begint zonder stand en zonder wachttijd tussen twee pogingen."""
    monkeypatch.setattr(bronstatus, "_stand", {})
    monkeypatch.setattr(bronstatus, "HERPOGING_PAUZE_S", 0)


def _client(antwoorden):
    """Een httpx-client die per host het antwoord geeft dat `antwoorden` noemt: een statuscode of een uitzondering."""
    teller = {}

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        teller[host] = teller.get(host, 0) + 1
        antwoord = antwoorden.get(host, 200)
        if isinstance(antwoord, list):  # per poging een ander antwoord
            antwoord = antwoord[min(teller[host], len(antwoord)) - 1]
        if isinstance(antwoord, Exception):
            raise antwoord
        return httpx.Response(antwoord)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), teller


def _controleer(antwoorden):
    client, teller = _client(antwoorden)

    async def loop():
        async with client:
            await bronstatus.controleer(client)

    asyncio.run(loop())
    return teller


DUO = "onderwijsdata.duo.nl"


def test_zonder_controle_is_er_niets_te_melden():
    assert bronstatus.niet_live() == []


def test_alle_bronnen_live_geeft_een_lege_lijst():
    _controleer({})
    assert bronstatus.niet_live() == []


def test_een_bron_die_een_serverfout_geeft_staat_in_de_lijst():
    _controleer({DUO: 503})
    lijst = bronstatus.niet_live()
    assert [b["bron"] for b in lijst] == ["duo"]
    assert lijst[0]["naam"] == "DUO"
    assert "DUO" in lijst[0]["tekst"]


def test_een_verwijderde_api_telt_niet_als_live():
    """RIO v2 gaf op 19-10 HTTP 410 op elke aanroep: bereikbaar, maar niet live."""
    _controleer({"lod.onderwijsregistratie.nl": 410})
    assert [b["bron"] for b in bronstatus.niet_live()] == ["rio"]


def test_een_time_out_of_verbindingsfout_telt_niet_als_live():
    _controleer({DUO: httpx.ConnectTimeout("te traag"), "opendata.cbs.nl": httpx.ConnectError("geen route")})
    assert sorted(b["bron"] for b in bronstatus.niet_live()) == ["cbs", "duo"]


def test_een_enkele_mislukking_telt_niet_dankzij_de_herpoging():
    teller = _controleer({DUO: [503, 200]})
    assert bronstatus.niet_live() == []
    assert teller[DUO] == 2


def test_pas_na_twee_mislukte_pogingen_achter_elkaar_niet_live():
    teller = _controleer({DUO: 503})
    assert teller[DUO] == 2
    assert [b["bron"] for b in bronstatus.niet_live()] == ["duo"]


def test_een_live_bron_wordt_één_keer_gevraagd():
    teller = _controleer({})
    assert set(teller.values()) == {1}


def test_een_bron_die_terug_is_verdwijnt_uit_de_lijst():
    _controleer({DUO: 503})
    assert bronstatus.niet_live()
    _controleer({})
    assert bronstatus.niet_live() == []


def test_laatst_live_blijft_staan_zolang_de_bron_uitvalt():
    _controleer({})
    _controleer({DUO: 503})
    eerste = bronstatus.niet_live()[0]["laatst_live"]
    _controleer({DUO: 503})
    assert eerste is not None
    assert bronstatus.niet_live()[0]["laatst_live"] == eerste


def test_een_bron_die_nooit_live_was_heeft_geen_laatst_live():
    _controleer({DUO: 503})
    assert bronstatus.niet_live()[0]["laatst_live"] is None


def test_het_antwoord_heeft_alleen_de_bekende_velden():
    """Geen URL, geen foutklasse, geen interne key (#1053)."""
    _controleer({DUO: httpx.ConnectError("[Errno 111] Connection refused naar https://intern.example/x")})
    (melding,) = bronstatus.niet_live()
    assert set(melding) == {"bron", "naam", "tekst", "laatst_live"}
    tekst = " ".join(str(v) for v in melding.values())
    assert "ConnectError" not in tekst
    assert "http" not in tekst
    assert "Errno" not in tekst


def test_een_probe_wacht_niet_langer_dan_de_time_out():
    assert 0 < bronstatus.TIMEOUT_S <= 10


def test_de_probes_gebruiken_de_basis_url_van_de_bronpakketten():
    from onderwijsbronnen.cbs.client import BASE_API
    from onderwijsbronnen.duo import CKAN_BASE

    urls = {b.naam: b.url for b in bronstatus.BRONNEN}
    assert urls["cbs"].startswith(BASE_API)
    assert urls["duo"].startswith(CKAN_BASE)


def test_de_bewaking_staat_uit_met_interval_nul():
    async def loop():
        async with bronstatus.bewaking(0) as taak:
            return taak

    assert asyncio.run(loop()) is None


def test_de_bewaking_draait_een_ronde_en_stopt_bij_het_afsluiten(monkeypatch):
    rondes = []

    async def controleer(client):
        rondes.append(client)

    monkeypatch.setattr(bronstatus, "controleer", controleer)

    async def loop():
        async with bronstatus.bewaking(3600) as taak:
            assert taak is not None
            await asyncio.sleep(0.05)
            assert not taak.done()
        return taak

    taak = asyncio.run(loop())
    assert len(rondes) == 1
    assert taak is not None
    assert taak.done()


def test_een_fout_in_een_ronde_stopt_de_bewaking_niet(monkeypatch):
    """Wacht op de tweede ronde, niet op de klok (#1195); de time-out is alleen een vangnet tegen hangen."""
    rondes = []

    async def loop():
        tweede = asyncio.Event()

        async def controleer(client):
            rondes.append(1)
            if len(rondes) >= 2:
                tweede.set()
            if len(rondes) == 1:
                raise RuntimeError("onverwacht")

        monkeypatch.setattr(bronstatus, "controleer", controleer)
        async with bronstatus.bewaking(0.01):
            await asyncio.wait_for(tweede.wait(), timeout=5)

    asyncio.run(loop())
    assert len(rondes) >= 2


def test_het_eindpunt_geeft_een_lege_lijst_als_alles_live_is():
    resp = LokaleTestClient(server.app).get("/api/bronstatus")
    assert resp.status_code == 200
    assert resp.json() == {"niet_live": []}


def test_het_eindpunt_noemt_een_bron_die_niet_live_is():
    _controleer({DUO: 503})
    resp = LokaleTestClient(server.app).get("/api/bronstatus")
    (melding,) = resp.json()["niet_live"]
    assert melding["bron"] == "duo"
    assert resp.headers["Cache-Control"] == "no-store"


def test_het_eindpunt_vraagt_geen_inlog():
    """De lijst bevat alleen of een openbare bron antwoordt; ook het loginscherm mag hem lezen."""
    resp = LokaleTestClient(server.app).get("/api/bronstatus")
    assert resp.status_code != 401


# ── een trage bron (#1668) en de nieuwe bronnen ROA en Studiekeuzedatabase (#1669) ──────────────────────────────


UWV = "data.overheid.nl"
ROA = "dataverse.nl"
SKDB = "api.skdb.nl"


def _vertraagde_client(vertraging_s: dict[str, float], gezien: list | None = None):
    """Een httpx-client waarvan de bron per host `vertraging_s` seconden 'nodig heeft', zonder echte wachttijd.

    De handler leest de lees-time-out die httpx bij het verzoek meegeeft: is de gemockte vertraging langer, dan komt er
    een ReadTimeout, zoals bij een echte bron die te traag is; anders een 200."""

    def handler(request: httpx.Request) -> httpx.Response:
        if gezien is not None:
            gezien.append(request)
        vertraging = vertraging_s.get(request.url.host, 0.0)
        if vertraging > request.extensions["timeout"]["read"]:
            raise httpx.ReadTimeout("te traag", request=request)
        return httpx.Response(200)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=bronstatus.TIMEOUT_S)


def _controleer_vertraagd(vertraging_s, gezien=None):
    async def loop():
        async with _vertraagde_client(vertraging_s, gezien) as client:
            await bronstatus.controleer(client)

    asyncio.run(loop())


def test_een_bron_die_na_6_seconden_antwoordt_is_live():
    """Op 11-12 gaf data.overheid.nl 200 in 5-9 s en stond UWV als niet bereikbaar, terwijl de tool 15 s wacht (#1668)."""
    _controleer_vertraagd({UWV: 6.0})
    assert bronstatus.niet_live() == []
    assert bronstatus.live("uwv") is True


def test_de_probe_wacht_minstens_zo_lang_als_de_tool_van_de_bron():
    from onderwijsbronnen import duo, uwv
    from onderwijsbronnen.cbs import client as cbs
    from onderwijsbronnen.rio import client as rio

    tijd = {b.naam: b.timeout_s for b in bronstatus.BRONNEN}
    assert tijd["uwv"] >= uwv.CKAN_TIMEOUT_S == 15
    assert tijd["duo"] >= duo.CKAN_TIMEOUT_S
    assert tijd["cbs"] >= cbs.TIMEOUT_S
    assert tijd["rio"] >= rio.TIMEOUT_S


def test_een_ronde_duurt_korter_dan_het_interval():
    """Twee pogingen met de langste time-out en de pauze ertussen passen in het standaardinterval van 120 s."""
    langste = max(b.timeout_s for b in bronstatus.BRONNEN)
    assert 2 * langste + bronstatus.HERPOGING_PAUZE_S < 120


def test_een_bron_die_langer_dan_haar_time_out_nodig_heeft_is_niet_bereikbaar():
    _controleer_vertraagd({UWV: 40.0})
    (melding,) = bronstatus.niet_live()
    assert melding["bron"] == "uwv"
    assert "niet bereikbaar" in melding["tekst"]


def test_roa_wordt_bewaakt_via_de_api_van_dataversenl():
    from onderwijsbronnen.roa import DATAVERSE_BASE

    (roa,) = [b for b in bronstatus.BRONNEN if b.naam == "roa"]
    assert roa.url.startswith(DATAVERSE_BASE)
    _controleer({ROA: 503})
    (melding,) = bronstatus.niet_live()
    assert (melding["bron"], melding["naam"]) == ("roa", "ROA")
    assert bronstatus.live("roa") is False


def test_zonder_sleutel_wordt_de_studiekeuzedatabase_niet_geprobeerd(monkeypatch):
    from core import config

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", None)
    teller = _controleer({SKDB: 503})
    assert SKDB not in teller
    assert bronstatus.live("skdb") is None
    assert bronstatus.niet_live() == []


def test_met_sleutel_wordt_de_studiekeuzedatabase_met_bearer_geprobeerd(monkeypatch):
    from onderwijsbronnen.skdb.export import API

    from core import config

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "geheime-proefsleutel")
    gezien: list[httpx.Request] = []
    _controleer_vertraagd({}, gezien)
    (verzoek,) = [r for r in gezien if r.url.host == SKDB]
    assert str(verzoek.url).startswith(API)
    assert "geheime-proefsleutel" not in str(verzoek.url)
    assert verzoek.headers["Authorization"] == "Bearer geheime-proefsleutel"
    assert bronstatus.live("skdb") is True
    # de sleutel gaat alleen naar de Studiekeuzedatabase
    assert all("Authorization" not in r.headers for r in gezien if r.url.host != SKDB)


def test_een_uitgevallen_studiekeuzedatabase_meldt_naam_en_tekst_zonder_sleutel(monkeypatch, caplog):
    from core import config

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "geheime-proefsleutel")
    caplog.set_level("DEBUG")
    _controleer({SKDB: httpx.ConnectError("geen route naar https://api.skdb.nl/v1")})
    (melding,) = bronstatus.niet_live()
    assert set(melding) == {"bron", "naam", "tekst", "laatst_live"}
    assert melding["bron"] == "skdb"
    assert "Studiekeuzedatabase" in melding["naam"]
    assert "niet bereikbaar" in melding["tekst"]
    tekst = " ".join(str(v) for v in melding.values())
    assert "geheime-proefsleutel" not in tekst
    assert "http" not in tekst
    assert "geheime-proefsleutel" not in caplog.text


def test_zonder_sleutel_vervalt_een_eerdere_stand_van_de_studiekeuzedatabase(monkeypatch):
    from core import config

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "geheime-proefsleutel")
    _controleer({SKDB: 503})
    assert bronstatus.live("skdb") is False
    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", None)
    _controleer({})
    assert bronstatus.live("skdb") is None
    assert bronstatus.niet_live() == []


def test_bronactualiteit_noemt_roa_en_skdb_bereikbaar_of_niet_bereikbaar(monkeypatch):
    from core import config

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", "geheime-proefsleutel")
    _controleer({ROA: 503})
    bronnen = {b["bron"]: b for b in LokaleTestClient(server.app).get("/api/bronactualiteit").json()["bronnen"]}
    assert bronnen["roa"]["bereikbaar"] == "niet bereikbaar"
    assert bronnen["skdb"]["bereikbaar"] == "bereikbaar"


def test_het_eindpunt_noemt_een_uitgevallen_roa_zonder_url():
    _controleer({ROA: httpx.ConnectError("geen route naar https://dataverse.nl/api")})
    (melding,) = LokaleTestClient(server.app).get("/api/bronstatus").json()["niet_live"]
    assert (melding["bron"], melding["naam"]) == ("roa", "ROA")
    assert "http" not in melding["tekst"]
