"""De tool get_rendement_mbo: diploma's na 3 jaar per eerstejaars van een mbo-instelling, zoals op Mijn instelling.

Offline, op de bevroren DUO-fixtures van tests/test_dashboard_rendement.py (fixtures `duo_fixtures` en
`arbeidsmarkt_fixtures`). De tool rekent niets: haar getallen zijn die van `data.dashboards.rendement.load_dashboard_rendement`
voor dezelfde instelling. Daar zijn ze met pandas nagerekend (Curio: 0,9054 en 0,9042).
"""

import json
import re
from pathlib import Path

import pytest
from onderwijsbronnen import duo

import tools
from agent import plankaart
from agent.bronvermelding import bronlinks_van, bronnen_van
from data.dashboards import lading, rendement
from tools import fouten, rendement_mbo
from tools.rendement_mbo import get_rendement_mbo
from tools.schemas import TOOL_GET_MBO_INDICATOREN, TOOL_GET_RENDEMENT_MBO, TOOL_SCHEMAS

pytestmark = pytest.mark.usefixtures("duo_fixtures", "arbeidsmarkt_fixtures")

_CURIO = "Curio"
_TER_AA = "Ter AA"  # zonder eerstejaars in de fixtures
_PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "system.md"


def _json(tekst: str) -> dict:
    uit = json.loads(tekst)
    assert isinstance(uit, dict), tekst
    return uit


def _jaren(reeks: dict) -> dict:
    """JSON maakt van een jaartal als sleutel tekst; terug naar int om met de lader te vergelijken."""
    return {int(k): v for k, v in reeks.items()}


# ─── een gevonden mbo-instelling ───────────────────────────────────────────────────────────────────────────────────


def test_de_getallen_zijn_die_van_de_dashboardlader():
    uit = _json(get_rendement_mbo(_CURIO))
    lader = rendement.load_dashboard_rendement(_CURIO)

    assert uit["gevonden"] is True and uit["type"] == "mbo"
    assert _jaren(uit["rendement_per_jaar"]) == lader["rendement_per_jaar"] == {2021: 0.9054, 2022: 0.9042}
    assert _jaren(uit["weggelaten"]) == lader["weggelaten"]
    assert uit["definitie"] == lader["definitie"] == rendement._RENDEMENT_MBO
    for veld in ("naam", "termijn", "definitie", "niet_meegeteld", "wel_meegeteld"):
        assert uit["definitie"][veld], veld
    assert uit["laatste_jaar"] == lader["laatste_jaar"]
    assert uit["benchmark_label"] == lader["benchmark_label"]
    assert _jaren(uit["benchmark_rendement"]) == lader["benchmark_rendement"]
    assert _jaren(uit["benchmark_n_per_jaar"]) == lader["benchmark_n_per_jaar"]


def test_herkomst_het_bronblok_en_de_perioden_van_de_lader():
    uit = _json(get_rendement_mbo(_CURIO))
    lader = rendement.load_dashboard_rendement(_CURIO)

    assert uit["perioden"] == lader["perioden"]
    assert [b["dataset"] for b in uit["bronnen"]] == [b["dataset"] for b in lader["bronnen"]]
    assert {"instromende-mbo-studenten", "gediplomeerde-mbo-studenten"} <= {b["dataset"] for b in uit["bronnen"]}
    for blok in uit["bronnen"]:
        assert blok["bron"] == "DUO" and blok["url"].startswith("https://")


def test_geen_peertabel_alleen_het_regiogemiddelde():
    uit = _json(get_rendement_mbo(_CURIO))

    assert rendement.load_dashboard_rendement(_CURIO)["peers_rendement"]  # de lader heeft ze wel
    for veld in ("peers_rendement", "peers_weggelaten", "pseudo_cohorten"):
        assert veld not in uit, veld
    assert uit["benchmark_rendement"] and uit["benchmark_label"]


def test_de_noot_zegt_ruwe_verhouding_en_ondergrenzen():
    noot = _json(get_rendement_mbo(_CURIO))["noot"]

    assert "ruwe verhouding" in noot and "geen cohortrendement" in noot
    assert "ondergrenzen" in noot and "1 tot en met 4" in noot
    assert "diplomaresultaat" in noot and "get_mbo_indicatoren" in noot


