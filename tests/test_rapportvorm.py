"""De vorm van het rapport, Kort of Uitgebreid (#997, besluit 09-12-2026).

De gebruiker kiest de vorm in de rapportdialoog; de functie in het profiel vult daar alleen de beginkeuze in. De server
krijgt de vorm in `generate_report` en leest de functie niet. De vorm verandert alleen de volgorde van de secties
(reportHtml.js) en de lengteregel voor het model; de controles en alles wat tegen een verkeerde conclusie beschermt
(bronnen, voorbehouden, definities, verantwoording) zijn in beide vormen gelijk.
"""

import asyncio
import json
import re
from pathlib import Path

import pytest

from agent import manifest, rapportvorm, report, report_figuren
from agent.rapportvorm import KORT, ONBEKENDE_VORM, UITGEBREID, kies_vorm, lengteregel
from agent.report_figuren import NIET_OPNIEUW
from core.errors import Gebruikersfout
from routes import chat
from tests.rapportfiguren import figuur_in_gesprek
from tests.test_rapportselectie_route import _run_tot_einde
from tests.test_rapportselectie_route import sessie as route_sessie  # noqa: F401 (fixture)
from tests.test_report_figuren import _ANTWOORD, _SANKEY, _rapport
from tests.test_report_figuren import sessie as figuur_sessie  # noqa: F401 (fixture)
from tools.schemas import TOOL_RUN_ANALYSIS

_RAPPORTPROMPT = Path(__file__).resolve().parent.parent / "prompts" / "report.md"


# ── De vorm uit het verzoek ──────────────────────────────────────────────────


def test_zonder_vorm_is_het_rapport_uitgebreid():
    assert kies_vorm(None) == UITGEBREID == rapportvorm.STANDAARD


@pytest.mark.parametrize("vorm", [KORT, UITGEBREID])
def test_kort_en_uitgebreid_gaan_door(vorm):
    assert kies_vorm(vorm) == vorm


@pytest.mark.parametrize("vorm", ["Kort", "lang", "analyse", "", 1, ["kort"], {"vorm": "kort"}, True])
def test_een_andere_vorm_wordt_geweigerd(vorm):
    with pytest.raises(Gebruikersfout, match=ONBEKENDE_VORM):
        kies_vorm(vorm)


@pytest.fixture
def rapporten(monkeypatch):
    """Elk rapport dat gestart wordt, zonder model: de vorm die `_generate_report` kreeg."""
    gevraagd: list[str] = []

    async def opnemen(session, emit, model, **kwargs):
        gevraagd.append(kwargs["vorm"])

    monkeypatch.setattr(chat, "_generate_report", opnemen)
    return gevraagd


@pytest.mark.parametrize(
    ("msg", "vorm"), [({}, UITGEBREID), ({"vorm": KORT}, KORT), ({"vorm": UITGEBREID}, UITGEBREID)]
)
def test_de_vorm_gaat_mee_naar_het_rapport(route_sessie, rapporten, msg, vorm):  # noqa: F811
    terug, events = _run_tot_einde("generate_report", msg, route_sessie)

    assert isinstance(terug, asyncio.Task) and events == []
    assert rapporten == [vorm]


@pytest.mark.parametrize("vorm", ["lang", "KORT", 3, ["kort"]])
def test_een_onbekende_vorm_start_geen_rapport_en_zegt_waarom(route_sessie, rapporten, monkeypatch, vorm):  # noqa: F811
    def limiet(*_):
        raise AssertionError("een geweigerde vorm kost geen berichtlimiet")

    monkeypatch.setattr(chat, "_binnen_limiet", limiet)

    terug, events = _run_tot_einde("generate_report", {"vorm": vorm}, route_sessie)

    assert terug is None and rapporten == []
    assert events == [{"type": "error", "message": ONBEKENDE_VORM, "modelafhankelijk": False}]


@pytest.mark.parametrize("functie", ["Bestuurder", "Directeur", "Onderzoeker", "Docent", None])
@pytest.mark.parametrize("msg", [{}, {"vorm": KORT}, {"vorm": UITGEBREID}])
def test_de_server_leest_de_functie_niet(route_sessie, rapporten, functie, msg):  # noqa: F811
    """Hetzelfde verzoek met een andere functie in het profiel geeft dezelfde vorm: de functie vulde alleen de dialoog."""
    route_sessie["chat_settings"] = {"functie": functie} if functie else {}

    _run_tot_einde("generate_report", msg, route_sessie)

    assert rapporten == [msg.get("vorm", UITGEBREID)]


# ── Manifest en prompt ───────────────────────────────────────────────────────


