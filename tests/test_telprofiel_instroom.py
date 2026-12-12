"""Het profiel instroom, ho en mbo (#1307): acceptatie uit het issue, in de drie vormen kaal, half gevuld en volledig.

#1355: de definitievraag kiest alleen de definitie ("Eerstejaars ho" of "Ook masters"); landelijk of per
instelling is de regio, of volgt uit het profiel, en de beschrijving van elke definitie zegt vóór de keuze of ze per
instelling kan. Er is geen aparte fasevraag meer.
"""

import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from agent import formulier, formulierroute
from agent import scopevraag as module
from agent.gespreksafbakening import Gespreksafbakening
from agent.loop import ToolCall
from agent.telprofielen import profielvragen
from agent.telprofielen.bepaald import HO, MBO
from agent.telprofielen.instroom import ALLE_MBO, CBS_PER_FASE, DUO_ERSTEJAARS, VMBO_CBS, VMBO_DUO
from agent.vaste_vragen import vaste_vragen
from tools import instelling

_REGISTER = [
    {"naam": "Hogeschool van Amsterdam", "type": "hbo", "aliassen": ["HvA"]},
    {"naam": "Universiteit Leiden", "type": "wo", "aliassen": []},
    {"naam": "ROC van Amsterdam", "type": "mbo", "aliassen": ["ROCvA"]},
    {"naam": "Rijksuniversiteit Groningen", "type": "wo", "aliassen": ["RUG"]},
    {"naam": "Albeda", "type": "mbo", "aliassen": []},
]
_RUG = {"instelling": "Rijksuniversiteit Groningen"}
_ALBEDA = {"instelling": "Albeda"}


@pytest.fixture(autouse=True)
def register(monkeypatch):
    monkeypatch.setattr(module, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)


def _sleutels(vraag: str, settings: dict | None = None) -> list[str]:
    return [k.slot for k in vaste_vragen(vraag, settings)]


# ── Kaal: "Hoeveel instroom?" ─────────────────────────────────────────────────


def test_kaal_geeft_onderwijs_definitie_periode_en_regio():
    kaarten = vaste_vragen("Hoeveel instroom?")
    assert [k.slot for k in kaarten] == ["sector", "definitie", "definitie_mbo", "periode", "regio"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, MBO, None, None]


def test_kaal_is_in_twee_runs_woordelijk_gelijk():
    assert vaste_vragen("Hoeveel instroom?") == vaste_vragen("Hoeveel instroom?")


def test_kaal_heeft_hoogstens_vier_vragen_tegelijk_zichtbaar_en_een_aanbevolen_optie_per_vraag():
    kaarten = vaste_vragen("Hoeveel instroom?")
    form = formulier.maak(
        [formulier.vraag(k.slot, k.vraag, k.opties, kop=k.kop, alleen_bij=k.alleen_bij) for k in kaarten]
    )
    ho = formulier.toets(
        form,
        {
            "sector": {"keuze": HO},
            "definitie": {"keuze": CBS_PER_FASE},
            "periode": {"keuze": "Laatste beschikbare jaar"},
            "regio": {"keuze": "Landelijk"},
        },
    )
    assert ho is not None and [a.sleutel for a in ho] == ["sector", "definitie", "periode", "regio"]
    mbo = formulier.toets(
        form,
        {
            "sector": {"keuze": MBO},
            "definitie_mbo": {"keuze": VMBO_CBS},
            "periode": {"anders": "2022/23"},
            "regio": {"keuze": "Landelijk"},
        },
    )
    assert mbo is not None and len(mbo) == 4
    assert all(sum(bool(o.get("aanbevolen")) for o in k.opties) == 1 for k in kaarten)