def test_een_cohort_zonder_verhouding_staat_er_met_zijn_reden():
    uit = _json(get_rendement_mbo(_TER_AA))

    assert uit["rendement_per_jaar"] == {}
    assert _jaren(uit["weggelaten"]) == {2021: rendement._GEEN_EERSTEJAARS, 2022: rendement._GEEN_EERSTEJAARS}


# ─── geen getallen ─────────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("naam", ["Hogeschool Utrecht", "Universiteit Utrecht"])
def test_hbo_en_wo_krijgen_alleen_de_reden(naam):
    uit = _json(get_rendement_mbo(naam))

    assert uit["gevonden"] is True and uit["type"] == "ho"
    assert uit["geen_rendement"] == rendement._GEEN_RENDEMENT_HO
    for veld in ("rendement_per_jaar", "benchmark_rendement", "definitie", "bronnen", "bron"):
        assert veld not in uit, veld
    assert bronnen_van([(TOOL_GET_RENDEMENT_MBO, json.dumps(uit))]) == []


def test_een_onbekende_instelling_is_niet_gevonden():
    uit = _json(get_rendement_mbo("Bestaat Niet College"))

    assert uit["gevonden"] is False
    assert "Onbekende instelling" in uit["melding"] and "Geen gok" in uit["melding"]
    assert "rendement_per_jaar" not in uit and "bron" not in uit


def test_zonder_naam_geen_lading(monkeypatch):
    monkeypatch.setattr(rendement, "load_cohortrendement", lambda naam: pytest.fail("geen lading zonder naam"))

    assert "Geef de mbo-instelling" in get_rendement_mbo("  ")


def test_een_duo_storing_is_een_foutmelding_zonder_getal(monkeypatch):
    def storing(dataset_id, resource=0, **kwargs):
        raise ConnectionError("DUO onbereikbaar")

    monkeypatch.setattr(duo, "load", storing)

    uit = get_rendement_mbo(_CURIO)

    assert fouten.code(uit) == fouten.Fout.BRON_ONBEREIKBAAR
    assert lading.BRON_NIET_BESCHIKBAAR in uit and fouten.NIET_BEREIKBAAR in uit
    assert not re.search(r"\d", uit), uit


def test_de_storing_komt_ook_via_dispatch_als_foutmelding(monkeypatch):
    def storing(instelling):
        raise lading.BronNietBeschikbaar

    monkeypatch.setattr(rendement, "load_cohortrendement", storing)

    uit, figuur = tools.dispatch(TOOL_GET_RENDEMENT_MBO, {"instelling": _CURIO})

    assert figuur is None and fouten.code(uit) == fouten.Fout.BRON_ONBEREIKBAAR


def test_een_onderdeel_dat_niet_laadde_staat_erbij_met_een_zin_in_de_noot(monkeypatch):
    echte = duo.load

    def zonder_eerstejaars(dataset_id, resource=0, **kwargs):
        if dataset_id == "instromende-mbo-studenten":
            raise ConnectionError("DUO onbereikbaar")
        return echte(dataset_id, resource, **kwargs)

    monkeypatch.setattr(duo, "load", zonder_eerstejaars)

    uit = _json(get_rendement_mbo(_CURIO))

    assert [g["onderdeel"] for g in uit["niet_beschikbaar"]] == ["Eerstejaars"]
    assert "`niet_beschikbaar`" in uit["noot"]


# ─── registratie ───────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_tool_staat_naast_get_mbo_indicatoren_met_handler_en_label():
    namen = [s["function"]["name"] for s in TOOL_SCHEMAS]

    assert namen.index(TOOL_GET_RENDEMENT_MBO) == namen.index(TOOL_GET_MBO_INDICATOREN) + 1
    assert tools._HANDLERS[TOOL_GET_RENDEMENT_MBO] is get_rendement_mbo
    assert TOOL_GET_RENDEMENT_MBO in tools.LABELS
    assert TOOL_GET_RENDEMENT_MBO in plankaart.LAADSTAPPEN and TOOL_GET_RENDEMENT_MBO in plankaart._BRONNAAM


