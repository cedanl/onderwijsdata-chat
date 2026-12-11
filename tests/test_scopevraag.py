"""Verduidelijking als slots-controle in code (#348): dezelfde vage vraag, altijd dezelfde eerste stap.

Audit 12: "Hoeveel studenten heeft Utrecht?" gaf de ene run negentien toolaanroepen zonder antwoord
en de andere een goede verduidelijking. Hier beslist code, vóór het model, met opties uit het
register en de catalogus.
"""

import asyncio
import importlib
from unittest.mock import patch

import pytest

from agent import scopevraag as module
from agent.scopevraag import Kaart, maatvraag, plaatsvraag
from agent.vaste_vragen import vaste_vragen
from tools import instelling, scopeprofiel
from tools.schemas import TOOL_GET_ONTSTANE_VACATURES, TOOL_GET_UWV_VACATURES, TOOL_GET_VACATURES


def _eerste_kaart(vraag: str, settings: dict | None = None) -> Kaart | None:
    """Het eerste open slot in het formulier (#1306), of None als code niets vraagt."""
    kaarten = vaste_vragen(vraag, settings)
    return kaarten[0] if kaarten else None


_REGISTER = [
    {"naam": "Hogeschool Utrecht", "type": "hbo", "aliassen": ["HU"]},
    {"naam": "Universiteit Utrecht", "type": "wo", "aliassen": ["UU"]},
    {"naam": "ROC Midden Nederland", "type": "mbo", "aliassen": []},
    {"naam": "Universiteit Twente", "type": "wo", "aliassen": ["UT"]},
    {"naam": "ROC van Twente", "type": "mbo", "aliassen": []},
    {"naam": "Rijksuniversiteit Groningen", "type": "wo", "aliassen": ["RUG"]},
    {"naam": "Hanzehogeschool Groningen", "type": "hbo", "aliassen": ["Hanze"]},
    {"naam": "Aeres Hogeschool", "type": "hbo", "aliassen": []},
    {"naam": "Christelijke Hogeschool Ede", "type": "hbo", "aliassen": ["CHE"]},
    # Merk- en soortwoorden vooraan zijn geen plaats, ook al staan ze in meer namen.
    {"naam": "Aeres MBO", "type": "mbo", "aliassen": []},
    {"naam": "Theologische Universiteit Utrecht", "type": "wo", "aliassen": []},
    {"naam": "Grafisch Lyceum Utrecht", "type": "mbo", "aliassen": []},
    {"naam": "Grafisch Lyceum Rotterdam", "type": "mbo", "aliassen": []},
]
_WOON_UTRECHT = "Studenten die in Utrecht wonen (gemeente of provincie)"


@pytest.fixture(autouse=True)
def register(monkeypatch):
    monkeypatch.setattr(module, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)


# --- scope: plaats of instelling ---------------------------------------------------------


def test_een_telling_bij_een_plaats_vraagt_instelling_of_woonplaats():
    kaart = plaatsvraag("Hoeveel studenten heeft Utrecht?")
    assert kaart is not None and kaart.slot == "scope"
    assert "Utrecht" in kaart.vraag
    assert [o["label"] for o in kaart.opties] == ["Universiteit Utrecht", "Hogeschool Utrecht", _WOON_UTRECHT]


@pytest.mark.parametrize(
    "vraag", ["Hoeveel studenten heeft Utrecht?", "hoeveel studenten heeft utrecht", "Aantal studenten Utrecht 2024/25"]
)
def test_dezelfde_vraag_in_elke_spelling_geeft_dezelfde_kaart(vraag):
    assert _eerste_kaart(vraag) == _eerste_kaart("Hoeveel studenten heeft Utrecht?")


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten heeft de Hogeschool Utrecht?",
        "Hoeveel studenten heeft de HU?",
        "Hoeveel studenten heeft Universiteit Utrecht in 2024/25?",
    ],
)
def test_een_genoemde_instelling_krijgt_geen_scopevraag(vraag):
    assert plaatsvraag(vraag) is None


