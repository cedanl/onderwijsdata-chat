"""Het profiel instroom, ho en mbo (#1307): acceptatie uit het issue, in de drie vormen kaal, half gevuld en volledig."""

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
]


@pytest.fixture(autouse=True)
def register(monkeypatch):
    monkeypatch.setattr(module, "get_all", lambda: _REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: _REGISTER)


def _sleutels(vraag: str, settings: dict | None = None) -> list[str]:
    return [k.slot for k in vaste_vragen(vraag, settings)]


# ── Kaal: "Hoeveel instroom?" ─────────────────────────────────────────────────


def test_kaal_geeft_onderwijs_definitie_fase_en_periode():
    kaarten = vaste_vragen("Hoeveel instroom?")
    assert [k.slot for k in kaarten] == ["sector", "definitie", "fase", "definitie_mbo", "periode"]
    assert [k.alleen_bij and k.alleen_bij["optie"] for k in kaarten] == [None, HO, CBS_PER_FASE, MBO, None]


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
            "fase": {"keuze": "Alleen master"},
            "periode": {"keuze": "Laatste beschikbare jaar"},
        },
    )
    assert ho is not None and [a.sleutel for a in ho] == ["sector", "definitie", "fase", "periode"]
    mbo = formulier.toets(
        form, {"sector": {"keuze": MBO}, "definitie_mbo": {"keuze": VMBO_CBS}, "periode": {"anders": "2022/23"}}
    )
    assert mbo is not None and len(mbo) == 3
    assert all(sum(bool(o.get("aanbevolen")) for o in k.opties) == 1 for k in kaarten)


def test_de_regio_valt_af_omdat_er_hoogstens_vier_passen():
    assert "regio" not in _sleutels("Hoeveel instroom?")


# ── Half gevuld ───────────────────────────────────────────────────────────────


def test_met_een_sector_in_de_vraag_valt_de_onderwijsvraag_weg_en_de_voorwaarde_ook():
    kaarten = vaste_vragen("Hoeveel instroom in het hbo?")
    assert [k.slot for k in kaarten] == ["definitie", "fase", "periode", "regio"]
    assert kaarten[0].alleen_bij is None and kaarten[1].alleen_bij == {"vraag": "definitie", "optie": CBS_PER_FASE}


def test_een_instelling_in_de_vraag_legt_sector_en_regio_vast():
    assert _sleutels("Hoeveel instroom heeft de HvA?") == ["definitie", "fase", "periode"]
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
    assert met_ho == ["definitie", "fase", "periode", "regio"]
    assert [s for s in kaal if s not in met_ho] == ["sector", "definitie_mbo"]


def test_een_profiel_met_een_mbo_instelling_geeft_de_mbo_vragen():
    assert _sleutels("Hoeveel instroom?", {"instelling": "ROC van Amsterdam"}) == ["definitie_mbo", "periode"]


def test_een_profiel_met_een_ho_instelling_laat_ook_de_regio_vallen():
    assert _sleutels("Hoeveel instroom?", {"instelling": "Hogeschool van Amsterdam"}) == [
        "definitie",
        "fase",
        "periode",
    ]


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
    assert DUO_ERSTEJAARS.endswith("zonder masters)") and "85422NED" in CBS_PER_FASE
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