def test_de_regio_is_een_vraag_en_geen_aanname_van_het_model():
    """#1355: landelijk of per instelling kwam door een aanname van het model; nu staat de regio in het formulier."""
    assert "regio" in _sleutels("Hoeveel instroom?")
    assert (
        formulier.max_zichtbaar(
            formulier.maak(
                [
                    formulier.vraag(k.slot, k.vraag, k.opties, kop=k.kop, alleen_bij=k.alleen_bij)
                    for k in vaste_vragen("Hoeveel instroom?")
                ]
            )["vragen"]
        )
        <= 4
    )


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_met_een_sector_in_de_vraag_valt_de_onderwijsvraag_weg_en_de_voorwaarde_ook():
    kaarten = vaste_vragen("Hoeveel instroom in het hbo?")
    assert [k.slot for k in kaarten] == ["definitie", "periode", "regio"]
    assert all(k.alleen_bij is None for k in kaarten)


def test_een_instelling_in_de_vraag_legt_sector_en_regio_vast():
    assert _sleutels("Hoeveel instroom heeft de HvA?") == ["definitie", "periode"]
    assert _sleutels("Hoeveel instroom heeft ROC van Amsterdam?") == ["definitie_mbo", "periode"]


def test_een_periode_in_de_vraag_valt_weg():
    assert "periode" not in _sleutels("Hoeveel instroom dit jaar?")
    assert "periode" not in _sleutels("Hoeveel instroom was er in 2023/24?")
    assert "periode" not in _sleutels("Hoe ontwikkelt de instroom van het hbo zich de laatste jaren?")


def test_een_fase_in_de_vraag_laat_definitie_en_fase_weg():
    assert _sleutels("Hoeveel instroom in de bachelor van het hbo?") == ["periode", "regio"]


def test_het_mbo_in_de_vraag_toont_alleen_de_mbo_vragen():
    kaarten = vaste_vragen("Wat is de instroom in het mbo?")
    assert [k.slot for k in kaarten] == ["definitie_mbo", "periode", "regio"]
    assert [o["label"] for o in kaarten[0].opties] == [VMBO_CBS, VMBO_DUO, ALLE_MBO]
    assert kaarten[0].alleen_bij is None


def test_de_mbo_definitie_biedt_naast_de_vmbo_opties_de_hele_instroom():
    """Alle nieuwe mbo-studenten, elke vooropleiding: DUO per instelling, landelijk op te tellen (#1353)."""
    [kaart] = [k for k in vaste_vragen("Wat is de instroom in het mbo?") if k.slot == "definitie_mbo"]
    opties = {o["label"]: o for o in kaart.opties}
    assert VMBO_CBS in opties and VMBO_DUO in opties
    beschrijving = opties[ALLE_MBO]["beschrijving"]
    assert "elke vooropleiding" in beschrijving and "per instelling" in beschrijving and "landelijk" in beschrijving
    assert sum(bool(o.get("aanbevolen")) for o in kaart.opties) == 1


# ── Volledig ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel nieuwe eerstejaars bachelor had de HvA in 2023/24?",
        "Wat is de landelijke instroom in masteropleidingen in het wo in 2024?",
    ],
)
def test_een_volledig_afgebakende_vraag_krijgt_geen_formulier(vraag):
    assert vaste_vragen(vraag) == []


def test_alleen_een_open_regio_is_ook_een_vraag():
    """De regio is een dimensie als elke andere: staat ze als enige open, dan is ze het hele formulier."""
    assert _sleutels("Wat is de instroom in masteropleidingen in het wo in 2024?") == ["regio"]


# ── Met een gevuld profiel ────────────────────────────────────────────────────


def test_een_profiel_met_een_sector_laat_precies_de_onderwijsvraag_vallen():
    kaal = _sleutels("Hoeveel instroom?")
    met_ho = _sleutels("Hoeveel instroom?", {"domein": "hbo"})
    assert met_ho == ["definitie", "periode", "regio"]
    assert [s for s in kaal if s not in met_ho] == ["sector", "definitie_mbo"]