@pytest.mark.parametrize("profiel", ["Hogeschool Utrecht", "HU", " hogeschool  utrecht "])
def test_het_profiel_bepaalt_de_instelling(profiel):
    assert plaatsvraag("Hoeveel studenten heeft Utrecht?", {"instelling": profiel}) is None


def test_een_profiel_van_elders_beslist_niet():
    kaart = plaatsvraag("Hoeveel studenten heeft Utrecht?", {"instelling": "Aeres Hogeschool"})
    assert kaart is not None


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de hoofdstad van Utrecht?",  # geen telling
        "Hoeveel studenten hebben Utrecht en Groningen?",  # twee gebieden: een vergelijking
        "Hoeveel studenten heeft Nederland?",  # generiek woord, geen plaats
        "Hoeveel studenten hebben de hogescholen?",
        "Hoeveel studenten heeft Ede?",  # maar één instelling: geen keuze tussen instellingen
        "Hoeveel hbo-studenten zijn er landelijk?",
    ],
)
def test_zonder_open_scope_geen_kaart(vraag):
    assert plaatsvraag(vraag) is None


def test_de_eigen_sector_uit_het_profiel_staat_voorop():
    kaart = plaatsvraag("Hoeveel studenten telt Twente?", {"domein": "mbo"})
    assert kaart is not None
    assert [o["label"] for o in kaart.opties][:2] == ["ROC van Twente", "Universiteit Twente"]
    zonder = plaatsvraag("Hoeveel studenten telt Twente?")
    assert zonder is not None
    assert [o["label"] for o in zonder.opties][:2] == ["Universiteit Twente", "ROC van Twente"]


def test_per_sector_de_hoofdinstelling_met_de_kortste_naam():
    """'Universiteit Utrecht' vóór 'Theologische Universiteit Utrecht'; hbo naast wo, niet twee keer wo."""
    kaart = plaatsvraag("Hoeveel studenten heeft Utrecht?")
    assert kaart is not None
    assert [o["label"] for o in kaart.opties][:2] == ["Universiteit Utrecht", "Hogeschool Utrecht"]


@pytest.mark.parametrize("vraag", ["Hoeveel studenten heeft Aeres?", "Hoeveel studenten heeft het Grafisch?"])
def test_een_merk_of_soortwoord_vooraan_is_geen_plaats(vraag):
    assert plaatsvraag(vraag) is None


def test_de_sector_in_de_vraag_beperkt_de_instellingen():
    kaart = plaatsvraag("Hoeveel hbo-studenten telt Utrecht?")
    assert kaart is not None
    assert [o["label"] for o in kaart.opties] == ["Hogeschool Utrecht", _WOON_UTRECHT]
    # Geen mbo-instelling draagt de naam Groningen: dan is Groningen een gebied, geen keuze.
    assert plaatsvraag("Hoeveel mbo-studenten zijn er in Groningen?") is None


_UWV_PROVINCIE = "Hoeveel vacatures in de zorg staan er in de provincie Utrecht volgens UWV?"


@pytest.mark.parametrize(
    "vraag",
    [
        _UWV_PROVINCIE,  # handmatige review 05-11, F6: geen optie dekte vacatures in een provincie
        "Hoeveel vacatures zijn er in Utrecht?",
        "Hoeveel mensen werken in Groningen volgens het UWV?",
        "Wat zegt de arbeidsmarkt over het aantal gediplomeerden in Twente?",
        "Hoeveel beroepen in de zorg telt Utrecht?",
        "Hoeveel studenten wonen in de provincie Utrecht?",  # het gebied staat er al
        "Hoeveel studenten telt de gemeente Groningen?",
    ],
)
def test_een_gebied_of_de_arbeidsmarkt_krijgt_geen_plaatskaart(vraag):
    """Een vraag die de plaats een gebied noemt of over vacatures gaat, gaat niet over een instelling (#953)."""
    assert plaatsvraag(vraag) is None
    kaart = _eerste_kaart(vraag)  # een telvraagprofiel mag wel vragen wat er geteld wordt, maar niet welke 'Utrecht'
    assert kaart is None or kaart.slot != "scope"


