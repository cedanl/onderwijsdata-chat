"""Het formulier van het model (#1317): de halt-tool `formulier_voorleggen`, met toetsing in code.

Het model levert een lijst vragen in het formaat van het formulier (agent/formulier.py); code toetst die streng. Een
afgekeurd formulier komt niet in beeld: het model krijgt de melding als toolresultaat en de beurt gaat door. Een
goedgekeurd formulier eindigt de beurt zoals een formulier uit code, zonder `vast`. Een vraag krijgt hoogstens één
formulier: na het antwoord staat de tool niet meer in de toolset.
"""

import asyncio
import importlib
import json

import pytest

from agent import formulier, modelformulier, plankaart, session_data
from agent.gespreksafbakening import Gespreksafbakening
from agent.loop import ToolCall
from agent.run import tools_for
from agent.stream import StreamResult
from core import metrics
from routes import chat
from scripts import kwaliteitsaudit
from tools import LABELS, instelling

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")

NAAM = "formulier_voorleggen"
VAAG = "studentenwelzijn"
ANTWOORD = "Ik ga uit van het welzijn van hbo-studenten."


def _optie(label: str, aanbevolen: bool = False, **extra) -> dict:
    return {"label": label, "aanbevolen": aanbevolen, **extra}


def _vraag(tekst: str = "Welk aspect van welzijn bedoel je?", n: int = 2, **extra) -> dict:
    labels = ["Mentale gezondheid", "Prestatiedruk", "Eenzaamheid", "Financiële zorgen", "Slaap", "Sport"][:n]
    return {"vraag": tekst, "opties": [_optie(label, i == 0) for i, label in enumerate(labels)], **extra}


GOED = {
    "vragen": [
        _vraag(),
        {
            "vraag": "Wilt u de cijfers per studiejaar of als trend?",
            "kop": "Weergave",
            "opties": [_optie("Laatste meting", True), _optie("Als trend", beschrijving="Alle metingen naast elkaar.")],
        },
    ]
}


def _call(args, name: str = NAAM) -> ToolCall:
    if isinstance(args, str):
        return ToolCall("f1", name, args, None)
    return ToolCall("f1", name, json.dumps(args), args)


def _afgekeurd(args, vraag: str = VAAG, settings: dict | None = None, formulier_mogelijk: bool = True) -> str | None:
    return modelformulier.afgekeurd(_call(args), vraag, settings or {}, formulier_mogelijk=formulier_mogelijk)


# ── Criterium 2: de toets per regel ──────────────────────────────────────────


def test_een_goed_formulier_wordt_niet_afgekeurd():
    assert _afgekeurd(GOED) is None
    assert _afgekeurd({"vragen": [_vraag(n=4)]}) is None
    assert _afgekeurd({"vragen": [_vraag(f"Vraag {i}?") for i in range(formulier.MAX_VRAGEN)]}) is None


@pytest.mark.parametrize(
    ("args", "in_melding"),
    [
        pytest.param({"vragen": [_vraag(f"Vraag {i}?") for i in range(5)]}, "5 vragen", id="5 vragen"),
        pytest.param({"vragen": []}, "0 vragen", id="0 vragen"),
        pytest.param({"vragen": [_vraag(n=1)]}, "1 optie;", id="1 optie"),
        pytest.param({"vragen": [_vraag(n=5)]}, "5 opties", id="5 opties"),
        pytest.param({"vragen": [{"vraag": "Welk aspect?"}]}, "0 opties", id="geen opties"),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A"), _optie("B")]}]},
            "0 aanbevolen",
            id="geen aanbevolen",
        ),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A", True), _optie("B", True)]}]},
            "2 aanbevolen",
            id="twee aanbevolen",
        ),
        pytest.param({"vragen": [_vraag("   ")]}, "niet-lege `vraag`", id="lege vraag"),
        pytest.param({"vragen": [{**_vraag(), "vraag": None}]}, "niet-lege `vraag`", id="geen vraagtekst"),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A", True), _optie("  ")]}]},
            "niet-leeg `label`",
            id="leeg label",
        ),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A", True), {"aanbevolen": False}]}]},
            "niet-leeg `label`",
            id="geen label",
        ),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A", True), "B"]}]},
            "object met een `label`",
            id="optie geen object",
        ),
        pytest.param(
            {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("A", True), _optie("a")]}]},
            "hetzelfde label",
            id="dubbel label",
        ),
        pytest.param({"vragen": [_vraag(), _vraag()]}, "gelijk", id="dubbele vraag"),
        pytest.param({}, "`vragen` ontbreekt", id="geen vragen"),
        pytest.param({"vragen": "Welk aspect?"}, "`vragen` ontbreekt", id="vragen geen lijst"),
        pytest.param({"vragen": ["Welk aspect?"]}, "geen object", id="vraag geen object"),
    ],
)
def test_een_formulier_buiten_de_regels_wordt_afgekeurd(args, in_melding):
    melding = _afgekeurd(args)

    assert melding is not None and melding.startswith("Fout:") and NAAM in melding
    assert in_melding in melding


@pytest.mark.parametrize("args", [None, "geen object"])
def test_kapotte_argumenten_worden_afgekeurd(args):
    assert modelformulier.afgekeurd(ToolCall("f1", NAAM, "{kapot", args), VAAG, {}, formulier_mogelijk=True) is not None


