"""De mbo-reeksen per instelling en de peers achter een regiogemiddelde (#923, #924, #925).

- #923: een mbo-instelling kan meer instellingscodes hebben (Curio: 21CY en 25LX). Eerstejaars, peers en rendement
  tellen over al haar codes, zoals de ingeschrevenen al deden.
- #924: de eerstejaars lopen even ver als wat DUO publiceert; een nieuw bestand bij CKAN valt op in de bron-ping.
- #925: een peer met alleen 0 of ontbrekende waarden telt niet mee in het gemiddelde en in `n_per_jaar`, maar staat
  wel in de payload, onder `geen_gegevens`.

De verwachte getallen zijn met pandas nagerekend uit de bevroren DUO-fixtures (#766), los van data/dashboards/; de
getallen van Curio en BBO de Schalm staan ook in de dashboardaudit van 04-11-2026 (V-02, V-05, bijlage D).
"""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest

from core.sentinels import mask_sentinels
from data.dashboards import benchmark, duo_bronnen
from data.dashboards import regio as regio_dashboard
from data.dashboards import rendement as rendement_dashboard

# UWV en ROA uit fixtures (#915): het regiodashboard haalt ze anders live op.
pytestmark = pytest.mark.usefixtures("arbeidsmarkt_fixtures")

_CURIO = "Curio"
_SCHALM = "BBO de Schalm"
_TER_AA = "Ter AA"  # Noord-Brabant, met Curio als peer


def _duo(dataset_id: str, resource: int = 0) -> pd.DataFrame:
    from onderwijsbronnen import duo

    return mask_sentinels(duo.load(dataset_id, resource))[0]


def _instroom() -> pd.DataFrame:
    df = pd.concat([_duo("instromende-mbo-studenten", i) for i in duo_bronnen._INSTROMENDE_MBO_HISTORISCH])
    return df[df["INSTROOM MBO"] == "J"]


def _codes(naam: str) -> set[str]:
    mbo = _duo("mbo-studenten-per-instelling")
    return set(mbo.loc[mbo["INSTELLINGSNAAM"] == naam, "INSTELLINGSCODE"].astype(str))


def _eerstejaars(naam: str) -> tuple[dict[int, int], dict[int, int]]:
    """({jaar: som}, {jaar: onderdrukte cellen}) over alle codes van de instelling."""
    rijen = _instroom()[_instroom()["INSTELLINGSCODE"].astype(str).isin(_codes(naam))]
    som = rijen.groupby("JAAR")["AANTAL"].sum(min_count=1).dropna()
    leeg = rijen.groupby("JAAR")["AANTAL"].apply(lambda s: int(s.isna().sum()))
    return {int(j): int(v) for j, v in som.items()}, {int(j): int(v) for j, v in leeg.items() if v}


# ─── #923: alle instellingscodes van een instelling ──────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("duo_fixtures")
def test_curio_telt_de_eerstejaars_van_beide_instellingscodes():
    result = regio_dashboard.load_dashboard_regio(_CURIO)

    assert _codes(_CURIO) == {"21CY", "25LX"}
    # Audit V-02: 244 (21CY) + 4.696 (25LX) als ondergrens; eerder alleen de 244 van 21CY.
    assert result["eerstejaars"][2024] == 244 + 4696 == 4940
    assert result["onderdrukt"]["eerstejaars"][2024] == 37 + 213
    assert (result["eerstejaars"], result["onderdrukt"]["eerstejaars"]) == _eerstejaars(_CURIO)


@pytest.mark.usefixtures("duo_fixtures")
def test_elke_mbo_instelling_telt_de_eerstejaars_van_al_haar_codes():
    mbo = _duo("mbo-studenten-per-instelling")
    met_instroom = set(_instroom()["INSTELLINGSCODE"].astype(str))
    namen = sorted(set(mbo.loc[mbo["INSTELLINGSCODE"].astype(str).isin(met_instroom), "INSTELLINGSNAAM"]))
    assert _CURIO in namen and len(namen) >= 4

    for naam in namen:
        som, leeg = _eerstejaars(naam)
        regio = regio_dashboard.load_dashboard_regio(naam)
        assert regio.get("eerstejaars", {}) == som, naam
        if som:  # zonder één waarde geen reeks, en dus ook geen lege cellen erbij (BBO de Schalm)
            assert regio.get("onderdrukt", {}).get("eerstejaars", {}) == leeg, naam
        rendement = rendement_dashboard.load_dashboard_rendement(naam)
        assert {c["instroom_jaar"]: c["instroom"] for c in rendement["pseudo_cohorten"]} == som, naam


