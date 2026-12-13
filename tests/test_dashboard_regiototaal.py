"""Het regiototaal van Mijn instelling telt elke instelling van het type in de trede (#1339).

"Regiototaal"/"Landelijk totaal" en de noemer van "Marktaandeel over tijd" waren de som van de eigen instelling en de
peers na de omvangsdrempel (#1008): "landelijk" week dan af van het Landelijk dashboard (HU 2025: 410.149 tegenover
439.710). Nu telt het totaal elke andere instelling van hetzelfde type in de trede, ook onder de drempel en zonder
gegevens; de drempel geldt alleen voor de vergelijking (gemiddelde, peers, `n_instellingen`, label).

De verwachting staat los van data/dashboards/: uit het Landelijk dashboard, met pandas uit de bevroren DUO-bestanden
(`duo_fixtures`), of uit een verzonnen register met verzonnen reeksen.
"""

import math

import pandas as pd
import pytest

from data.dashboards import benchmark, duo_bronnen, lading, vergelijkingsgroep
from data.dashboards import regio as regio_dashboard
from tests.lokaal import LokaleTestClient

_met_duo = pytest.mark.usefixtures("duo_fixtures", "arbeidsmarkt_fixtures")


def _jaren(reeks: dict) -> dict[int, int]:
    """Een reeks uit de JSON van een eindpunt: de jaren zijn daar tekst."""
    return {int(j): v for j, v in reeks.items()}


@pytest.fixture
def client(dashboards_aan, monkeypatch):
    import server
    from core import auth

    monkeypatch.setattr(auth, "AUTH_ENABLED", False)
    return LokaleTestClient(server.app)


# ─── Landelijke trede: het totaal is dat van het Landelijk dashboard ─────────


@_met_duo
@pytest.mark.parametrize(
    "instelling",
    [
        # HU vergelijkt landelijk; Codarts (966) valt onder de omvangsdrempel van 10% van 35.064 (#1008).
        "Hogeschool Utrecht",
        # Geen andere universiteit in Midden-Utrecht of de provincie Utrecht: terugval op landelijk, zoals de
        # Hanzehogeschool, die in Groningen geen andere hogeschool heeft.
        "Universiteit Utrecht",
    ],
)
def test_het_landelijk_totaal_is_de_som_van_het_landelijk_dashboard(client, instelling):
    regio = client.get("/api/dashboard/regio", params={"instelling": instelling}).json()
    nationaal = client.get("/api/dashboard/nationaal", params={"instelling": instelling}).json()
    bm = regio["benchmark"]
    jaar = regio["laatste_jaar"]
    alle = nationaal["alle_instellingen"]

    assert bm["regio_type"] == "nationaal"
    assert nationaal["laatste_jaar"] == jaar
    assert _jaren(bm["totaal_regio"])[jaar] == sum(i["ingeschrevenen"] for i in alle)
    assert _jaren(bm["n_totaal_regio"])[jaar] == len(alle) - 1
    assert set(bm["n_totaal_regio"]) == set(bm["totaal_regio"])
    # De lege cellen achter het totaal zijn die van de ranking: elke instelling in het totaal, de eigen inbegrepen.
    lege = sum(i.get("onderdrukt", 0) for i in alle)
    assert _jaren(bm.get("onderdrukt", {}).get("totaal_regio", {})).get(jaar, 0) == lege
    # De vergelijkingsgroep blijft die na de omvangsdrempel.
    assert bm["n_instellingen"] == len(bm["peers"]["ingeschrevenen"]) == 3


@_met_duo
def test_een_instelling_onder_de_omvangsdrempel_telt_mee_in_het_totaal_niet_in_de_vergelijking():
    regio = regio_dashboard.load_dashboard_regio("Hogeschool Utrecht")
    bm = regio["benchmark"]
    jaar = regio["laatste_jaar"]
    codarts = "Codarts, Hogeschool voor de Kunsten"

    assert codarts not in bm["peers"]["ingeschrevenen"]
    assert bm["label"] == "Landelijk, 3 andere hogescholen — te weinig hogescholen in provincie Utrecht (1 andere)"
    assert bm["populatie"] == "hogescholen in heel Nederland"
    peers = sum(reeks[jaar] for reeks in bm["peers"]["ingeschrevenen"].values())
    assert bm["totaal_regio"][jaar] - regio["ingeschrevenen"][jaar] - peers == 966  # Codarts (#1008)
    assert bm["n_totaal_regio"][jaar] == 4
    assert bm["n_per_jaar"]["ingeschrevenen"][jaar] == bm["n_instellingen"] == 3