def test_een_profiel_met_een_mbo_instelling_geeft_de_mbo_vragen():
    assert _sleutels("Hoeveel instroom?", {"instelling": "ROC van Amsterdam"}) == ["definitie_mbo", "periode"]


def test_een_profiel_met_een_ho_instelling_laat_ook_de_regio_vallen():
    assert _sleutels("Hoeveel instroom?", {"instelling": "Hogeschool van Amsterdam"}) == ["definitie", "periode"]


# ── Herkenning ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "vraag",
    ["Hoeveel instroom?", "Hoeveel instromers had het hoger onderwijs?", "Hoeveel nieuwe studenten zijn er?"],
)
def test_het_profiel_herkent_instroom(vraag):
    assert profielvragen(vraag) is not None


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten heeft de HvA?",
        "Hoe gaat het met het mbo?",
        "Hoeveel vacatures zijn er?",
        "Waarom daalt de instroom van het hbo?",  # een waarom-vraag zoekt een verklaring (#1049)
        "Wat zegt dataset 85422NED over instroom?",
    ],
)
def test_een_andere_vraag_krijgt_het_instroomprofiel_niet(vraag):
    kaarten = vaste_vragen(vraag)
    assert "definitie" not in [k.slot for k in kaarten] and "definitie_mbo" not in [k.slot for k in kaarten]


def test_elke_optie_heeft_een_uniek_label_en_een_beschrijving_waar_ze_iets_te_kiezen_geeft():
    for kaart in vaste_vragen("Hoeveel instroom?"):
        labels = [o["label"] for o in kaart.opties]
        assert len(labels) == len(set(labels)) and len(labels) >= 2
    for kaart in vaste_vragen("Hoeveel instroom?"):
        if kaart.slot in {"definitie", "definitie_mbo"}:
            assert all(o.get("beschrijving") for o in kaart.opties)


def test_de_labels_van_de_definitie_zijn_de_vaste_namen_van_de_bronnen():
    assert (DUO_ERSTEJAARS, CBS_PER_FASE) == ("Eerstejaars ho", "Ook masters")
    assert "85569NED" in VMBO_CBS and "DUO" in VMBO_DUO


# ── In een gesprek: wat het vorige antwoord vastlegde (#1353) ─────────────────

_VESTIGINGEN = "In welke provincie liggen de vestigingen met de meeste eerstejaars ingeschrevenen?"
# Het antwoord over eerstejaars hbo in de techniek, CBS landelijk, zes schooljaren (cb3040f1).
_HBO_TECHNIEK = Gespreksafbakening(
    vraag="Hoe komt het dat het aantal eerstejaars in de techniek daalt?",
    sectoren=frozenset({"hbo"}),
    perioden=(2019, 2020, 2021, 2022, 2023, 2024),
    waarden=("Hbo", "Techniek"),
)


def test_een_vervolgvraag_vraagt_het_onderwijs_en_de_mbo_definitie_niet_opnieuw():
    # Zonder gesprek (zoals vóór #1353): de onderwijsvraag, en bij "Mbo" de definitie uit het vmbo.
    assert {"sector", "definitie_mbo"} <= set(_sleutels(_VESTIGINGEN))

    sleutels = [k.slot for k in vaste_vragen(_VESTIGINGEN, None, _HBO_TECHNIEK)]

    assert "sector" not in sleutels and "definitie_mbo" not in sleutels
    # De provincie legt de regio vast, het vorige antwoord de schooljaren. "Eerstejaars" legt de definitie niet vast
    # (#1598): het vorige antwoord koos er geen, dus alleen de definitievraag blijft.
    assert sleutels == ["definitie"]


