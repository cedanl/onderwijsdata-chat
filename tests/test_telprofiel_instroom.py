"""Het profiel instroom, ho en mbo (#1307): acceptatie uit het issue, in de drie vormen kaal, half gevuld en volledig.

#1355: de definitievraag kiest alleen de definitie ("Eerstejaars ho" of "Ook masters"); landelijk of per
instelling is de regio, of volgt uit het profiel, en de beschrijving van elke definitie zegt vóór de keuze of ze per
instelling kan. Er is geen aparte fasevraag meer.
"""

import pytest

from agent import formulier
from agent import scopevraag as module
from agent.gespreksafbakening import Gespreksafbakening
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
        "Hoeveel eerstejaars had de HvA in 2025?",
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
    # Eerstejaars legt de fase vast, de provincie de regio, het vorige antwoord de schooljaren: niets meer te vragen.
    assert sleutels == []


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