@pytest.mark.parametrize(
    "vraag", ["Hoeveel studenten in Utrecht?", "Hoeveel studenten in het hoger beroepsonderwijs in Utrecht?"]
)
def test_een_telling_van_studenten_bij_een_plaats_houdt_de_plaatskaart(vraag):
    """Regressie #953: 'beroepsonderwijs' is een sector, geen arbeidsmarktwoord."""
    kaart = _eerste_kaart(vraag)
    assert kaart is not None and kaart.slot == "scope"
    assert [o["label"] for o in kaart.opties] == ["Universiteit Utrecht", "Hogeschool Utrecht", _WOON_UTRECHT]


def test_een_uwv_vraag_zonder_plaats_laat_de_provinciekaart_aan_het_model():
    """Zonder plaats stelt code geen kaart: het model vraagt de provincie zelf, met formulier_voorleggen."""
    assert _eerste_kaart("Welke beroepsclusters met openstaande vacatures in de zorg noemt UWV?") is None


# Amsterdam heeft in het echte register meer instellingen in de naam; hier een hbo en twee wo.
_AMSTERDAM = [
    {"naam": "Hogeschool van Amsterdam", "type": "hbo", "aliassen": ["HvA"]},
    {"naam": "Universiteit van Amsterdam", "type": "wo", "aliassen": ["UvA"]},
    {"naam": "Vrije Universiteit Amsterdam", "type": "wo", "aliassen": ["VU"]},
]


@pytest.mark.parametrize(
    "vraag",
    [
        "welke hogescholen in utrecht hebben de meeste uitval??",
        "vergelijk de uitval van de hogescholen in utrecht",
        "hoeveel studenten stoppen bij hogescholen in amsterdam",
        "Welke universiteiten in Utrecht hebben de meeste studenten?",
        "Hoeveel studenten hebben de roc's in Twente?",
        "Hoeveel deelnemers hebben de rocs in Twente?",
    ],
)
def test_een_vergelijking_van_alle_instellingen_in_een_plaats_krijgt_geen_plaatskaart(monkeypatch, vraag):
    """De kaart bood één instelling of de woonplaats; de vergelijking van alle hogescholen in de plaats verdween (#1106).
    Een meervoud (hogescholen, universiteiten, roc's) noemt het soort instelling al: het model krijgt de vraag zelf."""
    register = [*_REGISTER, *_AMSTERDAM]
    monkeypatch.setattr(module, "get_all", lambda: register)
    monkeypatch.setattr(instelling, "get_all", lambda: register)
    assert plaatsvraag(vraag) is None
    kaart = _eerste_kaart(vraag)
    assert kaart is None or kaart.slot != "scope"


@pytest.mark.parametrize(
    "vraag", ["Hoeveel studenten heeft Utrecht?", "Hoeveel studenten heeft de hogeschool in Utrecht?"]
)
def test_zonder_meervoud_blijft_de_plaatskaart(vraag):
    """Regressie #953: een telling bij een plaats, of één instelling van een soort, houdt de kaart."""
    kaart = plaatsvraag(vraag)
    assert kaart is not None and kaart.slot == "scope"


_ROTTERDAM = [
    {"naam": "Hogeschool Rotterdam", "type": "hbo", "aliassen": ["HR"]},
    {"naam": "Erasmus Universiteit Rotterdam", "type": "wo", "aliassen": ["EUR"]},
]
_NF_ROTTERDAM = "Welke hbo-opleidingen in Rotterdam hebben een numerus fixus en hoeveel plaatsen hebben ze?"


@pytest.fixture
def met_rotterdam(monkeypatch):
    register = [*_REGISTER, *_ROTTERDAM]
    monkeypatch.setattr(module, "get_all", lambda: register)
    monkeypatch.setattr(instelling, "get_all", lambda: register)