# ─── Een regionale trede met instellingen onder de drempel ───────────────────


def _adres(provincie: str, amr: str) -> dict:
    return {"provincie": provincie, "arbeidsmarktregio": amr, "plaatsnaam": None, "bevoegd_gezag": None}


_REGISTER = (
    # naam, code, type, provincie, arbeidsmarktregio, omvang in het laatste jaar
    ("Eigen", "E0", "hbo", "Utrecht", "Midden-Utrecht", 1000),
    ("Groot 1", "G1", "hbo", "Utrecht", "Midden-Utrecht", 800),
    ("Groot 2", "G2", "hbo", "Utrecht", "Midden-Utrecht", 600),
    ("Groot 3", "G3", "hbo", "Utrecht", "Midden-Utrecht", 400),
    ("Klein", "K1", "hbo", "Utrecht", "Midden-Utrecht", 50),  # onder 10%
    ("Leeg", "L0", "hbo", "Utrecht", "Midden-Utrecht", 0),  # onder 10% en zonder gegevens
    ("Elders", "X1", "hbo", "Utrecht", "Eemland", 900),  # zelfde provincie, andere arbeidsmarktregio
    ("Universiteit", "U1", "wo", "Utrecht", "Midden-Utrecht", 5000),  # ander type
)


@pytest.fixture
def register(monkeypatch):
    registry = [{"naam": i[0], "instellingscode": i[1], "type": i[2]} for i in _REGISTER]
    adres = {i[1]: _adres(i[3], i[4]) for i in _REGISTER}
    omvang = {i[1]: i[5] for i in _REGISTER}
    monkeypatch.setattr(lading, "get_all_instellingen", lambda: registry)
    monkeypatch.setattr(lading, "get_adres_lookup", lambda: adres)
    monkeypatch.setattr(benchmark, "omvang_per_code", lambda _onderwijs_type: omvang)


_NAN = float("nan")
# {code: {jaar: [ingeschrevenen per rij]}}; een NaN is een onderdrukte cel. Eigen staat er niet in: die reeks komt
# los binnen, zoals op het dashboard.
_INGESCHREVENEN = {
    "G1": {2024: [790], 2025: [800]},
    "G2": {2024: [600], 2025: [590, 10]},
    "G3": {2024: [400], 2025: [400]},
    "K1": {2024: [45, _NAN], 2025: [50]},
    "L0": {2024: [0], 2025: [0, _NAN]},
    "X1": {2024: [900], 2025: [900]},
    "U1": {2024: [5000], 2025: [5000]},
}


def _df(jaar_col: str, kolom: str) -> pd.DataFrame:
    namen = {i[1]: i[0] for i in _REGISTER}
    return pd.DataFrame(
        [
            {"CODE": code, "NAAM": namen[code], jaar_col: jaar, kolom: v, "ONDERDEEL": "x"}
            for code, reeks in _INGESCHREVENEN.items()
            for jaar, waarden in reeks.items()
            for v in waarden
        ]
    )