def test_een_vervolgvraag_houdt_de_instelling_en_de_keuzes_van_het_vorige_formulier():
    vorige = Gespreksafbakening(
        vraag="Hoeveel instroom heeft ROC van Amsterdam? Instroom: Uit het vmbo, landelijk (CBS 85569NED)",
        keuzes=(VMBO_CBS, "Laatste beschikbare jaar"),
        sectoren=frozenset({"mbo"}),
        instellingen=("ROC van Amsterdam",),
    )

    assert vaste_vragen("Hoeveel instroom was er?", None, vorige) == []


def test_de_woorden_van_de_vraag_gaan_voor_het_vorige_antwoord():
    """Noemt de vraag ander onderwijs, dan geldt dat: de mbo-vragen zoals in een nieuw gesprek, zonder onderwijsvraag."""
    sleutels = [k.slot for k in vaste_vragen("Wat is de instroom in het mbo?", None, _HBO_TECHNIEK)]

    assert sleutels[0] == "definitie_mbo" and "sector" not in sleutels and "definitie" not in sleutels


def test_een_nieuw_gesprek_en_een_elliptisch_vervolg_werken_als_voorheen():
    """Een lege sessie geeft geen vorige afbakening; "En in het mbo?" kent geen telprofiel: met of zonder gesprek
    dezelfde kaarten, en geen onderwijs- of definitievraag."""
    assert vaste_vragen(_VESTIGINGEN, None, None) == vaste_vragen(_VESTIGINGEN)
    assert vaste_vragen("Hoeveel instroom?", {}, None) == vaste_vragen("Hoeveel instroom?")
    elliptisch = vaste_vragen("En in het mbo?", None, _HBO_TECHNIEK)
    assert elliptisch == vaste_vragen("En in het mbo?")
    assert not {"sector", "definitie", "definitie_mbo"} & {k.slot for k in elliptisch}


# ── #1355: definitie en landelijk-of-per-instelling gescheiden ────────────────


def _kaart(vraag: str, slot: str, settings: dict | None = None):
    return next(k for k in vaste_vragen(vraag, settings) if k.slot == slot)


def test_wo_profiel_labels_noemen_alleen_de_definitie_en_de_beschrijving_zegt_landelijk():
    kaarten = vaste_vragen("Wat is de instroom?", _RUG)
    definitie = next(k for k in kaarten if k.slot == "definitie")
    labels = [o["label"] for o in definitie.opties]
    assert labels == [DUO_ERSTEJAARS, CBS_PER_FASE]
    for label in labels:
        assert "landelijk" not in label.lower() and "per instelling" not in label.lower()
    beschrijving = {o["label"]: o["beschrijving"] for o in definitie.opties}
    assert "alleen landelijk, niet per instelling" in beschrijving[CBS_PER_FASE].lower()
    assert "per instelling" in beschrijving[DUO_ERSTEJAARS]
    # Het profiel legt de instelling vast: geen regiovraag, en geen fasevraag na "Ook masters".
    assert [k.slot for k in kaarten] == ["definitie", "periode"]
    assert not any("Alleen master" in o["label"] for k in kaarten for o in k.opties)


def test_ook_masters_krijgt_geen_fasevraag_erachter():
    kaarten = vaste_vragen("Hoeveel instroom?")
    assert "fase" not in [k.slot for k in kaarten]
    assert all(not k.alleen_bij or k.alleen_bij["optie"] != CBS_PER_FASE for k in kaarten)


def test_elke_optie_zonder_instellingsniveau_zegt_dat_voor_de_keuze():
    """CBS 85422NED en CBS 85569NED tellen alleen landelijk; de DUO-opties zeggen dat ze per instelling tellen."""
    ho = {o["label"]: o["beschrijving"] for o in _kaart("Wat is de instroom in het hbo?", "definitie").opties}
    mbo = {o["label"]: o["beschrijving"] for o in _kaart("Wat is de instroom in het mbo?", "definitie_mbo").opties}
    assert "alleen landelijk, niet per instelling" in ho[CBS_PER_FASE].lower()
    assert "alleen landelijk, niet per instelling" in mbo[VMBO_CBS].lower()
    for beschrijving in (ho[DUO_ERSTEJAARS], mbo[VMBO_DUO], mbo[ALLE_MBO]):
        assert "per instelling" in beschrijving