@pytest.mark.usefixtures("duo_fixtures")
def test_een_peer_met_twee_codes_telt_als_een_peer_met_beide_codes():
    curio = regio_dashboard.load_dashboard_regio(_CURIO)
    bm = regio_dashboard.load_dashboard_regio(_TER_AA)["benchmark"]

    assert bm["peers"]["ingeschrevenen"][_CURIO] == curio["ingeschrevenen"]  # 15.288 in 2025, niet 901 van 21CY
    assert curio["ingeschrevenen"][2025] == 15288
    assert bm["peers"]["eerstejaars"][_CURIO] == curio["eerstejaars"]
    assert bm["peers"]["gediplomeerden"][_CURIO] == curio["gediplomeerden"]
    # Eerstejaars in de fixtures: Curio en SiNTLUCAS; BBO de Schalm heeft er geen.
    assert bm["n_per_jaar"]["eerstejaars"][2024] == 2
    assert bm["eerstejaars"][2024] == (4940 + 680) / 2

    rendement = rendement_dashboard.load_dashboard_rendement(_TER_AA)
    assert (
        rendement["peers_rendement"][_CURIO]
        == rendement_dashboard.load_dashboard_rendement(_CURIO)["rendement_per_jaar"]
    )


@pytest.mark.usefixtures("duo_fixtures")
def test_de_eigen_tweede_code_is_geen_peer():
    bm = regio_dashboard.load_dashboard_regio(_CURIO)["benchmark"]

    for sleutel, peers in bm["peers"].items():
        assert _CURIO not in peers, sleutel


# ─── #924: de eerstejaars lopen tot het laatste jaar dat DUO publiceert ──────────────────────────────────────────────


@pytest.mark.usefixtures("duo_fixtures")
def test_de_eerstejaars_lopen_even_ver_als_de_ingeschrevenen():
    result = regio_dashboard.load_dashboard_regio(_CURIO)
    bm = result["benchmark"]

    assert max(result["eerstejaars"]) == max(result["ingeschrevenen"]) == 2025
    assert max(bm["n_per_jaar"]["eerstejaars"]) == max(bm["n_per_jaar"]["ingeschrevenen"]) == 2025


def _ckan(*jaren: int) -> list[dict]:
    """De resourcelijst van instromende-mbo-studenten zoals CKAN hem geeft: per jaar hoofdgroep, dan soorten instroom."""
    namen = []
    for jaar in jaren:
        namen.append(f"{jaar} nieuw-instromende-studenten-per-instelling-hoofdgroep-leerweg-beroepsopleiding-niveau")
        namen.append(f"{jaar} nieuw-instromende-studenten-per-instelling-niveau-leerweg-met-soorten-instroom")
    return [{"naam": n} for n in namen]


def test_de_vaste_lijst_klopt_met_wat_ckan_nu_publiceert():
    with patch.object(duo_bronnen.duo, "resources", return_value=_ckan(2021, 2022, 2023, 2024, 2025)) as resources:
        assert duo_bronnen.instromende_mbo_afwijkingen() == []
    resources.assert_called_once_with("instromende-mbo-studenten")


def test_een_nieuw_jaar_bij_ckan_is_een_afwijking():
    with patch.object(duo_bronnen.duo, "resources", return_value=_ckan(2021, 2022, 2023, 2024, 2025, 2026)):
        afwijkingen = duo_bronnen.instromende_mbo_afwijkingen()

    soorten, hoofdgroep = afwijkingen
    assert "11" in soorten and "2026" in soorten
    assert "bestand 10" in hoofdgroep and "2026" in hoofdgroep  # #934: ook het hoofdgroep-bestand van dat jaar


def test_een_verschoven_volgorde_bij_ckan_is_een_afwijking():
    verschoven = _ckan(2022, 2023, 2024, 2025)  # 2021 weg: elk bestand schuift twee plaatsen op
    with patch.object(duo_bronnen.duo, "resources", return_value=verschoven):
        afwijkingen = duo_bronnen.instromende_mbo_afwijkingen()

    assert afwijkingen == [
        "bestand 9 uit _INSTROMENDE_MBO_HISTORISCH is bij CKAN geen bestand met soorten instroom",
        "het nieuwste hoofdgroep-bestand bij CKAN is bestand 6 (2025), niet bestand 8 (2025) uit "
        "_INSTROMENDE_MBO_HOOFDGROEP (data/dashboards/duo_bronnen.py)",
    ]