# ── Criterium 4: "Anders" voegt code toe ─────────────────────────────────────


@pytest.mark.parametrize("label", ["Anders", "anders", "Iets anders", "Anders, namelijk…", "Anders:"])
def test_een_optie_anders_van_het_model_wordt_afgekeurd(label):
    args = {"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("Mentale gezondheid", True), _optie(label)]}]}

    melding = _afgekeurd(args)

    assert melding is not None and "vrij antwoord" in melding


# ── Een optie vraagt geen vrije invoer: die kan alleen bij "Anders" (#1501) ──


def _met_beschrijving(beschrijving: str, label: str = "Eén hogeschool") -> dict:
    return {
        "vragen": [
            {
                "vraag": "De Studiekeuzedatabase geeft geen landelijke ranglijst. Hoe wil je het afbakenen?",
                "opties": [_optie(label, True, beschrijving=beschrijving), _optie("Alle hbo-opleidingen")],
            }
        ]
    }


@pytest.mark.parametrize(
    ("label", "beschrijving"),
    [
        (
            "Eén hogeschool",
            "Rangschikking van alle opleidingen van één hogeschool; noem de naam in het vrije antwoord.",
        ),
        ("Eén plaats", "Alle opleidingen in één plaats; noem de plaats in het vrije antwoord."),
        ("Eén opleiding", "Alle aanbieders van één studie; typ de studie bij je antwoord."),
        ("Eén opleiding", "Typ de naam van de opleiding in het tekstveld."),
        ("Eén hogeschool (noem de naam in je antwoord)", "Rangschikking binnen één hogeschool."),
        ("Eén regio", "Vul de regio zelf in."),
    ],
)
def test_een_optie_die_om_vrije_invoer_vraagt_wordt_afgekeurd(label, beschrijving):
    melding = _afgekeurd(_met_beschrijving(beschrijving, label))

    assert melding is not None and "Anders" in melding
    assert "onder elke vraag" not in melding


@pytest.mark.parametrize(
    "beschrijving",
    [
        "Rangschikking van de opleidingen van de grootste hogeschool.",
        "Alle hbo-opleidingen; een antwoord per opleiding.",
        "Kies Anders als je een andere hogeschool bedoelt.",
        "Kies Anders voor een vrij antwoord.",
        "Geeft per opleiding het aantal, door de bron zelf berekend.",
        "De naam van de opleiding zoals de Studiekeuzedatabase hem noemt.",
    ],
)
def test_een_gewone_optie_blijft_geaccepteerd(beschrijving):
    assert _afgekeurd(_met_beschrijving(beschrijving)) is None


def test_de_melding_en_de_toolbeschrijving_zeggen_dat_het_vrije_antwoord_bij_anders_staat():
    melding = _afgekeurd({"vragen": [{"vraag": "Welk aspect?", "opties": [_optie("Slaap", True), _optie("Anders")]}]})
    functie = modelformulier.SCHEMA["function"]
    assert isinstance(functie, dict)
    tekst = functie["description"]

    assert melding is not None and "bij 'Anders'" in melding and "onder elke vraag" not in melding
    assert "bij 'Anders'" in tekst and "onder elke vraag" not in tekst
    assert "vrije invoer" in tekst


def test_een_optie_met_anders_in_een_langer_label_mag():
    args = {
        "vragen": [{"vraag": "Welk aspect?", "opties": [_optie("Zoals nu", True), _optie("Anders dan vorig jaar")]}]
    }

    assert _afgekeurd(args) is None


# ── Een optie vraagt geen instelling die nergens vastligt (#1596) ─────────────
# Live: "Wat is de uitval?" kreeg een modelformulier met een optie "Per instelling (DUO)" ("je noemt daarna de
# instelling"); die keuze eindigde met een wedervraag welke instelling.


def _uitvalformulier(label: str, beschrijving: str | None = None) -> dict:
    optie = _optie(label, beschrijving=beschrijving) if beschrijving else _optie(label)
    return {
        "vragen": [
            {
                "vraag": "Welke uitval bedoel je?",
                "opties": [_optie("Landelijk (CBS)", True), optie],
            }
        ]
    }


@pytest.mark.parametrize(
    ("label", "beschrijving"),
    [
        ("Per instelling (DUO)", "Uitval per instelling; je noemt daarna de instelling."),
        ("Vsv van één instelling (DUO)", "Voortijdig schoolverlaters van één roc; je noemt daarna de instelling."),
        ("Eén instelling (DUO)", "Uitval van één instelling; noem de instelling in 'Anders'."),
    ],
)
def test_een_optie_die_een_instelling_vraagt_wordt_afgekeurd(label, beschrijving):
    melding = modelformulier.toets(_uitvalformulier(label, beschrijving))

    assert isinstance(melding, str) and label in melding and "'Anders'" in melding


@pytest.mark.parametrize(
    "tekst",
    [
        "je noemt daarna de instelling",
        "Je typt daarna de naam van de school.",
        "noem de instelling in 'Anders'",
        "Noem de opleiding via Anders.",
        'noem de regio bij "Anders"',
    ],
)
def test_noemen_daarna_of_in_anders_is_vrije_invoer(tekst):
    assert modelformulier._VRIJE_INVOER.search(tekst)


@pytest.mark.parametrize(
    "tekst",
    [
        "Kies Anders voor een vrij antwoord.",
        "Kies Anders als je een andere hogeschool bedoelt.",
        "Alle mbo-instellingen naast elkaar, per instelling de uitval.",
        "Toont eerst het totaal en daarna de verdeling.",
    ],
)
def test_geen_vrije_invoer_blijft_geen_vrije_invoer(tekst):
    assert modelformulier._VRIJE_INVOER.search(tekst) is None


@pytest.mark.parametrize(
    "label",
    [
        "Vsv van één instelling (DUO)",
        "Eén instelling",
        "Een instelling",
        "Een specifieke instelling",
        "Uitval van een instelling",
    ],
)
def test_een_optie_voor_een_instelling_zonder_vaste_instelling_wordt_afgekeurd(label):
    """Ook zonder "noem…": wie zo'n optie kiest, krijgt een wedervraag, want vraag en profiel noemen geen instelling."""
    melding = modelformulier.toets(_uitvalformulier(label))

    assert isinstance(melding, str)
    assert "vraag 1" in melding and label in melding and "instelling via 'Anders'" in melding


def test_met_een_vaste_instelling_mag_de_optie_voor_een_instelling():
    vragen = modelformulier.toets(_uitvalformulier("Vsv van één instelling (DUO)"), frozenset({"instelling"}))

    assert isinstance(vragen, list)


def test_met_een_instellingsvraag_in_het_formulier_mag_de_optie_voor_een_instelling():
    args = _uitvalformulier("Vsv van één instelling (DUO)")
    args["vragen"].append(
        {"vraag": "Welke instelling bedoel je?", "opties": [_optie("Albeda", True), _optie("ROC Mondriaan")]}
    )

    assert isinstance(modelformulier.toets(args), list)


@pytest.mark.parametrize(
    ("label", "beschrijving"),
    [
        ("Alle mbo-instellingen naast elkaar", "De uitval per instelling, alle instellingen in één tabel (DUO)."),
        ("Per instelling", None),
        ("Per instelling (DUO)", "Een rij per instelling, gesorteerd op uitval."),
        ("Landelijk per sector", "Kies Anders voor een vrij antwoord."),
        # Een beschrijving die met "Een instelling" begint, legt iets uit; alleen een label met die woorden is een keuze.
        ("Per sector", "Een instelling heeft vaak meerdere sectoren; dit is de uitval per sector."),
    ],
)
def test_een_optie_die_per_instelling_telt_maar_niets_vraagt_mag(label, beschrijving):
    assert isinstance(modelformulier.toets(_uitvalformulier(label, beschrijving)), list)


def test_de_toolbeschrijving_zegt_dat_een_instelling_via_anders_komt():
    functie = modelformulier.SCHEMA["function"]
    assert isinstance(functie, dict)

    assert "één instelling" in functie["description"]


def test_het_getoonde_formulier_biedt_het_vrije_antwoord_via_code():
    form = formulier.maak(modelformulier.vragen(GOED))

    assert all("anders" not in o["label"].lower() for v in form["vragen"] for o in v["opties"])
    assert formulier.als_tekst(form).splitlines()[0].endswith("; of anders)")
    [eerste, _] = form["vragen"]
    antwoord = formulier.toets(form, {"v1": {"anders": "Stress door huisvesting"}, "v2": {"keuze": "Als trend"}})
    assert antwoord is not None and antwoord[0].anders == "Stress door huisvesting"
    assert eerste["sleutel"] == "v1"


# ── Criterium 3: geen vraag naar wat de vraag of het profiel al vastlegt ─────

_SECTORVRAAG = {"vraag": "Over welk onderwijs gaat het?", "opties": [_optie("Hbo", True), _optie("Wo"), _optie("Mbo")]}
_INSTELLINGSVRAAG = {
    "vraag": "Welke instelling bedoel je?",
    "opties": [_optie("Hogeschool Utrecht", True), _optie("Universiteit Utrecht")],
}
_JAARVRAAG = {"vraag": "Welk schooljaar?", "opties": [_optie("2023/24", True), _optie("2024/25")]}

_REGISTER = [
    {"naam": "Hogeschool Utrecht", "aliassen": ["HU"], "type": "hbo"},
    {"naam": "Universiteit Utrecht", "aliassen": ["UU"], "type": "wo"},
]


@pytest.fixture
def register(monkeypatch):
    scopevraag = importlib.import_module("agent.scopevraag")
    monkeypatch.setattr(scopevraag, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)


@pytest.mark.parametrize(
    ("vraag", "settings", "formuliervraag", "dimensie"),
    [
        pytest.param(VAAG, {"domein": "hbo"}, _SECTORVRAAG, "de sector", id="sector uit het profiel"),
        pytest.param("welzijn van hbo-studenten", {}, _SECTORVRAAG, "de sector", id="sector in de vraag"),
        pytest.param("studentenwelzijn bij de HU", {}, _SECTORVRAAG, "de sector", id="sector van de instelling"),
        pytest.param(VAAG, {"instelling": "Hogeschool Utrecht"}, _INSTELLINGSVRAAG, "de instelling", id="profiel"),
        pytest.param("studentenwelzijn bij de HU", {}, _INSTELLINGSVRAAG, "de instelling", id="instelling in vraag"),
        pytest.param("studentenwelzijn in 2024", {}, _JAARVRAAG, "het schooljaar", id="jaar in de vraag"),
        pytest.param("studentenwelzijn vorig schooljaar", {}, _JAARVRAAG, "het schooljaar", id="vorig schooljaar"),
    ],
)
@pytest.mark.usefixtures("register")
def test_een_vraag_naar_een_vastgelegde_dimensie_wordt_afgekeurd(vraag, settings, formuliervraag, dimensie):
    args = {"vragen": [_vraag(), formuliervraag]}

    melding = _afgekeurd(args, vraag, settings)

    assert melding is not None and "vraag 2" in melding and dimensie in melding


@pytest.mark.parametrize("formuliervraag", [_SECTORVRAAG, _INSTELLINGSVRAAG, _JAARVRAAG])
@pytest.mark.usefixtures("register")
def test_zonder_vastgelegde_dimensie_mag_dezelfde_vraag(formuliervraag):
    assert _afgekeurd({"vragen": [formuliervraag]}, VAAG, {}) is None


@pytest.mark.usefixtures("register")
def test_de_toets_is_smal_een_vraag_over_iets_anders_mag_met_een_vol_profiel():
    """Een te strenge toets laat het model nooit een formulier tonen: alleen een duidelijke treffer keurt af."""
    settings = {"instelling": "Hogeschool Utrecht", "domein": "hbo"}
    args = {
        "vragen": [
            _vraag(),
            {"vraag": "Per instelling of landelijk?", "opties": [_optie("Landelijk", True), _optie("Per instelling")]},
            {"vraag": "Welke opleidingsvorm?", "opties": [_optie("Hbo-bachelor", True), _optie("Hbo-master")]},
        ]
    }

    assert _afgekeurd(args, "studentenwelzijn in 2024 bij de HU", settings) is None


_VORIGE_HBO = Gespreksafbakening(
    vraag="Hoeveel eerstejaars in de techniek? Periode: Laatste beschikbare jaar",
    keuzes=("Laatste beschikbare jaar",),
    sectoren=frozenset({"hbo"}),
    instellingen=("Hogeschool Utrecht",),
    perioden=(2024,),
)


@pytest.mark.usefixtures("register")
def test_in_een_gesprek_ligt_vast_wat_het_vorige_antwoord_vastlegde():
    """Het modelformulier vraagt het onderwijs, de instelling en de periode van het vorige antwoord niet opnieuw (#1353)."""
    vast = modelformulier.vastgelegd(VAAG, {}, _VORIGE_HBO)

    assert vast == {"sector", "instelling", "periode"}
    for formuliervraag in (_SECTORVRAAG, _INSTELLINGSVRAAG, _JAARVRAAG):
        assert isinstance(modelformulier.toets({"vragen": [formuliervraag]}, vast), str)
    # Een nieuw gesprek (geen vorige afbakening): zoals voorheen.
    assert modelformulier.vastgelegd(VAAG, {}, None) == modelformulier.vastgelegd(VAAG, {}) == frozenset()


@pytest.mark.usefixtures("register")
def test_in_een_gesprek_blijft_een_vraag_over_iets_anders_mogelijk():
    vast = modelformulier.vastgelegd(
        VAAG, {}, Gespreksafbakening(vraag="Hoeveel studenten?", sectoren=frozenset({"wo"}))
    )

    assert vast == {"sector"}
    assert modelformulier.toets({"vragen": [_vraag()]}, vast) != []
    assert not isinstance(modelformulier.toets({"vragen": [_vraag()]}, vast), str)


def test_de_dimensies_van_een_modelvraag_uit_tekst_of_opties():
    assert modelformulier.dimensies(_SECTORVRAAG) == {"sector"}
    assert modelformulier.dimensies({"vraag": "Welke sector?", "opties": []}) == {"sector"}
    assert modelformulier.dimensies(_JAARVRAAG) == {"periode"}
    assert modelformulier.dimensies({"vraag": "Welke?", "opties": [_optie("2022"), _optie("2023/24")]}) == {"periode"}
    assert modelformulier.dimensies({"vraag": "Welke instelling?", "opties": []}) == {"instelling"}
    assert modelformulier.dimensies(_vraag()) == set()


# ── Criterium 5: de toolset ──────────────────────────────────────────────────


def _namen(session: dict) -> set[str]:
    return {t["function"]["name"] for t in tools_for(session)}


def test_de_tool_staat_in_de_toolset_zolang_er_geen_formulier_was():
    assert NAAM in _namen({}) and NAAM in _namen({"clarify_rondes": 0})
    assert NAAM not in _namen({"clarify_rondes": 1})
    assert "search_catalog" in _namen({"clarify_rondes": 1})


def test_de_toolbeschrijving_zegt_wanneer_wel_en_wanneer_niet():
    """#1318: alleen zonder formulier van de app, hoogstens 4 vragen, per vraag precies één aanbevolen optie."""
    functie = modelformulier.SCHEMA["function"]
    assert isinstance(functie, dict)
    tekst = functie["description"]

    assert "alleen" in tekst and "4" in tekst and "aanbevolen" in tekst
    assert "nog geen formulier" in tekst and "eerder formulier" in tekst, (
        "geen formulier uit code, geen eigen formulier"
    )
    assert f"hoogstens {formulier.MAX_VRAGEN} vragen" in tekst
    assert "precies één" in tekst
    # De bestaande regels blijven staan.
    assert "geen optie 'Anders'" in tekst and "al vastlegt" in tekst and "de beurt klaar" in tekst


def test_plan_voorleggen_in_de_toolset_is_ongewijzigd():
    assert plankaart.TOOL_PLAN not in _namen({}) and plankaart.TOOL_PLAN not in _namen({"clarify_rondes": 1})
    assert plankaart.TOOL_PLAN in _namen({plankaart.AAN: True})
    assert plankaart.TOOL_PLAN in _namen({plankaart.AAN: True, "clarify_rondes": 1})
    assert plankaart.TOOL_PLAN not in _namen({plankaart.AAN: True, plankaart.BEVESTIGD: {"stappen": []}})


def test_de_tool_telt_in_de_kwaliteitstellers_onder_zijn_eigen_naam():
    # De tool staat in tools/schemas.py, dus hoort hij bij tools.LABELS: de tellers en de wekelijkse kwaliteitsaudit
    # lezen dezelfde lijst, en een weigering van de tool telt onder zijn naam, niet als `overig`.
    assert NAAM in LABELS and NAAM in kwaliteitsaudit.toolnamen()
    assert metrics.tool_label(NAAM) == NAAM


def test_na_een_formulier_keurt_code_een_aanroep_af_ook_als_hij_toch_komt():
    melding = _afgekeurd(GOED, formulier_mogelijk=False)

    assert melding is not None and "al een formulier" in melding


# ── Criteria 1 en 6: een volledige beurt met een nagebootst model ────────────


def _aanroep(args, call_id: str = "f1") -> StreamResult:
    arguments = args if isinstance(args, str) else json.dumps(args)
    return StreamResult(text="", tool_calls=[{"id": call_id, "name": NAAM, "arguments": arguments}])


@pytest.fixture
def model(monkeypatch, zonder_scopekaart):
    """Een nagebootst model: elke ronde de volgende StreamResult uit `rondes`; `gezien` houdt per ronde de berichten en
    de namen van de tools bij die het model kreeg."""
    rondes: list[StreamResult] = []
    gezien: list[dict] = []

    async def fake_completion(*args, **kwargs):
        gezien.append(
            {"messages": list(kwargs["messages"]), "tools": {t["function"]["name"] for t in kwargs.get("tools") or []}}
        )
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return rondes.pop(0)

    async def binnen(session, emit):
        return True

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(chat, "_binnen_limiet", binnen)
    monkeypatch.setattr(chat, "_model", lambda session: "openai/gpt-4o")
    monkeypatch.setattr(chat, "AUTH_ENABLED", False)
    return rondes, gezien


def _actie(actie: str, msg: dict, session: dict) -> list[dict]:
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def scenario():
        taak = await chat.ACTIES[actie]({"action": actie, **msg}, session, emit, None)
        if taak is not None:
            await taak

    asyncio.run(scenario())
    return events


def _soort(events: list[dict], soort: str) -> list[dict]:
    return [e for e in events if e["type"] == soort]


def test_een_goedgekeurd_modelformulier_eindigt_de_beurt_als_een_formulier_uit_code(model):
    rondes, gezien = model
    rondes.append(_aanroep(GOED))
    session = chat._new_session()

    events = _actie("message", {"content": VAAG}, session)

    assert NAAM in gezien[0]["tools"]
    [form] = _soort(events, "clarification")
    assert "vast" not in form
    assert _soort(events, "message_cancel") and not _soort(events, "message_end")
    assert [v["sleutel"] for v in form["vragen"]] == ["v1", "v2"]
    # In de je-vorm, met de kop van het model en de beschrijving van de optie.
    assert form["vragen"][1]["vraag"] == "Wil je de cijfers per studiejaar of als trend?"
    assert form["vragen"][1]["kop"] == "Weergave"
    assert form["vragen"][1]["opties"][1] == {"label": "Als trend", "beschrijving": "Alle metingen naast elkaar."}
    assert [o.get("aanbevolen", False) for o in form["vragen"][0]["opties"]] == [True, False]
    # Zonder kop van het model: de vraag zelf, zonder vraagteken.
    assert form["vragen"][0]["kop"] == "Welk aspect van welzijn bedoel je"
    # Het formulier staat open; het gesprek heeft het als tekst, niet als antwoord in `turns`.
    assert session[formulier.OPEN]["id"] == form["id"] and session[formulier.OPEN]["rondes"] == 0
    assistent = [m for m in session["messages"] if m["role"] == "assistant"]
    assert assistent[-1]["content"] == formulier.als_tekst(form)
    assert [m["content"] for m in session["messages"] if m["role"] == "tool"] == [modelformulier.OPEN_MELDING]
    assert session.get("turns", []) == []


def test_een_vage_vraag_krijgt_een_formulier_nooit_twee(model):
    """Criterium 1: na het antwoord (`clarify_rondes` = 1) staat de tool er niet meer en toont een aanroep niets."""
    rondes, gezien = model
    rondes.append(_aanroep(GOED))
    session = chat._new_session()
    _actie("message", {"content": VAAG}, session)
    open_form = session[formulier.OPEN]

    # Het antwoord, met het vrije "Anders" bij de eerste vraag; het model probeert daarna toch een tweede formulier.
    rondes.extend([_aanroep(GOED, "f2"), StreamResult(text=ANTWOORD, tool_calls=[])])
    antwoorden = {"v1": {"anders": "Stress door huisvesting"}, "v2": {"keuze": "Laatste meting"}}
    events = _actie("clarification_form", {"id": open_form["id"], "antwoorden": antwoorden}, session)

    assert session["clarify_rondes"] == 1
    assert session["clarify_keuzes"] == ["Stress door huisvesting", "Laatste meting"]
    assert NAAM not in gezien[1]["tools"]
    assert _soort(events, "clarification") == []
    terugmelding = [m for m in gezien[2]["messages"] if m.get("role") == "tool"][-1]
    assert terugmelding["content"].startswith("Fout:") and "al een formulier" in terugmelding["content"]
    assert ANTWOORD in _soort(events, "message_end")[-1]["content"]


def test_een_ongeldig_antwoord_op_het_modelformulier_start_niets(model):
    """Criterium 6: het antwoord gaat door `formulier.toets`, zoals bij een formulier uit code."""
    rondes, _ = model
    rondes.append(_aanroep(GOED))
    session = chat._new_session()
    _actie("message", {"content": VAAG}, session)
    open_form = session[formulier.OPEN]

    events = _actie("clarification_form", {"id": open_form["id"], "antwoorden": {"v1": {"keuze": "Havo"}}}, session)

    assert [e["message"] for e in events] == [formulier.ONGELDIG]
    assert session["clarify_rondes"] == 0 and session[formulier.OPEN]["id"] == open_form["id"]


@pytest.mark.parametrize(
    "args",
    [
        pytest.param({"vragen": [_vraag(f"Vraag {i}?") for i in range(5)]}, id="5 vragen"),
        pytest.param({"vragen": [_vraag(n=1)]}, id="1 optie"),
        pytest.param({"vragen": [{**_vraag(), "opties": [_optie("Mentale gezondheid", True), _optie("Anders")]}]}),
        pytest.param('{"vragen": [kapot', id="kapotte JSON"),
    ],
)
def test_een_afgekeurd_formulier_komt_niet_in_beeld_en_de_beurt_gaat_door(model, args):
    rondes, gezien = model
    rondes.extend([_aanroep(args), StreamResult(text=ANTWOORD, tool_calls=[])])
    session = chat._new_session()

    events = _actie("message", {"content": VAAG}, session)

    assert _soort(events, "clarification") == []
    assert formulier.OPEN not in session and session["clarify_rondes"] == 0
    assert ANTWOORD in _soort(events, "message_end")[-1]["content"]
    terugmelding = next(m for m in gezien[1]["messages"] if m.get("role") == "tool")
    assert terugmelding["content"].startswith("Fout:")


def test_na_een_afgekeurd_formulier_mag_het_model_een_goed_formulier_tonen(model):
    rondes, _ = model
    rondes.extend([_aanroep({"vragen": [_vraag(n=1)]}), _aanroep(GOED, "f2")])
    session = chat._new_session()

    events = _actie("message", {"content": VAAG}, session)

    [form] = _soort(events, "clarification")
    assert len(form["vragen"]) == 2 and "vast" not in form


# ── #1352: geen periode-optie langer dan de bron ─────────────────────────────


def _periodevraag(*labels: str) -> dict:
    return {
        "vragen": [
            {
                "vraag": "Welke periode wil je zien?",
                "kop": "Periode",
                "opties": [_optie(label, i == 0) for i, label in enumerate(labels)],
            }
        ]
    }


def test_laatste_10_schooljaren_bij_een_bron_van_5_jaar_wordt_afgekeurd():
    args = _periodevraag("Laatste beschikbare jaar", "Laatste 10 schooljaren")
    melding = modelformulier.toets(args, max_jaren=5)
    assert isinstance(melding, str)
    assert "Laatste 10 schooljaren" in melding and "hoogstens 5" in melding
    melding = modelformulier.afgekeurd(_call(args), VAAG, {}, formulier_mogelijk=True, vast=frozenset(), max_jaren=5)
    assert melding is not None and "hoogstens 5" in melding


@pytest.mark.parametrize(
    "label", ["Laatste 5 jaar als trend", "Afgelopen vijf schooljaren", "Laatste 3 studiejaren", "Alle jaren"]
)
def test_een_periode_binnen_de_bron_mag(label):
    assert not isinstance(modelformulier.toets(_periodevraag("Laatste beschikbare jaar", label), max_jaren=5), str)


@pytest.mark.parametrize("label", ["Afgelopen tien jaar", "Alle 12 jaren", "Laatste 6 kalenderjaren"])
def test_ook_in_woorden_of_met_alle_telt_het_aantal_jaren(label):
    assert isinstance(modelformulier.toets(_periodevraag("Laatste beschikbare jaar", label), max_jaren=5), str)


def test_de_aanbevolen_optie_is_nooit_een_te_lange_periode():
    args = _periodevraag("Laatste 10 jaar als trend", "Laatste beschikbare jaar")
    assert isinstance(modelformulier.toets(args, max_jaren=5), str)


def test_zonder_bekende_jaren_toetst_code_de_periode_niet():
    assert not isinstance(modelformulier.toets(_periodevraag("Laatste beschikbare jaar", "Laatste 10 jaar")), str)


def test_beschikbare_jaren_komt_uit_de_data_van_deze_vraag():
    import pandas as pd

    from tools import store
    from tools.store import KeyMeta

    store.put(
        "t1352:vijf",
        pd.DataFrame(),
        KeyMeta(bron="duo", dataset="p01hoinges", schooljaren=(2020, 2021, 2022, 2023, 2024)),
    )
    store.put(
        "t1352:twaalf", pd.DataFrame(), KeyMeta(bron="cbs", dataset="85423NED", schooljaren=tuple(range(2013, 2025)))
    )
    session = {
        "messages": [{"role": "user", "content": "Eerste vraag"}, {"role": "user", "content": "Tweede vraag"}],
        "data_vraag": {"t1352:twaalf": 1, "t1352:vijf": 2},
    }
    assert session_data.beschikbare_jaren(session) == 5
    assert session_data.beschikbare_jaren({"messages": session["messages"]}) is None


# ── #1571: een vraag voor één sector staat alleen in beeld na die keuze ───────

# De sectorvraag en de drie formuleringen van de mbo-vraag uit de live meting van #1331 ("Wat is de uitval?", leeg
# profiel): de tekst zegt "alleen mbo" of "bij mbo", de opties zijn mbo-opties, en `alleen_bij` ontbrak.
_UITVAL_SECTOR = {
    "vraag": "Over welke onderwijssector gaat de uitval?",
    "kop": "Sector",
    "opties": [
        _optie("mbo", True, beschrijving="Voortijdig schoolverlaten (vsv) is hier beschikbaar."),
        _optie("hbo", beschrijving="Voor hbo heeft de app geen uitvalcijfer."),
        _optie("wo", beschrijving="Voor wo heeft de app geen uitvalcijfer."),
    ],
}
_MBO_VARIANTEN = [
    {
        "vraag": "Welk niveau en welke definitie bedoel je (alleen mbo)?",
        "kop": "Definitie",
        "opties": [
            _optie("Landelijk vsv (CBS)", True),
            _optie("Nieuwe vsv'ers per instelling (DUO)", beschrijving="Percentage per mbo-instelling."),
        ],
    },
    {
        "vraag": "Welk niveau en welke definitie bedoel je (alleen mbo)?",
        "kop": "Definitie",
        "opties": [
            _optie("Landelijk vsv (CBS)", True),
            _optie("Vsv per mbo-instelling (DUO)"),
            _optie("Diploma's na 3 jaar per eerstejaars"),
        ],
    },
    {
        "vraag": "Welke definitie bedoel je (bij mbo)?",
        "kop": "Definitie",
        "opties": [
            _optie("Vsv landelijk (CBS)", True),
            _optie("Vsv per mbo-instelling (DUO)"),
            _optie("Diplomaresultaat per mbo-instelling"),
        ],
    },
]


@pytest.mark.parametrize("mbovraag", _MBO_VARIANTEN)
def test_een_mbo_vraag_zonder_alleen_bij_naast_een_sectorvraag_wordt_afgekeurd(mbovraag):
    melding = _afgekeurd({"vragen": [_UITVAL_SECTOR, mbovraag]}, vraag="Wat is de uitval?")

    assert melding is not None and melding.startswith("Fout: `formulier_voorleggen`")
    assert "vraag 2 geldt alleen voor het mbo" in melding and "`alleen_bij`" in melding and "vraag 1" in melding


@pytest.mark.parametrize("mbovraag", _MBO_VARIANTEN)
def test_met_alleen_bij_op_de_mbo_optie_mag_de_vraag_en_staat_ze_alleen_na_mbo_in_beeld(mbovraag):
    args = {"vragen": [_UITVAL_SECTOR, {**mbovraag, "alleen_bij": {"vraag": 1, "optie": "mbo"}}]}
    assert _afgekeurd(args, vraag="Wat is de uitval?") is None

    form = formulier.maak(modelformulier.vragen(args))
    [_, mbo] = form["vragen"]
    assert mbo["alleen_bij"] == {"vraag": "v1", "optie": "mbo"}
    # In beeld telt de vraag alleen in de tak mbo; bij hbo komt ze niet mee in de antwoorden.
    assert formulier._zichtbaar_bij(form["vragen"], {"v1": "hbo"}) == 1
    assert formulier._zichtbaar_bij(form["vragen"], {"v1": "mbo"}) == 2
    antwoord = formulier.toets(form, {"v1": {"keuze": "hbo"}})
    assert antwoord is not None and [a.sleutel for a in antwoord] == ["v1"]


def test_alleen_bij_op_de_verkeerde_sector_wordt_afgekeurd():
    args = {"vragen": [_UITVAL_SECTOR, {**_MBO_VARIANTEN[0], "alleen_bij": {"vraag": 1, "optie": "hbo"}}]}
    melding = _afgekeurd(args, vraag="Wat is de uitval?")
    assert melding is not None and "vraag 2 geldt alleen voor het mbo" in melding


@pytest.mark.parametrize(
    ("alleen_bij", "in_melding"),
    [
        ({"vraag": 2, "optie": "mbo"}, "eerdere vraag"),
        ({"vraag": 0, "optie": "mbo"}, "eerdere vraag"),
        ({"vraag": "1", "optie": "mbo"}, "eerdere vraag"),
        ({"vraag": 1, "optie": "vo"}, "niet een van de opties van vraag 1"),
        ("mbo", "eerdere vraag"),
    ],
)
def test_een_kapotte_alleen_bij_wordt_afgekeurd(alleen_bij, in_melding):
    args = {"vragen": [_UITVAL_SECTOR, {**_MBO_VARIANTEN[0], "alleen_bij": alleen_bij}]}
    melding = _afgekeurd(args, vraag="Wat is de uitval?")
    assert melding is not None and in_melding in melding


def test_alleen_bij_kent_een_niveau():
    tweede = {**_MBO_VARIANTEN[0], "alleen_bij": {"vraag": 1, "optie": "mbo"}}
    derde = {"vraag": "Welk jaar als begin?", "opties": [_optie("Recent", True), _optie("Lang geleden")]}
    args = {"vragen": [_UITVAL_SECTOR, tweede, {**derde, "alleen_bij": {"vraag": 2, "optie": "Landelijk vsv (CBS)"}}]}
    melding = _afgekeurd(args, vraag="Wat is de uitval?")
    assert melding is not None and "één niveau" in melding


def test_zonder_sectorvraag_mag_een_mbo_vraag_zonder_alleen_bij_als_de_vraag_de_sector_vastlegt():
    """De vraag legt de sector al vast: er is niets te verbergen, en het formulier wordt gewoon gebouwd."""
    args = {"vragen": [_MBO_VARIANTEN[0]]}
    assert _afgekeurd(args, vraag="Wat is de uitval in het mbo?") is None
    assert [v["sleutel"] for v in modelformulier.vragen(args)] == ["v1"]


@pytest.mark.parametrize("mbovraag", _MBO_VARIANTEN)
def test_zonder_sectorvraag_en_zonder_vaste_sector_wordt_een_mbo_vraag_afgekeurd(mbovraag):
    """Leeg profiel, "Wat is de uitval?": zonder sectorvraag stond de mbo-vraag in beeld voor elke gebruiker."""
    melding = _afgekeurd({"vragen": [mbovraag]}, vraag="Wat is de uitval?")

    assert melding is not None and melding.startswith("Fout: `formulier_voorleggen`")
    assert "vraag 1 geldt alleen voor het mbo" in melding and "sectorvraag" in melding and "`alleen_bij`" in melding
    assert "laat de vraag weg" in melding
    # De toets zelf, zonder wat de vraag vastlegt, weigert ook.
    assert isinstance(modelformulier.toets({"vragen": [mbovraag]}), str)


@pytest.mark.parametrize(
    "vraag",
    [
        {"vraag": "Welke cijfers wil je zien?", "opties": [_optie("Per jaar", True), _optie("Bij hbo en wo samen")]},
        {"vraag": "Welke definitie bedoel je (alleen hbo en wo)?", "opties": [_optie("A", True), _optie("B")]},
        {"vraag": "Welke definitie bedoel je (alleen hbo/wo)?", "opties": [_optie("A", True), _optie("B")]},
        {"vraag": "Welke definitie bedoel je (alleen hbo of wo)?", "opties": [_optie("A", True), _optie("B")]},
    ],
)
def test_een_vraag_over_meer_sectoren_is_geen_sectorvoorwaarde(vraag):
    """`alleen_bij` kan maar één optie noemen: een vraag voor hbo en wo samen krijgt geen melding die haar aan het hbo
    alleen zou binden."""
    assert modelformulier.alleen_sector(vraag) is None
    assert _afgekeurd({"vragen": [_UITVAL_SECTOR, vraag]}, vraag="Wat is de uitval?") is None


@pytest.mark.parametrize(
    "tekst",
    [
        "Welke definitie bedoel je, per mbo-instelling of landelijk?",
        "Welke definitie bedoel je bij mbo-instellingen?",
        "Welk niveau bedoel je?",
    ],
)
def test_de_toets_is_smal_een_mbo_woord_zonder_alleen_is_geen_sectorvoorwaarde(tekst):
    vraag = {"vraag": tekst, "opties": [_optie("Landelijk", True), _optie("Per mbo-instelling")]}
    assert _afgekeurd({"vragen": [_UITVAL_SECTOR, vraag]}, vraag="Wat is de uitval?") is None


@pytest.mark.parametrize(
    ("vraag", "sector"),
    [
        ({"vraag": "Welke definitie (alleen mbo)?", "opties": [_optie("A", True), _optie("B")]}, "mbo"),
        (
            {"vraag": "Welke definitie?", "kop": "Alleen voor het hbo", "opties": [_optie("A", True), _optie("B")]},
            "hbo",
        ),
        ({"vraag": "Welke maat?", "opties": [_optie("Vsv bij mbo", True), _optie("B")]}, "mbo"),
        ({"vraag": "Welke maat?", "opties": [_optie("A", True, beschrijving="Alleen bij wo."), _optie("B")]}, "wo"),
        ({"vraag": "Welke maat bij mbo-instellingen?", "opties": [_optie("A", True), _optie("B")]}, None),
    ],
)
def test_alleen_sector_leest_tekst_kop_en_opties(vraag, sector):
    assert modelformulier.alleen_sector(vraag) == sector


def test_de_toolbeschrijving_noemt_alleen_bij():
    # Via JSON: het schema is een geneste dict met gemengde waarden; zo leest de test het zoals het model het krijgt.
    functie = json.loads(json.dumps(modelformulier.SCHEMA))["function"]
    assert "alleen_bij" in functie["description"]
    item = functie["parameters"]["properties"]["vragen"]["items"]["properties"]
    assert set(item["alleen_bij"]["properties"]) == {"vraag", "optie"}