def test_een_vraag_over_opleidingen_in_een_plaats_biedt_de_opleidingen_van_alle_instellingen(met_rotterdam):
    """#1605: de kaart bood alleen Hogeschool Rotterdam of de woonplaats; het antwoord liet de andere hbo-instellingen
    met een vestiging in Rotterdam weg. Nu staan de opleidingen in de plaats (alle instellingen) voorop, als aanbevolen
    optie, en gaat het label als plaatsfilter naar het model."""
    kaart = plaatsvraag(_NF_ROTTERDAM)
    assert kaart is not None and kaart.slot == "scope"
    labels = [o["label"] for o in kaart.opties]
    assert labels == ["Opleidingen met een vestiging in Rotterdam (alle instellingen)", "Hogeschool Rotterdam"]
    assert kaart.opties[0]["beschrijving"] == "Ook van instellingen zonder 'Rotterdam' in hun naam."
    assert not any("wonen" in label for label in labels)
    assert kaart.kop == "Instelling of plaats"
    # Het label is wat het model leest; de beschrijving van `plaats` in het schema noemt het.
    from tools.schemas import SCHEMA_GET_STUDIEKEUZE

    plaats = SCHEMA_GET_STUDIEKEUZE["function"]["parameters"]["properties"]["plaats"]["description"]
    assert "Opleidingen met een vestiging in <plaats> (alle instellingen)" in plaats
    assert module.opleidingen_in("<plaats>") in plaats


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoe tevreden zijn studenten over de opleidingen in Rotterdam?",
        "Wat zijn de toelatingseisen van opleidingen in Rotterdam? Hoeveel profielen tellen?",
        "Hoeveel opleidingen met loting zijn er in Rotterdam?",
    ],
)
def test_ook_tevredenheid_toelating_en_loting_zijn_een_vraag_over_opleidingen(met_rotterdam, vraag):
    kaart = plaatsvraag(vraag)
    assert kaart is not None
    assert kaart.opties[0]["label"] == "Opleidingen met een vestiging in Rotterdam (alle instellingen)"


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten volgen een opleiding in Rotterdam?",
        "Hoeveel hbo-studenten zitten op een opleiding in Rotterdam?",
        "Hoeveel eerstejaars hebben de opleidingen in Rotterdam?",
        "Wat is de instroom in opleidingen in Rotterdam?",
    ],
)
def test_een_telling_van_studenten_bij_een_opleiding_houdt_de_kaart_van_nu(met_rotterdam, vraag):
    """#1605 raakt de telling niet (#953): wie studenten telt, kiest een instelling of de woonplaats."""
    kaart = plaatsvraag(vraag)
    assert kaart is not None
    labels = [o["label"] for o in kaart.opties]
    assert labels[-1] == "Studenten die in Rotterdam wonen (gemeente of provincie)"
    assert not any(label.startswith("Opleidingen met een vestiging") for label in labels)


def test_een_opleidingsvraag_zonder_aantal_krijgt_geen_plaatskaart(met_rotterdam):
    """De plaatskaart komt alleen bij een vraag naar een aantal (`_MAAT`), ook bij een vraag over opleidingen; zo staat
    het in docs/databronnen.md ("Plaats") en het changelogfragment."""
    assert plaatsvraag("Welke hbo-opleidingen in Rotterdam hebben een numerus fixus?") is None
    assert plaatsvraag(_NF_ROTTERDAM) is not None


def test_de_telling_bij_utrecht_houdt_haar_kaart_naast_de_opleidingsvraag(met_rotterdam):
    """Regressie #953 met het uitgebreide register: "Hoeveel studenten heeft Utrecht?" krijgt dezelfde kaart."""
    kaart = plaatsvraag("Hoeveel studenten heeft Utrecht?")
    assert kaart is not None and kaart.kop is None
    assert [o["label"] for o in kaart.opties] == ["Universiteit Utrecht", "Hogeschool Utrecht", _WOON_UTRECHT]