def test_dispatch_geeft_hetzelfde_resultaat_als_de_tool():
    uit, figuur = tools.dispatch(TOOL_GET_RENDEMENT_MBO, {"instelling": _CURIO})

    assert figuur is None
    assert _jaren(_json(uit)["rendement_per_jaar"]) == {2021: 0.9054, 2022: 0.9042}


# ─── bronregel ─────────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_bronregel_onder_het_antwoord_noemt_duo_en_de_bestanden():
    uit = get_rendement_mbo(_CURIO)

    (regel,) = bronnen_van([(TOOL_GET_RENDEMENT_MBO, uit)])
    assert regel == _json(uit)["bron"]["regel"]
    assert regel.startswith("DUO · Instromende mbo-studenten; Gediplomeerde mbo-studenten")
    assert "diploma's na 3 jaar per eerstejaars" in regel
    assert bronlinks_van([(TOOL_GET_RENDEMENT_MBO, uit)]) == {}  # meer bestanden, dus geen link naar één ervan


def test_de_bronregel_noemt_de_versie_van_elk_bestand(monkeypatch):
    geladen = rendement.load_dashboard_rendement(_CURIO)
    versies = {
        "mbo-studenten-per-instelling": "versie van 01-04-2026",
        "gediplomeerde-mbo-studenten": "versie van 02-04-2026",
        "instromende-mbo-studenten": "versie van 03-04-2026",
    }
    bronnen = [{**b, "peilmoment": versies[b["dataset"]]} for b in geladen["bronnen"]]
    monkeypatch.setattr(rendement, "load_cohortrendement", lambda naam: {**geladen, "bronnen": bronnen})

    (regel,) = bronnen_van([(TOOL_GET_RENDEMENT_MBO, get_rendement_mbo(_CURIO))])

    assert regel.startswith(
        "DUO · Instromende mbo-studenten, versie van 03-04-2026; Gediplomeerde mbo-studenten, versie van 02-04-2026; "
        "Mbo-studenten per instelling, versie van 01-04-2026: "
    )


def test_de_bronregel_noemt_de_peildatum_van_de_gediplomeerden_en_de_versie_van_de_instroom(monkeypatch):
    """Gediplomeerde mbo-studenten noemt de peildatum van het nieuwste diplomajaar, zoals de bronregel in de chat en het
    bronblok (domeinregel mbo-diplomakolom-jaar); Instromende mbo-studenten houdt de versie van het bestand."""
    fixtures = duo.load

    def met_versie(dataset_id, resource=0, **kwargs):
        df = fixtures(dataset_id, resource, **kwargs)
        df.attrs["bron"] = {"dataset_id": dataset_id, "last_modified": "2026-04-08T03:04:43"}
        return df

    monkeypatch.setattr(duo, "load", met_versie)
    geladen = rendement.load_cohortrendement(_CURIO)
    jaren = [int(k[-4:]) for k in fixtures("gediplomeerde-mbo-studenten", 0).columns if re.fullmatch(r"DIPMAN\d{4}", k)]

    regel = rendement_mbo.bronregel(geladen["bronnen"])

    assert f"Gediplomeerde mbo-studenten, peildatum 1 oktober {max(jaren)}" in regel
    assert "Instromende mbo-studenten, versie van 08-04-2026" in regel


def test_bronregel_zonder_bronblok_noemt_alleen_duo_en_de_maat():
    assert rendement_mbo.bronregel([]) == f"DUO · {rendement_mbo._MAATNAAM}"


# ─── systeemprompt ─────────────────────────────────────────────────────────────────────────────────────────────────


def test_de_prompt_stuurt_het_mbo_rendement_naar_de_tool():
    [regel] = [r for r in _PROMPT.read_text().splitlines() if r.startswith("**Rendement van een mbo-instelling:**")]

    assert "diploma's na 3 jaar per eerstejaars" in regel and "`get_rendement_mbo`" in regel
    assert "letterlijk over" in regel and "reken niet zelf" in regel
    assert "diplomaresultaat" in regel and "`get_mbo_indicatoren`" in regel and "meng" in regel