def test_mbo_profiel_heeft_de_hele_instroom_per_instelling_en_beveelt_die_aan():
    kaarten = vaste_vragen("Wat is de instroom?", _ALBEDA)
    assert [k.slot for k in kaarten] == ["definitie_mbo", "periode"]
    opties = {o["label"]: o for o in kaarten[0].opties}
    assert {VMBO_CBS, VMBO_DUO, ALLE_MBO} == set(opties)
    assert opties[ALLE_MBO].get("aanbevolen") is True
    assert sum(bool(o.get("aanbevolen")) for o in opties.values()) == 1


def test_zonder_mbo_instelling_blijft_de_vmbo_telling_aanbevolen():
    [kaart] = [k for k in vaste_vragen("Wat is de instroom in het mbo?") if k.slot == "definitie_mbo"]
    assert next(o for o in kaart.opties if o.get("aanbevolen"))["label"] == VMBO_CBS
    assert ALLE_MBO in [o["label"] for o in kaart.opties]


@pytest.mark.parametrize("settings", [_RUG, _ALBEDA], ids=["RUG", "Albeda"])
def test_instroom_hbo_2024_is_voor_elk_profiel_dezelfde_definitievraag(settings):
    """#1355: "Instroom hbo 2024" gaf bij RUG een formulier en bij Albeda niet (de vraag noemt hbo, het profiel mbo)."""
    kaarten = vaste_vragen("Instroom hbo 2024", settings)
    assert [k.slot for k in kaarten] == ["definitie"]
    assert [o["label"] for o in kaarten[0].opties] == [DUO_ERSTEJAARS, CBS_PER_FASE]


def test_instroom_hbo_2024_is_voor_beide_profielen_woordelijk_gelijk():
    assert vaste_vragen("Instroom hbo 2024", _RUG) == vaste_vragen("Instroom hbo 2024", _ALBEDA)


def test_een_vraag_die_de_definitie_noemt_krijgt_geen_definitievraag():
    assert vaste_vragen("Hoeveel eerstejaars bachelor hbo in 2024?", _ALBEDA) == []


# ── #1448: eerstejaars ho is niet alleen bachelor in het hbo ──────────────────


@pytest.mark.parametrize(
    ("vraag", "settings"),
    [("Wat is de instroom?", _RUG), ("Wat is de instroom in het hbo?", None)],
    ids=["wo", "hbo"],
)
def test_de_duo_optie_belooft_geen_alleen_bachelor_en_noemt_de_associate_degree(vraag, settings):
    optie = next(o for o in _kaart(vraag, "definitie", settings).opties if o["label"] == DUO_ERSTEJAARS)
    assert "bachelor" not in optie["label"].lower()
    beschrijving = optie["beschrijving"]
    assert "in het wo alleen bachelor" in beschrijving
    assert "hbo bachelor en associate degree" in beschrijving
    assert "alleen bachelor" not in beschrijving.replace("in het wo alleen bachelor", "")


# ── #1450: "ingestroomd" en "lerenden" ───────────────────────────────────────


def test_lerenden_ingestroomd_geeft_dezelfde_vragen_als_wat_is_de_instroom():
    ingestroomd = vaste_vragen("Hoeveel lerenden zijn er ingestroomd?", _ALBEDA)
    assert [k.slot for k in ingestroomd] == ["definitie_mbo", "periode"]
    assert ingestroomd == vaste_vragen("Wat is de instroom?", _ALBEDA)


# ── #1568: na de keuze volgt de beurt de definitie ───────────────────────────
# Live (#1331): "Hoeveel instroom?" met de aanbevolen opties (Hoger onderwijs, Eerstejaars ho, Laatste beschikbare jaar,
# Landelijk) gaf drie keer CBS 85422NED/85421NED, bachelor en master samen: de andere optie. Code legt de route vast.