def test_de_bronping_meldt_een_afwijking_in_de_instroombestanden():
    from scripts import bronping

    ping = next(p for p in bronping.PINGS if p.id == "duo-instroom-mbo")
    assert ping.bron == "duo"
    with patch.object(duo_bronnen.duo, "resources", return_value=_ckan(2021, 2022, 2023, 2024, 2025, 2026)):
        uitslag = bronping.ping(ping)
    assert not uitslag.ok
    assert "2026" in uitslag.detail
    with patch.object(duo_bronnen.duo, "resources", return_value=_ckan(2021, 2022, 2023, 2024, 2025)):
        assert bronping.ping(ping).ok


def test_de_fixtures_volgen_de_vaste_lijst():
    from scripts.duo_testfixtures import BESTANDEN

    vast = {i for (dataset, i) in BESTANDEN if dataset == "instromende-mbo-studenten"}
    assert vast == {*duo_bronnen._INSTROMENDE_MBO_HISTORISCH, duo_bronnen._INSTROMENDE_MBO_HOOFDGROEP}


# ─── #934: de ingeschrevenen per hoofdgroep komen uit het hoofdgroep-bestand van het laatste jaar ────────────────────


def test_alleen_een_nieuw_hoofdgroep_bestand_bij_ckan_is_ook_een_afwijking():
    # DUO zet de twee bestanden van een jaar niet per se tegelijk online.
    eerst_hoofdgroep = [*_ckan(2021, 2022, 2023, 2024, 2025), *_ckan(2026)[:1]]
    with patch.object(duo_bronnen.duo, "resources", return_value=eerst_hoofdgroep):
        afwijkingen = duo_bronnen.instromende_mbo_afwijkingen()

    assert afwijkingen == [
        "het nieuwste hoofdgroep-bestand bij CKAN is bestand 10 (2026), niet bestand 8 (2025) uit "
        "_INSTROMENDE_MBO_HOOFDGROEP (data/dashboards/duo_bronnen.py)"
    ]


def test_geen_hoofdgroep_bestand_bij_ckan_is_een_afwijking():
    alleen_soorten = [r for r in _ckan(2021, 2022, 2023, 2024, 2025) if "soorten" in r["naam"]]
    with patch.object(duo_bronnen.duo, "resources", return_value=alleen_soorten):
        afwijkingen = duo_bronnen.instromende_mbo_afwijkingen()

    assert any("geen hoofdgroep-bestand" in a for a in afwijkingen)


@pytest.mark.usefixtures("duo_fixtures")
def test_de_hoofdgroepen_zijn_van_hetzelfde_jaar_als_de_laatste_ingeschrevenen_en_eerstejaars():
    """Het hoofdgroep-bestand heeft geen JAAR-kolom: het jaar in het payload moet het laatste van de mbo-reeksen zijn.

    Laadt het dashboard een ouder hoofdgroep-bestand (tot #934 dat van 2021, onder "laatste jaar"), dan faalt dit.
    """
    result = regio_dashboard.load_dashboard_regio(_CURIO)

    jaar = result["ingeschrevenen_per_hoofdgroep_jaar"]
    assert jaar == max(result["ingeschrevenen"]) == max(result["eerstejaars"]) == 2025
    assert jaar == int(duo_bronnen.load_instromende_mbo_historisch()["JAAR"].max())

    # 8: het hoofdgroep-bestand van 2025, het nieuwste bij CKAN op 05-11-2026. Beide codes van Curio heten er "Curio".
    hoofdgroep = _duo("instromende-mbo-studenten", 8)
    rijen = hoofdgroep[hoofdgroep["INSTELLINGSNAAM"] == _CURIO]
    som = rijen.groupby("HOOFDGROEP NAAM")["TOTAAL MBO"].sum()
    assert result["ingeschrevenen_per_hoofdgroep"] == {
        k: int(v) for k, v in som.sort_values(ascending=False).items() if v > 0
    }