def test_de_vorm_staat_in_het_manifest_van_een_rapport():
    assert manifest.bouw("mock/default", [], vorm=KORT)["vorm"] == KORT
    assert manifest.bouw("mock/default", [], vorm=UITGEBREID)["vorm"] == UITGEBREID
    # Een antwoord heeft geen vorm.
    assert "vorm" not in manifest.bouw("mock/default", [])


@pytest.mark.parametrize("vorm", [KORT, UITGEBREID])
def test_het_model_krijgt_alleen_de_lengteregel_van_de_vorm(vorm):
    prompt = report._build_system_prompt({"datasets": [], "vorm": vorm})
    ander = UITGEBREID if vorm == KORT else KORT

    assert lengteregel(vorm) in prompt and lengteregel(ander) not in prompt
    assert prompt.count("## Lengte") == 1


def test_zonder_vorm_krijgt_het_model_de_lengteregel_van_uitgebreid():
    assert lengteregel(UITGEBREID) in report._build_system_prompt({"datasets": []})


def test_de_rapportprompt_kent_geen_volgorde_per_vorm():
    """Secties, volgorde en het aantal figuren regelt de code: de prompt noemt geen vorm en geen lengte per vorm."""
    tekst = _RAPPORTPROMPT.read_text()

    assert not re.search(r"\b(kort|uitgebreid)\b", tekst, re.IGNORECASE)
    assert "## Lengte" not in tekst
    for regel in (lengteregel(KORT), lengteregel(UITGEBREID)):
        assert regel not in tekst


# ── Het rapport per vorm ─────────────────────────────────────────────────────


def _rapport_in_vorm(sessie, monkeypatch, vorm, **kwargs):
    """`_rapport` uit test_report_figuren, met de vorm erbij."""
    echt = report.generate

    async def met_vorm(*args, **kw):
        return await echt(*args, **kw, vorm=vorm)

    monkeypatch.setattr(report, "generate", met_vorm)
    uit = _rapport(sessie, monkeypatch, **kwargs)
    monkeypatch.setattr(report, "generate", echt)
    return uit


def _zonder_vorm(spec) -> dict:
    """De spec zonder de vorm zelf: wat in beide vormen gelijk moet zijn."""
    d = spec.to_dict()
    d.pop("vorm")
    d["manifest"] = {k: v for k, v in d["manifest"].items() if k != "vorm"}
    return d


def test_beide_vormen_hebben_dezelfde_beschermende_onderdelen(figuur_sessie, monkeypatch):  # noqa: F811
    """Een figuur die niet opnieuw lukt, de bronnen, definities en het manifest: in Kort precies als in Uitgebreid."""
    figuur_id = figuur_in_gesprek(figuur_sessie, TOOL_RUN_ANALYSIS, _SANKEY)
    monkeypatch.setattr(report_figuren, "dispatch", lambda tool, args: ("Fout in script:\nZeroDivisionError", None))
    antwoord = {**_ANTWOORD, "visualisaties": []}

    kort, _ = _rapport_in_vorm(figuur_sessie, monkeypatch, KORT, figuren=[figuur_id], antwoord=antwoord)
    lang, _ = _rapport_in_vorm(figuur_sessie, monkeypatch, UITGEBREID, figuren=[figuur_id], antwoord=antwoord)

    assert kort.vorm == KORT and kort.manifest["vorm"] == KORT
    assert lang.vorm == UITGEBREID and lang.manifest["vorm"] == UITGEBREID
    assert kort.beantwoordt_niet[0] == NIET_OPNIEUW and kort.bronnen and kort.manifest["model"]
    assert _zonder_vorm(kort) == _zonder_vorm(lang)


@pytest.mark.parametrize("vorm", [KORT, UITGEBREID])
def test_report_checks_weigert_dezelfde_fout_in_beide_vormen(figuur_sessie, monkeypatch, vorm):  # noqa: F811
    """Een verzonnen getal (98.765) houdt het rapport tegen, welke vorm ook."""
    antwoord = {**_ANTWOORD, "visualisaties": [], "conclusie": "Er stroomden 98.765 mbo-verpleegkundigen door."}

    spec, gezien = _rapport_in_vorm(figuur_sessie, monkeypatch, vorm, antwoord=antwoord)

    assert isinstance(spec, report.RapportGeweigerd)
    assert any("98.765" in str(p) for p in gezien["problemen"])
    assert lengteregel(vorm) in gezien["prompt"]


def test_de_vorm_staat_in_de_spec_die_de_app_krijgt(figuur_sessie, monkeypatch):  # noqa: F811
    spec, _ = _rapport_in_vorm(figuur_sessie, monkeypatch, KORT, antwoord={**_ANTWOORD, "visualisaties": []})

    assert json.loads(json.dumps(spec.to_dict()))["vorm"] == KORT