_KEUZES_LANDELIJK = f"Hoeveel instroom? Onderwijs: {HO}\nInstroom: {DUO_ERSTEJAARS}\nPeriode: Laatste beschikbare jaar\nRegio: Landelijk"
_KEUZES_MASTERS = (
    f"Hoeveel instroom? Onderwijs: {HO}\nInstroom: {CBS_PER_FASE}\nPeriode: Laatste beschikbare jaar\nRegio: Landelijk"
)


run_module = importlib.import_module("agent.run")


def _cbs(tabel: str) -> ToolCall:
    args = {"dataset_id": tabel, "selectie": {"dimensies": {}}}
    return ToolCall("c1", "get_cbs_data", json.dumps(args), args)


def test_eerstejaars_ho_landelijk_krijgt_duo_p02ho1ejrs_opgeteld_en_geen_cbs():
    route = formulierroute.route(_KEUZES_LANDELIJK, {})
    assert route is not None
    assert route.bron == "p02ho1ejrs"
    assert route.tools == ("get_duo_data", "query_data")
    assert route.geweigerd == {"85422NED", "85421NED"}
    assert "p02ho1ejrs" in route.stuurtekst and "landelijk" in route.stuurtekst
    assert "Zeg niet dat masters meetellen" in route.stuurtekst
    for tabel in ("85422NED", "cbs:85421NED", "85422ned"):
        melding = formulierroute.weigering(route, _cbs(tabel))
        assert melding is not None and melding.startswith("Geweigerd") and "p02ho1ejrs" in melding
    # Andere tools en andere tabellen lopen gewoon.
    assert formulierroute.weigering(route, _cbs("85423NED")) is None


def test_eerstejaars_ho_per_instelling_gaat_via_get_maat():
    gekozen = f"Hoeveel instroom? Instroom: {DUO_ERSTEJAARS}\nPeriode: Laatste beschikbare jaar"
    route = formulierroute.route(gekozen, {"instelling": "Hogeschool van Amsterdam"})
    assert route is not None and route.bron == "p02ho1ejrs" and route.tools == ("get_maat",)
    assert "eerstejaars_ho" in route.stuurtekst and route.geweigerd == {"85422NED", "85421NED"}

    per_instelling = _KEUZES_LANDELIJK.replace("Regio: Landelijk", "Regio: Per instelling")
    route = formulierroute.route(per_instelling, {})
    assert route is not None and route.tools == ("get_maat",)


def test_ook_masters_blijft_cbs_85422ned():
    route = formulierroute.route(_KEUZES_MASTERS, {})
    assert route is not None and route.bron == "85422NED" and route.tools == ("get_cbs_data",)
    assert route.geweigerd == frozenset()
    assert formulierroute.weigering(route, _cbs("85422NED")) is None


def test_zonder_keuze_voor_een_definitie_geen_route():
    assert formulierroute.route(f"Hoeveel instroom? Onderwijs: {MBO}\nInstroom: {ALLE_MBO}", {}) is None
    # "Eerstejaars ho" is een label, geen woorddeel: "eerstejaars hoger onderwijs" kiest niets.
    assert formulierroute.route("Hoeveel Eerstejaars hoger onderwijs landelijk?", {}) is None


# Live: "Hoeveel instroom in het hbo?" met "Eerstejaars ho" en "Landelijk" gaf het getal van hbo en wo samen: de route
# zei "het hoofdgetal is hbo en wo samen", ook als de vraag één sector noemde.

_EEN_SECTOR = "Instroom: {definitie}\nPeriode: Laatste beschikbare jaar\nRegio: {regio}"