def test_zonder_register_geen_scopevraag(monkeypatch):
    def offline():
        raise OSError("geen DUO-download")

    monkeypatch.setattr(module, "get_all", offline)
    monkeypatch.setattr(instelling, "get_all", offline)
    assert plaatsvraag("Hoeveel studenten heeft Utrecht?") is None


# --- maat: een thema zonder maat -----------------------------------------------------------

_CATALOGUS = [
    {"_cbs_id": "11111NED", "bron": "Studenten; welzijn en studiedruk", "tags": ["welzijn"], "samenvatting": "Kort."},
    {
        "_cbs_id": "22222NED",
        "bron": "Welzijn van studenten; regio",
        "tags": ["welzijn", "studenten"],
        "samenvatting": "x" * 200,
    },
    {"_cbs_id": "33333NED", "bron": "Arbeidsmarkt; vacatures", "tags": ["arbeidsmarkt"]},
    # Raakt maar één term: de kaart uit code eist dat elke term raakt (de tool laat in een volzin één volstaan).
    {"_cbs_id": "44444NED", "bron": "Thuiswonende studenten", "tags": ["studenten"]},
]


def _met_catalogus(records):
    return patch("tools.catalog._cbs", return_value=records), patch("tools.catalog._rio_duo", return_value=[])


def test_een_thema_zonder_maat_vraagt_de_maat_uit_de_catalogus():
    a, b = _met_catalogus(_CATALOGUS)
    with a, b:
        kaart = maatvraag("Welzijn van studenten?")
    assert kaart is not None and kaart.slot == "maat"
    assert kaart.vraag == "Welke maat bedoel je bij 'Welzijn van studenten'?"
    per_label = {o["label"]: o for o in kaart.opties}
    # De volgorde is die van de catalogusranking; welke records meedoen, is de eis.
    assert set(per_label) == {"Studenten; welzijn en studiedruk", "Welzijn van studenten; regio"}
    assert per_label["Studenten; welzijn en studiedruk"]["beschrijving"] == "Kort."
    assert (
        "beschrijving" not in per_label["Welzijn van studenten; regio"]
    )  # een lange samenvatting hoort niet op een knop


def test_een_vo_contextoptie_op_de_maatkaart_draagt_het_etiket():
    """Elke plek die een VO_CONTEXT-bron noemt, zegt dat het vo-context voor vervolgonderwijs is (#597, punt 4)."""
    records = [
        {"id": "85422NED", "titel": "Hbo en wo; vooropleiding eerstejaars", "samenvatting": None},
        {
            "id": "85566NED",
            "titel": "Vo; doorstroom en uitstroom",
            "samenvatting": None,
            "context": scopeprofiel.VO_CONTEXT_ETIKET,
        },
    ]
    with patch("tools.catalog.kandidaten", return_value=records):
        kaart = maatvraag("Aansluiting vo-hbo?")

    assert kaart is not None
    assert [o["label"] for o in kaart.opties] == [
        "Hbo en wo; vooropleiding eerstejaars",
        "Vo; doorstroom en uitstroom, vo-context voor vervolgonderwijs",
    ]


def test_minder_dan_twee_records_is_geen_kaart():
    a, b = _met_catalogus(_CATALOGUS[:1])
    with a, b:
        assert maatvraag("welzijn van studenten") is None


@pytest.mark.parametrize("vraag", ["Hoeveel studenten heeft de HU?", "instroom hbo", "studentenwelzijn 2024"])
def test_een_vraag_met_maat_of_getal_krijgt_geen_maatkaart(vraag):
    a, b = _met_catalogus(_CATALOGUS)
    with a, b:
        assert maatvraag(vraag) is None