def _dfs(zonder: frozenset[str] = frozenset()) -> tuple[pd.DataFrame, ...]:
    """Ingeschrevenen, eerstejaars en gediplomeerden met dezelfde getallen, zonder de codes in `zonder`."""
    return tuple(
        df[~df["CODE"].isin(zonder)]
        for df in (
            _df("STUDIEJAAR", "AANTAL_INGESCHREVENEN"),
            _df("STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
            _df("DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
        )
    )


def _context() -> benchmark.RegioContext:
    ctx = benchmark.build_regio_context("Eigen", "ho")
    assert ctx is not None
    return ctx


def test_het_regiototaal_telt_ook_de_instellingen_onder_de_drempel(register):
    ctx = _context()
    assert (ctx.regio_type, ctx.peer_codes) == ("arbeidsmarktregio", {"G1", "G2", "G3"})

    bm = benchmark.ho_regio_benchmark(ctx, *_dfs(), "CODE", "NAAM", {2024: 990, 2025: 1000}, {2025: 2})

    # Eigen + G1-3 + Klein + Leeg; niet Elders (andere regio) en niet de universiteit (ander type).
    assert bm["totaal_regio"] == {2024: 990 + 790 + 600 + 400 + 45 + 0, 2025: 1000 + 800 + 600 + 400 + 50 + 0}
    assert bm["n_totaal_regio"] == {2024: 5, 2025: 5}
    # De lege cellen van elke instelling in het totaal: Klein in 2024, Leeg en de eigen twee in 2025.
    assert bm["onderdrukt"]["totaal_regio"] == {2024: 1, 2025: 3}
    # De vergelijking blijft na de drempel.
    assert bm["n_instellingen"] == 3
    assert bm["n_per_jaar"]["ingeschrevenen"] == {2024: 3, 2025: 3}
    assert set(bm["peers"]["ingeschrevenen"]) == {"Groot 1", "Groot 2", "Groot 3"}
    assert bm["label"] == "Arbeidsmarktregio Midden-Utrecht, 3 andere hogescholen"
    assert bm["populatie"] == "hogescholen in arbeidsmarktregio Midden-Utrecht"
    assert "geen_gegevens" not in bm


def test_een_jaar_zonder_lege_cellen_staat_niet_in_onderdrukt(register):
    ctx = _context()

    bm = benchmark.ho_regio_benchmark(ctx, *_dfs(zonder=frozenset({"K1", "L0"})), "CODE", "NAAM", {2025: 1000})

    assert bm["totaal_regio"] == {2025: 1000 + 800 + 600 + 400}
    assert bm["n_totaal_regio"] == {2025: 3}
    assert "totaal_regio" not in bm.get("onderdrukt", {})


def test_de_eigen_groep_van_de_chat_telt_over_de_gekozen_instellingen(register):
    # Een context zonder regiocodes (de groep die de gebruiker koos, #1267) houdt haar totaal over die groep.
    eigen, _ = vergelijkingsgroep._eigen_context(_context(), "ho", ["Groot 1", "Klein"])

    bm = benchmark.ho_regio_benchmark(eigen, *_dfs(), "CODE", "NAAM", {2025: 1000})

    assert bm["totaal_regio"] == {2025: 1000 + 800 + 50}
    assert bm["n_totaal_regio"] == {2025: 2}


# ─── mbo: elke instelling over al haar codes (#923) ──────────────────────────


@_met_duo
def test_het_mbo_regiototaal_telt_elke_mbo_instelling_van_de_provincie():
    # Curio vergelijkt in Noord-Brabant; BBO de Schalm (0 ingeschrevenen in 2025, onderdrukte cellen) valt onder de
    # omvangsdrempel en heeft geen gegevens, maar telt mee in het totaal, met zijn lege cellen.
    from data.instellingen import get_all

    regio = regio_dashboard.load_dashboard_regio("Curio")
    bm = regio["benchmark"]
    assert (bm["regio_type"], bm["regio_naam"]) == ("provincie", "Noord-Brabant")
    assert "BBO de Schalm" not in bm["peers"]["ingeschrevenen"]
    assert bm["n_instellingen"] == 6

    adres = lading.get_adres_lookup()
    codes = {
        i["instellingscode"]
        for i in get_all()
        if i["type"] == "mbo" and adres.get(i["instellingscode"], {}).get("provincie") == "Noord-Brabant"
    }
    mbo = duo_bronnen.load_mbo_studenten()
    namen = set(mbo.loc[mbo["INSTELLINGSCODE"].astype(str).isin(codes), "INSTELLINGSNAAM"])
    assert "BBO de Schalm" in namen
    # Al hun codes, ook de tweede code van Curio (25LX), die niet in het register staat.
    rijen = mbo[mbo["INSTELLINGSNAAM"].isin(namen)]
    kolommen = ["BBL", "BOLVT", "BOLDT", "EX"]
    totaal, n, leeg = {}, {}, {}
    for jaar, groep in rijen.groupby("JAAR"):
        per_naam = groep.groupby("INSTELLINGSNAAM")[kolommen].sum(min_count=1).sum(axis=1, min_count=1)
        if per_naam.notna().any() and "Curio" in per_naam.dropna().index:
            totaal[int(jaar)] = int(per_naam.sum())
            n[int(jaar)] = int(per_naam.notna().sum()) - 1
            if lege := int(groep[kolommen].isna().sum().sum()):
                leeg[int(jaar)] = lege

    assert bm["totaal_regio"] == totaal
    assert bm["totaal_regio"][2025] == 72104  # Curio 15.288 plus de zes peers; BBO de Schalm heeft 0
    assert bm["n_totaal_regio"] == n
    assert bm["n_totaal_regio"][2025] == 7
    assert bm.get("onderdrukt", {}).get("totaal_regio", {}) == leeg
    assert all(not math.isnan(v) for v in bm["totaal_regio"].values())