@pytest.mark.parametrize("regio", ["Landelijk", "Per provincie van de instelling"])
@pytest.mark.parametrize(
    ("vraag", "sector", "andere"),
    [("Hoeveel instroom in het hbo?", "hbo", "wo"), ("Hoeveel eerstejaars in het wo?", "wo", "hbo")],
)
def test_eerstejaars_ho_met_een_sector_in_de_vraag_telt_alleen_die_sector(regio, vraag, sector, andere):
    gekozen = f"{vraag} {_EEN_SECTOR.format(definitie=DUO_ERSTEJAARS, regio=regio)}"
    route = formulierroute.route(gekozen, {})
    assert route is not None and route.bron == "p02ho1ejrs" and route.tools == ("get_duo_data", "query_data")
    tekst = route.stuurtekst
    assert "hbo en wo samen" not in tekst
    assert f"het bestand van het {sector}" in tekst and f"het hoofdgetal is het {sector}" in tekst
    assert f"van het {andere}" not in tekst and f"het hoofdgetal is het {andere}" not in tekst
    assert route.geweigerd == {"85422NED", "85421NED"}
    assert ("per provincie van de instelling" in tekst) == (regio != "Landelijk")


@pytest.mark.parametrize(
    "vraag",
    [
        f"Hoeveel instroom? Onderwijs: {HO}",  # de keuze noemt hbo en wo
        "Hoeveel instroom in het hbo en het wo?",
        "Hoeveel instroom in het hoger onderwijs?",
    ],
)
def test_eerstejaars_ho_zonder_een_sector_of_met_beide_blijft_hbo_en_wo_samen(vraag):
    for regio in ("Landelijk", "Per provincie van de instelling"):
        route = formulierroute.route(f"{vraag} {_EEN_SECTOR.format(definitie=DUO_ERSTEJAARS, regio=regio)}", {})
        assert route is not None
        assert "een bestand van het hbo en een van het wo" in route.stuurtekst
        assert "het hoofdgetal is hbo en wo samen" in route.stuurtekst


def test_eerstejaars_ho_zonder_sector_volgt_niet_het_domein_van_het_profiel():
    gekozen = f"Hoeveel instroom? {_EEN_SECTOR.format(definitie=DUO_ERSTEJAARS, regio='Landelijk')}"
    route = formulierroute.route(gekozen, {"domein": "hbo"})
    assert route is not None and "het hoofdgetal is hbo en wo samen" in route.stuurtekst


def test_de_beurt_na_het_formulier_krijgt_de_route_en_weigert_cbs():
    """De keten in `run`: de beurtinstructie noemt de route, en de toolloop weigert CBS 85422NED."""
    meegegeven: dict = {}

    async def nep_loop(history, **kwargs):
        meegegeven.update(kwargs)
        return SimpleNamespace(aborted="tools")

    async def emit(_event):
        pass

    berichten = [
        {"role": "user", "content": "Hoeveel instroom?"},
        {"role": "assistant", "content": ""},
        {"role": "user", "content": _KEUZES_LANDELIJK.removeprefix("Hoeveel instroom? ")},
    ]
    sessie = {"clarify_rondes": 1, "clarify_keuzes": [HO, DUO_ERSTEJAARS, "Laatste beschikbare jaar", "Landelijk"]}
    with (
        patch("prompts.instellingsprofiel", return_value=None),
        patch.object(run_module, "tool_loop", nep_loop),
        patch.object(run_module, "vaste_vragen", lambda *a, **k: []),
    ):
        asyncio.run(run_module.run(berichten, session=sessie, emit=emit))

    beurt = meegegeven["system"][0]["content"][-1]["text"]
    assert f'"{DUO_ERSTEJAARS}"' in beurt and "p02ho1ejrs" in beurt
    weiger = meegegeven["weiger"]
    assert weiger is not None
    assert "Geweigerd" in weiger(_cbs("85422NED"), [])
    assert weiger(_cbs("85423NED"), []) is None