def test_scopevraag_kiest_eerst_de_scope_en_dan_de_maat():
    a, b = _met_catalogus(_CATALOGUS)
    with a, b:
        scope, maat = _eerste_kaart("Hoeveel studenten heeft Utrecht?"), _eerste_kaart("welzijn van studenten")
        assert scope is not None and scope.slot == "scope"
        assert maat is not None and maat.slot == "maat"
        kaart = _eerste_kaart("Hoeveel studenten heeft de HU?")  # de instelling staat er: geen scope, geen maat
        assert kaart is None or kaart.slot not in {"scope", "maat"}


# --- de beurt: de kaart komt vóór het model ---------------------------------------------------


def _beurt(vraag: str, session: dict) -> tuple[str, list[dict], list[dict]]:
    run_module = importlib.import_module("agent.run")
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    async def geen_model(*args, **kwargs):
        raise AssertionError("het model is aangeroepen")

    messages = [{"role": "user", "content": vraag}]
    with (
        patch.object(run_module, "tool_loop", geen_model),
        patch.object(run_module, "build_system", lambda *a, **k: []),
    ):
        tekst = asyncio.run(run_module.run(messages, session, emit))
    return tekst, events, messages


def test_de_beurt_stelt_de_kaart_zonder_het_model():
    session = {"chat_settings": {}, "clarify_rondes": 0}
    tekst, events, messages = _beurt("Hoeveel studenten heeft Utrecht?", session)
    assert tekst == ""
    assert [e["type"] for e in events] == ["clarification"]
    assert [o["label"] for o in events[0]["vragen"][0]["opties"]] == [
        "Universiteit Utrecht",
        "Hogeschool Utrecht",
        _WOON_UTRECHT,
    ]
    assert session["_clarified"] is True
    assert messages[-1]["role"] == "assistant" and events[0]["vragen"][0]["vraag"] in messages[-1]["content"]


def test_een_vaag_kort_thema_krijgt_de_maatkaart_zonder_het_model():
    """De maatkaart in de beurt, op een vaste catalogus: niet afhankelijk van de gepinde riodata."""
    session = {"chat_settings": {}, "clarify_rondes": 0}
    a, b = _met_catalogus(_CATALOGUS)
    with a, b:
        tekst, events, messages = _beurt("welzijn van studenten", session)
    assert tekst == ""
    assert [e["type"] for e in events] == ["clarification"]
    assert events[0]["vragen"][0]["vraag"] == "Welke maat bedoel je bij 'welzijn van studenten'?"
    assert {o["label"] for o in events[0]["vragen"][0]["opties"]} == {
        "Studenten; welzijn en studiedruk",
        "Welzijn van studenten; regio",
    }
    assert session["_clarified"] is True
    assert messages[-1]["role"] == "assistant" and events[0]["vragen"][0]["vraag"] in messages[-1]["content"]


def test_de_uwv_vraag_over_een_provincie_gaat_naar_het_model_met_de_uwv_tool():
    """F6 (#953): geen plaatskaart vóór het model, en de UWV-tool staat in de toolset van de beurt.

    Het vacatureprofiel staat hier uit: "volgens UWV" zonder historische aanwijzing is een actuele vraag en krijgt
    eerst het formulier met de CBS-definities (#1299, de test hieronder). De plaatsvraag draait wel."""
    run_module = importlib.import_module("agent.run")
    gezien: dict = {}
    events: list[dict] = []

    async def model(messages, **kwargs):
        gezien["tools"] = [t["function"]["name"] for t in kwargs["tools"]]
        raise AssertionError("het model is aangeroepen")

    async def emit(event):
        events.append(event)

    session = {"chat_settings": {}, "clarify_rondes": 0}
    with (
        patch.object(run_module, "tool_loop", model),
        patch.object(run_module, "build_system", lambda *a, **k: []),
        patch("agent.vaste_vragen.profielvragen", lambda *a, **k: []),
        pytest.raises(AssertionError, match="het model is aangeroepen"),
    ):
        asyncio.run(run_module.run([{"role": "user", "content": _UWV_PROVINCIE}], session, emit))
    assert "clarification" not in [e["type"] for e in events]
    assert TOOL_GET_UWV_VACATURES in gezien["tools"]