# ─── #925: een peer zonder gegevens telt niet mee ────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("duo_fixtures")
def test_een_peer_met_vijf_jaar_nul_telt_niet_mee_in_het_gemiddelde(monkeypatch):
    # Zonder de omvangsdrempel van #1008: die haalt BBO de Schalm (0 ingeschrevenen in 2025) al uit de peers. Hier gaat
    # het om een peer die wel in de groep staat maar geen gegevens heeft.
    monkeypatch.setattr(benchmark, "omvang_per_code", lambda _onderwijs_type: {})
    regio = regio_dashboard.load_dashboard_regio(_CURIO)
    bm = regio["benchmark"]

    # Audit V-05: (17.801 + 3.030 + 6.233 + 10.097 + 16.851 + 2.804) / 6, niet / 7 met de nul van BBO de Schalm.
    assert bm["ingeschrevenen"][2025] == 9469.3
    assert bm["n_per_jaar"]["ingeschrevenen"] == dict.fromkeys(range(2021, 2026), 6)
    assert bm["n_instellingen"] == 6
    # Het regiototaal telt Curio zelf mee (#951): 56.816 van de zes peers plus 15.288 van Curio is 72.104, het getal in
    # de vergelijkingstabel en de noemer van het marktaandeel e / (e + t). "Regio totaal" zei eerst 56.816.
    assert regio["ingeschrevenen"][2025] == 15288
    assert bm["totaal_regio"][2025] == 56816 + 15288 == 72104
    # BBO de Schalm heeft elk jaar een onderdrukte cel; het gemiddelde van de zes is daardoor geen ondergrens.
    assert bm["onderdrukt"]["ingeschrevenen"] == {2021: 1, 2022: 1}  # SiNTLUCAS, Extraneus

    for sleutel in ("ingeschrevenen", "eerstejaars", "gediplomeerden"):
        assert _SCHALM not in bm["peers"][sleutel], sleutel
        assert bm["geen_gegevens"][sleutel] == [_SCHALM], sleutel
    assert bm["peers"]["gediplomeerden"]["SiNTLUCAS"][2025] > 0


@pytest.mark.usefixtures("duo_fixtures")
def test_de_gediplomeerden_van_het_mbo_hebben_een_regiogemiddelde():
    # "Gediplomeerden per jaar" beloofde een vergelijking met het gemiddelde; bij het mbo stond er alleen de eigen lijn
    # (#951). Het gemiddelde loopt over dezelfde peers als de tabel, zonder BBO de Schalm.
    bm = regio_dashboard.load_dashboard_regio(_CURIO)["benchmark"]

    per_peer = bm["peers"]["gediplomeerden"]
    for jaar, gemiddelde in bm["gediplomeerden"].items():
        waarden = [reeks[jaar] for reeks in per_peer.values() if jaar in reeks]
        assert gemiddelde == round(sum(waarden) / len(waarden), 1), jaar
        assert bm["n_per_jaar"]["gediplomeerden"][jaar] == len(waarden), jaar


def _peer_df(**reeksen: dict[int, float]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"CODE": naam, "NAAM": naam, "JAAR": j, "N": v} for naam, reeks in reeksen.items() for j, v in reeks.items()]
    )


def test_een_peer_met_een_echt_nuljaar_telt_wel_mee():
    nan = float("nan")
    df = _peer_df(
        A={2021: 0, 2022: 10},
        B={2021: 5, 2022: 5},
        C={2021: 0, 2022: nan},
    )

    reeks = benchmark._peer_reeks(df, "CODE", "NAAM", frozenset("ABC"), "JAAR", "N")

    assert reeks.gemiddelde == {2021: 2.5, 2022: 7.5}
    assert reeks.n_per_jaar == {2021: 2, 2022: 2}
    assert reeks.per_peer == {"A": {2021: 0, 2022: 10}, "B": {2021: 5, 2022: 5}}
    assert reeks.geen_gegevens == ["C"]
    assert reeks.leeg == {}  # de lege cel van C telt niet: C staat niet in het gemiddelde
    assert reeks.totaal == {2021: 5, 2022: 15}