# ── #1598: "eerstejaars" legt de definitie niet vast ─────────────────────────
# Live: "Hoeveel eerstejaars in het wo?" (leeg profiel) kreeg geen definitievraag, want "eerstejaars" telde als fase. Het
# antwoord gaf CBS 85422NED met masters (71.500), terwijl de app "Eerstejaars ho" (DUO, 46.209) aanbeveelt.


def test_eerstejaars_alleen_laat_de_definitievraag_staan():
    kaarten = vaste_vragen("Hoeveel eerstejaars in het wo?")
    assert [k.slot for k in kaarten] == ["definitie", "periode", "regio"]
    definitie = kaarten[0]
    assert [o["label"] for o in definitie.opties] == [DUO_ERSTEJAARS, CBS_PER_FASE]
    assert next(o for o in definitie.opties if o.get("aanbevolen"))["label"] == DUO_ERSTEJAARS


def test_eerstejaars_bij_een_ho_instelling_vraagt_de_definitie_met_duo_aanbevolen():
    """De HvA telt per instelling: de definitievraag staat er, en alleen "Eerstejaars ho" (DUO) telt per instelling."""
    kaarten = vaste_vragen("Hoeveel eerstejaars had de HvA in 2025?")
    assert [k.slot for k in kaarten] == ["definitie"]
    opties = {o["label"]: o for o in kaarten[0].opties}
    assert opties[DUO_ERSTEJAARS].get("aanbevolen") is True
    assert "alleen landelijk, niet per instelling" in opties[CBS_PER_FASE]["beschrijving"].lower()


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel eerstejaars bachelor in het wo?",
        "Hoeveel nieuwe eerstejaars bachelor in het hbo?",
        "Hoeveel eerstejaars master in het wo?",
        "Hoeveel eerstejaars master in het hbo?",
        "Wat is de instroom in masteropleidingen in het wo?",
    ],
)
def test_een_fase_naast_eerstejaars_legt_de_definitie_nog_vast(vraag):
    """Geen regressie van #1448: bachelor of master legt de definitie vast, eerstejaars alleen niet."""
    assert "definitie" not in _sleutels(vraag)


@pytest.mark.parametrize(
    ("definitie", "bron", "tools"),
    [(DUO_ERSTEJAARS, "p02ho1ejrs", ("get_duo_data", "query_data")), (CBS_PER_FASE, "85422NED", ("get_cbs_data",))],
)
def test_eerstejaars_in_het_wo_volgt_na_de_keuze_de_gekozen_definitie(definitie, bron, tools):
    gekozen = f"Hoeveel eerstejaars in het wo? {_EEN_SECTOR.format(definitie=definitie, regio='Landelijk')}"
    route = formulierroute.route(gekozen, {})
    assert route is not None and route.bron == bron and route.tools == tools
    if definitie == DUO_ERSTEJAARS:
        assert route.geweigerd == {"85422NED", "85421NED"}


# De eval-cases van #1598 (tests/e2e/evaluations.json) volgen de code: hun vraag geeft wel of niet de slot definitie, zodat
# de case niet los van het gedrag kan driften.
_EVALS = {
    ev["label"]: ev
    for ev in json.loads((Path(__file__).parent / "e2e" / "evaluations.json").read_text(encoding="utf-8"))[
        "evaluations"
    ]
}


def test_de_eval_eerstejaars_wo_vraagt_de_definitie_zoals_de_code():
    ev = _EVALS["eerstejaars-wo-definitievraag"]
    assert "definitie" in ev["expected"]["formulier"]["sleutels"]
    assert "definitie" in _sleutels(ev["message"])


def test_de_eval_eerstejaars_bachelor_vraagt_de_definitie_niet_zoals_de_code():
    ev = _EVALS["eerstejaars-bachelor-legt-definitie-vast"]
    assert ev["expected"]["formulier"] == {"zonder_sleutels": ["definitie"]}
    assert "definitie" not in _sleutels(ev["message"])