def test_een_actuele_uwv_vraag_over_een_provincie_krijgt_het_vacatureformulier_zonder_plaatskaart():
    """#1299: het woord UWV alleen maakt geen archiefvraag; code vraagt de CBS-uitsplitsing en -periode, niet welke
    'Utrecht' (#953)."""
    session = {"chat_settings": {}, "clarify_rondes": 0}
    tekst, events, _ = _beurt(_UWV_PROVINCIE, session)
    assert tekst == ""
    [formulier] = events
    assert formulier["type"] == "clarification"
    assert [v["sleutel"] for v in formulier["vragen"]] == ["uitsplitsing_stand", "periode_stand"]


@pytest.mark.parametrize("vraag", ["Hoeveel vacatures zijn er in Gelderland?", "Hoeveel vacatures zijn er in Arnhem?"])
def test_een_vacaturevraag_gaat_naar_het_model_met_de_actuele_vacaturetools(vraag):
    """#1226: get_vacatures (CBS, actueel) staat naast het UWV-archief in de toolset. Zonder de vragen van het
    vacaturesprofiel (#1308): het model hoort over de toolset te beslissen, niet over een formulier."""
    run_module = importlib.import_module("agent.run")
    gezien: dict = {}
    events: list[dict] = []

    async def model(messages, **kwargs):
        gezien["tools"] = [t["function"]["name"] for t in kwargs["tools"]]
        raise AssertionError("het model is aangeroepen")

    async def emit(event):
        events.append(event)

    session = {"chat_settings": {}, "clarify_rondes": 0}
    with (
        patch.object(run_module, "tool_loop", model),
        patch.object(run_module, "vaste_vragen", lambda *a, **k: []),
        patch.object(run_module, "build_system", lambda *a, **k: []),
        pytest.raises(AssertionError, match="het model is aangeroepen"),
    ):
        asyncio.run(run_module.run([{"role": "user", "content": vraag}], session, emit))
    assert {TOOL_GET_VACATURES, TOOL_GET_ONTSTANE_VACATURES, TOOL_GET_UWV_VACATURES} <= set(gezien["tools"])
    # De actuele tool staat vóór het archief: het model leest de toolset van boven naar beneden.
    assert gezien["tools"].index(TOOL_GET_VACATURES) < gezien["tools"].index(TOOL_GET_UWV_VACATURES)


def test_alle_open_slots_komen_samen_in_een_formulier():
    """#1306: plaats en definitie in één formulier, in de vaste volgorde, niet als twee kaarten na elkaar."""
    session: dict = {"chat_settings": {}, "clarify_rondes": 0}
    tekst, events, messages = _beurt("Hoeveel instroom heeft Utrecht in het hbo?", session)
    assert tekst == ""
    [formulier] = events
    assert formulier["type"] == "clarification" and formulier["vast"] is True
    assert [v["sleutel"] for v in formulier["vragen"]] == ["scope", "definitie", "periode"]
    assert all(sum(o.get("aanbevolen", False) for o in v["opties"]) == 1 for v in formulier["vragen"])
    assert session["clarify_formulier"]["id"] == formulier["id"]
    assert all(v["vraag"] in messages[-1]["content"] for v in formulier["vragen"])


def test_na_een_beantwoord_formulier_vraagt_code_niets_meer():
    session = {"chat_settings": {}, "clarify_rondes": 1}
    with (
        patch.object(
            importlib.import_module("agent.run"), "vaste_vragen", side_effect=AssertionError("tweede formulier")
        ),
        pytest.raises(AssertionError, match="het model is aangeroepen"),
    ):
        _beurt("Hoeveel studenten heeft Utrecht?", session)


def test_de_kaart_is_een_kaart_zoals_de_tool_hem_geeft():
    kaart = Kaart("scope", "Over welke 'Utrecht' gaat je vraag?", [{"label": "a"}, {"label": "b"}])
    assert 2 <= len(kaart.opties) <= 3 and all("label" in o for o in kaart.opties)