def test_het_ho_gemiddelde_sluit_een_peer_zonder_gegevens_uit():
    def df(jaar_col, kolom):
        return pd.DataFrame(
            [
                {"CODE": c, "NAAM": n, jaar_col: j, kolom: v, "ONDERDEEL": "x"}
                for c, n, v in (("P1", "Peer 1", 100), ("P2", "Peer 2", 300), ("P0", "Leeg", 0))
                for j in (2024, 2025)
            ]
        )

    ctx = SimpleNamespace(
        peer_codes=frozenset({"P0", "P1", "P2"}),
        regio_type="provincie",
        regio_naam="Testland",
        soort="hbo",
        terugval=None,
    )
    bm = benchmark.ho_regio_benchmark(
        ctx,
        df("STUDIEJAAR", "AANTAL_INGESCHREVENEN"),
        df("STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
        df("DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
        "CODE",
        "NAAM",
        {2024: 50, 2025: 60},
    )

    for sleutel in ("ingeschrevenen", "eerstejaars", "gediplomeerden"):
        assert bm[sleutel] == {2024: 200.0, 2025: 200.0}, sleutel
        assert bm["n_per_jaar"][sleutel] == {2024: 2, 2025: 2}, sleutel
        assert bm["geen_gegevens"][sleutel] == ["Leeg"], sleutel
    assert set(bm["peers"]["ingeschrevenen"]) == set(bm["peers"]["gediplomeerden"]) == {"Peer 1", "Peer 2"}
    assert bm["n_instellingen"] == 2
    # Het regiototaal is eigen plus elke andere instelling, ook de peer zonder gegevens: die telt met 0 (#951, #1339).
    assert bm["totaal_regio"] == {2024: 450, 2025: 460}
    # Het label telt dezelfde peers als het gemiddelde (#926, #903): de peer zonder gegevens niet.
    assert bm["label"] == "Provincie Testland, 2 andere hogescholen"


# ─── #1007: een kerncijfergemiddelde over te weinig instellingen met cijfers ─────────────────────────────────────────


def test_een_gemiddelde_over_te_weinig_instellingen_met_cijfers_krijgt_een_reden():
    # Het UU-geval: drie andere universiteiten in de groep, maar maar één met eerstejaarscijfers. Het "gemiddelde" van
    # de eerstejaars is dan die ene universiteit; ingeschrevenen en gediplomeerden hebben er drie.
    peers = (("P1", "Peer 1", 100), ("P2", "Peer 2", 200), ("P3", "Peer 3", 300))

    def df(jaar_col, kolom, met_cijfers=("P1", "P2", "P3")):
        return pd.DataFrame(
            [
                {"CODE": c, "NAAM": n, jaar_col: j, kolom: v if c in met_cijfers else 0, "ONDERDEEL": "x"}
                for c, n, v in peers
                for j in (2024, 2025)
            ]
        )

    ctx = SimpleNamespace(
        peer_codes=frozenset({"P1", "P2", "P3"}),
        regio_type="nationaal",
        regio_naam="Nederland",
        soort="wo",
        terugval=None,
    )
    bm = benchmark.ho_regio_benchmark(
        ctx,
        df("STUDIEJAAR", "AANTAL_INGESCHREVENEN"),
        df("STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN", met_cijfers=("P2",)),
        df("DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
        "CODE",
        "NAAM",
        {2024: 50, 2025: 60},
    )

    # Het aantal dat telt, is het aantal instellingen met een waarde in het getoonde jaar, niet de grootte van de groep.
    assert bm["n_per_jaar"]["eerstejaars"] == {2024: 1, 2025: 1}
    assert bm["te_weinig_peers"] == {"eerstejaars": "te weinig vergelijkbare instellingen met cijfers"}
    for sleutel in ("ingeschrevenen", "gediplomeerden"):
        assert bm[sleutel] == {2024: 200.0, 2025: 200.0}, sleutel
        assert bm["n_per_jaar"][sleutel] == {2024: 3, 2025: 3}, sleutel
    # De reeks zelf blijft: de grafieken in de andere secties tonen hem zoals voorheen.
    assert bm["eerstejaars"] == {2024: 200.0, 2025: 200.0}
    assert bm["n_instellingen"] == 3


def test_de_drempel_kijkt_naar_het_laatste_jaar_van_de_reeks():
    bm: dict = {}
    reeks = benchmark._PeerReeks(
        gemiddelde={2024: 10.0, 2025: 12.0},
        n_per_jaar={2024: 1, 2025: benchmark.MIN_PEERS},
        per_peer={},
        leeg={},
        totaal={},
        geen_gegevens=[],
    )
    benchmark._met_gemiddelde(bm, "eerstejaars", reeks)
    assert "te_weinig_peers" not in bm

    benchmark._met_gemiddelde(bm, "gediplomeerden", replace(reeks, n_per_jaar={2024: 3, 2025: 2}))
    assert bm["te_weinig_peers"] == {"gediplomeerden": benchmark.TE_WEINIG_PEERS}
