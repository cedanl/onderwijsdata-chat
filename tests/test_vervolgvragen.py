"""Vervolgvragen onder een data-antwoord komen uit de catalogus, getoetst in code (#364).

Code biedt ze aan onder elk gewoon antwoord met data, zonder keuze van het model (#539): voorbeeldvragen
van de datasets die de beurt laadde, alleen als de chat ze kan beantwoorden.
"""

import asyncio
import importlib
import json
import logging
import re

import pandas as pd
import pytest

from agent import gespreksafbakening, vervolgvragen
from agent.budget import DEELANTWOORD
from agent.citaties import citaties
from agent.gespreksafbakening import Gespreksafbakening
from agent.loop import LoopResult
from agent.meetwaarden import eenheden
from agent.niet_meegeteld import KOP as NIET_KOP
from agent.niet_meegeteld import NIET_MEEGETELD
from agent.probleem import INGEHOUDEN, Probleem, hard
from agent.scopevraag import Kaart
from agent.stream import StreamResult
from agent.vaste_antwoorden import WEIGER_ANTWOORD
from tools import catalog, cbs, scopeprofiel, store
from tools.ho_markers import noemt_ho, opent_vo_context
from tools.store import KeyMeta


def _niet_meegeteld(dataset: str) -> str:
    """De regel die een DUO-telling krijgt (#743), als eigen alinea direct onder de kernzin (#1536)."""
    return f"\n\n{NIET_KOP} {NIET_MEEGETELD[dataset]}."


run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")
# De echte, gecachte toets; tests die hem vervangen, mogen zijn cache niet meenemen.
_TOETS = vervolgvragen._beantwoordbaar


def beantwoordbare_vragen() -> dict[str, tuple[str, ...]]:
    """Per dataset in de catalogus: de voorbeeldvragen die `kies` als vervolgvraag zou aanbieden (#828).

    Dezelfde toets als `kies` per geladen dataset doet (`vervolgvragen._beantwoordbaar`), over de hele catalogus.
    """
    return {d: vragen for d in catalog.voorbeeldvragen() if (vragen := vervolgvragen._beantwoordbaar(d))}


@pytest.fixture(autouse=True)
def _zonder_instellingsregister(monkeypatch):
    # Het register bouwt uit DUO-downloads; een vraag die een instelling noemt, zoekt anders eerst in RIO (#334).
    monkeypatch.setattr("tools.instelling.genoemde_namen", lambda vraag: set())
    _TOETS.cache_clear()
    yield
    _TOETS.cache_clear()


# --- de getoetste lijst, op een eigen catalogus ---

_GOED = "Hoeveel gediplomeerden telt het hbo per studierichting?"
_CBS = [
    {
        "_cbs_id": "90001NED",
        "leverancier": "CBS",
        "bron": "Gediplomeerden hbo naar studierichting",
        "voorbeeldvragen": [
            _GOED,
            "Hoe verschilt het aantal gediplomeerden per geslacht?",
            "Hoeveel gediplomeerden zijn er in mijn regio?",
            "Hoeveel gediplomeerden heeft onze instelling?",
            "Hoeveel gediplomeerden telt elk DIPLOMATYPE?",
            "Hoeveel gediplomeerden per soort (HBO_BACHELOR)?",
            "Welke gediplomeerden hebben een lege eindeStudieDatum?",
            "Hoeveel hbo-gediplomeerden hadden een havo-diploma?",
        ],
    },
    {
        "_cbs_id": "90002NED",
        "leverancier": "CBS",
        "bron": "Promoties wo per vakgebied",
        "voorbeeldvragen": ["Welke vakgebieden leveren de meeste promoties?"],
    },
    # Een oudere tabel over hetzelfde: search_catalog zet het archief achter de actieve tabel.
    {
        "_cbs_id": "70001ned",
        "leverancier": "CBS",
        "_archief": True,
        "bron": "Promoties (archief)",
        "voorbeeldvragen": ["Hoeveel promoties waren er per vakgebied?"],
    },
]
_RIO_DUO = [
    {
        "_ckan_id": "duo-eerstejaars",
        "leverancier": "DUO",
        "bron": "Eerstejaars ho per instelling",
        "voorbeeldvragen": [
            "Welke instellingen trekken de meeste eerstejaars?",
            "Hoeveel BO-opleidingen hebben eerstejaars?",
            "Hoe groeit het aantal eerstejaars in het voortgezet onderwijs?",
        ],
    },
    {
        "_rio_resource": "aangeboden-opleidingen",
        "leverancier": "RIO",
        "bron": "Aangeboden opleidingen (RIO)",
        "voorbeeldvragen": [
            "Welke instellingen bieden een opleiding verpleegkunde aan?",
            "Hoeveel opleidingen verpleegkunde worden er aangeboden?",
        ],
    },
    # Wel in het profiel, maar niet op te halen: geen datatool, of alleen een PDF.
    {"_ckan_id": "sbb-kwalificaties", "leverancier": "SBB", "voorbeeldvragen": ["Welke kwalificaties zijn erkend?"]},
    {
        "_ckan_id": "duo-changelog",
        "leverancier": "DUO",
        "_resources": [{"naam": "changelog", "format": "PDF"}],
        "voorbeeldvragen": ["Wat veranderde er in de changelog?"],
    },
]
# Buiten het profiel: staat in de volledige inventaris, niet in de lijst waar de chat mee werkt.
_BUITEN_PROFIEL = {
    "_ckan_id": "po-leerlingen",
    "leverancier": "DUO",
    "bron": "Leerlingen basisscholen",
    "voorbeeldvragen": ["Welke instellingen hebben de meeste leerlingen?"],
}


@pytest.fixture
def eigen_catalogus(monkeypatch):
    monkeypatch.setattr(catalog, "_cbs", lambda: _CBS)
    monkeypatch.setattr(catalog, "_rio_duo", lambda: _RIO_DUO)
    monkeypatch.setattr(catalog, "_rio_duo_alles", lambda: [*_RIO_DUO, _BUITEN_PROFIEL])


def test_een_gewone_vraag_over_de_eigen_dataset_blijft(eigen_catalogus):
    assert beantwoordbare_vragen()["90001NED"] == (
        _GOED,
        "Hoe verschilt het aantal gediplomeerden per geslacht?",
    )


@pytest.mark.parametrize(
    "vraag",
    ["Hoeveel gediplomeerden zijn er in mijn regio?", "Hoeveel gediplomeerden heeft onze instelling?"],
)
def test_een_vraag_in_de_eerste_persoon_valt_af(eigen_catalogus, vraag):
    assert vraag not in beantwoordbare_vragen()["90001NED"]


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel gediplomeerden telt elk DIPLOMATYPE?",
        "Hoeveel gediplomeerden per soort (HBO_BACHELOR)?",
        "Welke gediplomeerden hebben een lege eindeStudieDatum?",
    ],
)
def test_een_vraag_met_een_ruwe_veldnaam_valt_af(eigen_catalogus, vraag):
    assert vraag not in beantwoordbare_vragen()["90001NED"]


@pytest.mark.parametrize(
    "vraag",
    [
        "Sinds wanneer is de opleiding met code C0001 erkend?",  # een code
        "Welke gediplomeerden hebben geen studie_richting?",  # een veldnaam in kleine letters
        "Hoe verhouden de opleidingsfasen zich tot de erkenningen via de sub-resource?",  # een API-term
    ],
)
def test_een_vraag_met_een_code_of_technische_term_valt_af(vraag):
    assert not vervolgvragen._leesbaar(vraag)


@pytest.mark.parametrize(
    "vraag",
    ["Hoe verhoudt dit zich tot andere jaren of regio's?", "Welke uitschieters zijn er te zien in de data?"],
)
def test_een_sjabloonvraag_die_naar_het_antwoord_wijst_valt_af(vraag):
    # Als knop, los van het antwoord erboven, zegt "dit" of "de data" niets.
    assert not vervolgvragen._leesbaar(vraag)


def test_een_vraag_die_een_dataset_bij_zijn_id_noemt_valt_af(eigen_catalogus):
    assert not vervolgvragen._leesbaar("Welke instellingen staan in aangeboden-opleidingen?")
    assert not vervolgvragen._leesbaar("Welke cijfers staan in 90001NED?")
    assert vervolgvragen._leesbaar("Welke instellingen bieden een opleiding verpleegkunde aan?")


def test_een_dataset_id_dat_een_gewoon_woord_is_telt_niet():
    # In de echte catalogus is "opleidingen" een RIO-register: dat woord mag in een vraag staan.
    vraag = "Welke opleidingen zijn ooit opgeheven?"
    assert "opleidingen" in catalog.genoemde_datasets(vraag)

    assert vervolgvragen._leesbaar(vraag)


def test_een_vraag_over_po_so_of_vo_valt_af(eigen_catalogus):
    vragen = beantwoordbare_vragen()
    assert "Hoeveel hbo-gediplomeerden hadden een havo-diploma?" not in vragen["90001NED"]
    assert vragen["duo-eerstejaars"] == ("Welke instellingen trekken de meeste eerstejaars?",)


# Een vo-contextrecord (epic #554) laat een vraag over vo toe als ze ook hoger onderwijs noemt (#558) of over
# doorstroom uit het vo naar vervolgonderwijs gaat (#877).
_HO_VRAAG = "Verschilt de doorstroom van HAVO naar hbo naar herkomst?"  # hbo is de ho-marker; havo niet (#597)
_DOORSTROOMVRAAG = "Waar gaan havo-leerlingen heen na hun diploma?"
_ZONDER_HO = "Hoeveel VO-leerlingen stromen door naar de havo?"  # doorstroom binnen het vo


def _contextrecord(dataset_id: str) -> dict:
    """Een synthetisch catalogusrecord met dit ID: CBS als het ID er zo uitziet, anders DUO."""
    cbs = re.fullmatch(r"\d+NED", dataset_id, re.IGNORECASE)
    return {
        "_cbs_id" if cbs else "_ckan_id": dataset_id,
        "leverancier": "CBS" if cbs else "DUO",
        "bron": "Slagingspercentage vo naar herkomst en doorstroom",
        "voorbeeldvragen": [_HO_VRAAG, _DOORSTROOMVRAAG, _ZONDER_HO],
    }


@pytest.fixture(params=sorted(scopeprofiel.VO_CONTEXT))
def contextcatalogus(request, monkeypatch) -> str:
    """De eigen catalogus plus één vo-contextrecord; geeft zijn ID."""
    record = _contextrecord(request.param)
    cbs = "_cbs_id" in record
    monkeypatch.setattr(catalog, "_cbs", lambda: [*_CBS, record] if cbs else _CBS)
    monkeypatch.setattr(catalog, "_rio_duo", lambda: _RIO_DUO if cbs else [*_RIO_DUO, record])
    monkeypatch.setattr(catalog, "_rio_duo_alles", lambda: [*catalog._rio_duo(), _BUITEN_PROFIEL])
    return request.param


def test_een_contextrecord_houdt_een_vo_vraag_die_ho_noemt(contextcatalogus):
    assert scopeprofiel.is_vo_context(contextcatalogus)
    assert scopeprofiel.PO_SO_VO.search(_HO_VRAAG) and noemt_ho(_HO_VRAAG)
    assert scopeprofiel.PO_SO_VO.search(_DOORSTROOMVRAAG) and not noemt_ho(_DOORSTROOMVRAAG)

    assert beantwoordbare_vragen()[contextcatalogus] == (_HO_VRAAG, _DOORSTROOMVRAAG)


def test_een_contextrecord_laat_een_vo_vraag_zonder_ho_marker_vallen(contextcatalogus):
    assert scopeprofiel.PO_SO_VO.search(_ZONDER_HO) and not opent_vo_context(_ZONDER_HO)

    assert not vervolgvragen._leesbaar(_ZONDER_HO, contextcatalogus)
    assert _ZONDER_HO not in beantwoordbare_vragen().get(contextcatalogus, ())


def test_een_contextrecord_maakt_een_andere_vraag_niet_leesbaar(contextcatalogus):
    # Eerste persoon en veldnamen vallen ook bij een contextrecord af.
    assert not vervolgvragen._leesbaar("Wat is het slagingspercentage voor VWO in mijn regio?", contextcatalogus)
    assert not vervolgvragen._leesbaar("Hoeveel havo-leerlingen per ONDERWIJSNIVEAU?", contextcatalogus)


def test_buiten_de_contextrecords_blijft_een_vo_vraag_met_ho_marker_vallen(contextcatalogus):
    vraag = "Hoeveel hbo-gediplomeerden hadden een havo-diploma?"
    assert noemt_ho(vraag) and not scopeprofiel.is_vo_context("90001NED")

    assert not vervolgvragen._leesbaar(vraag)
    assert not vervolgvragen._leesbaar(vraag, "90001NED")
    assert vraag not in beantwoordbare_vragen()["90001NED"]


def test_een_aantal_uit_een_rio_register_valt_af(eigen_catalogus):
    # get_rio_data levert één pagina en geen totaal (#170).
    assert beantwoordbare_vragen()["aangeboden-opleidingen"] == (
        "Welke instellingen bieden een opleiding verpleegkunde aan?",
    )


def test_een_vraag_die_haar_dataset_niet_terugvindt_valt_af(eigen_catalogus):
    vraag = "Hoeveel promoties waren er per vakgebied?"
    treffers = [t.get("_cbs_id") for t in json.loads(catalog.search_catalog(vraag))["kandidaten"]]
    assert "90002NED" in treffers and "70001ned" not in treffers

    assert "70001ned" not in beantwoordbare_vragen()


def test_alleen_datasets_die_de_chat_kan_ophalen(eigen_catalogus):
    datasets = beantwoordbare_vragen()
    assert {"sbb-kwalificaties", "duo-changelog", "po-leerlingen"}.isdisjoint(datasets)
    assert not catalog.opvraagbaar("sbb-kwalificaties")
    assert not catalog.opvraagbaar("duo-changelog")
    assert not catalog.opvraagbaar("po-leerlingen")
    assert catalog.opvraagbaar("duo-eerstejaars")


def test_toetsen_laat_geen_zoekregels_in_het_log(eigen_catalogus, caplog):
    with caplog.at_level(logging.DEBUG, logger="tools.catalog"):
        beantwoordbare_vragen()
        assert not [r for r in caplog.records if r.name == "tools.catalog"]

        catalog.search_catalog("promoties vakgebied")  # een zoekactie van het model logt wel
    assert any(r.message.startswith("search_catalog ") for r in caplog.records)


# --- een maat die de dataset niet heeft (#1629) ---

# De DUO-catalogus geeft de bestanden met gediplomeerden deze vraag mee, maar ze tellen alleen diploma's: er is geen
# instroomcohort en dus geen rendement per opleiding. Als knop liep ze uit op een weigering.
_RENDEMENTVRAAG = "Welke opleidingen kennen het hoogste diplomarendement?"
_GEDIPLOMEERDEN_MBO = "gediplomeerde-mbo-studenten"


def test_een_voorbeeldvraag_naar_een_maat_die_de_dataset_mist_valt_af():
    assert _RENDEMENTVRAAG in catalog.voorbeeldvragen()[_GEDIPLOMEERDEN_MBO]
    assert vervolgvragen.vraagt_ontbrekende_maat(_RENDEMENTVRAAG, _GEDIPLOMEERDEN_MBO)
    assert _RENDEMENTVRAAG not in vervolgvragen._beantwoordbaar(_GEDIPLOMEERDEN_MBO)


def test_een_maat_die_de_dataset_wel_heeft_blijft():
    assert not vervolgvragen.vraagt_ontbrekende_maat("Hoeveel diploma's haalden mbo-studenten?", _GEDIPLOMEERDEN_MBO)
    assert not vervolgvragen.vraagt_ontbrekende_maat(_RENDEMENTVRAAG, "duo-eerstejaars")


def test_onder_een_antwoord_op_gediplomeerde_mbo_studenten_geen_knop_naar_rendement_of_ranglijst():
    steps = [("get_duo_data", _laad(f"duo:{_GEDIPLOMEERDEN_MBO}:0", _GEDIPLOMEERDEN_MBO))]
    afbakening = Gespreksafbakening(
        vraag="Hoe heeft het aantal gediplomeerden van ROC van Amsterdam zich de afgelopen jaren ontwikkeld?",
        sectoren=frozenset({"mbo"}),
        instellingen=("ROC van Amsterdam",),
    )

    for knoppen in (
        vervolgvragen.kies(steps, "Hoeveel gediplomeerden?", []),
        vervolgvragen.kies(steps, afbakening.vraag, [], afbakening=afbakening),
    ):
        assert not [k for k in knoppen if re.search(r"rendement|ranglijst|hoogste", k, re.IGNORECASE)], knoppen


def test_ook_de_ho_gediplomeerden_houden_geen_knop_naar_een_rendement():
    # p04hogdipl telt net zo alleen diploma's per jaar, zonder instroomcohort; de catalogus geeft het bestand twee
    # vragen naar een diplomarendement mee. Een vraag naar het aantal diploma's blijft.
    vragen = catalog.voorbeeldvragen()["p04hogdipl"]
    rendement = [v for v in vragen if "rendement" in v]
    assert len(rendement) == 2, vragen

    assert not set(rendement) & set(vervolgvragen._beantwoordbaar("p04hogdipl"))
    assert all(vervolgvragen.vraagt_ontbrekende_maat(v, "p04hogdipl") for v in rendement)
    assert not vervolgvragen.vraagt_ontbrekende_maat(
        "Hoeveel diploma's werden per sector en jaar uitgereikt?", "p04hogdipl"
    )


# --- de keuze voor één beurt ---


def _laad(key: str, dataset: str, bron: str = "duo") -> str:
    store.put(key, pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron=bron, dataset=dataset))
    return json.dumps({"data_key": key})


@pytest.fixture
def vaste_lijst(monkeypatch):
    lijst = {
        "duo-a": ("A1?", "A2?", "A3?"),
        "duo-b": ("B1?", "B2?"),
    }
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    return lijst


def test_de_datasets_van_een_beurt_komen_uit_de_laadkey_van_elke_stap():
    laad = _laad("duo:duo-a:0", "duo-a")
    store.put("q1", pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron="duo", dataset="duo-a", afgeleid_van="duo:duo-a:0"))
    steps = [
        ("search_catalog", json.dumps({"status": "candidates", "kandidaten": [{"_ckan_id": "duo-b"}]})),
        ("get_duo_data", laad),
        ("query_data", json.dumps({"data_key": "q1"})),
        ("get_cbs_data", _laad("cbs:90001NED", "90001NED", "cbs")),
    ]

    assert vervolgvragen.datasets_van(steps) == ["duo-a", "90001NED"]


def test_kies_om_en_om_per_dataset_en_hoogstens_drie(vaste_lijst):
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a")), ("get_duo_data", _laad("duo:duo-b:0", "duo-b"))]

    assert vervolgvragen.kies(steps, "Iets anders?", []) == ["A1?", "B1?", "A2?"]


def test_kies_niet_de_gestelde_vraag_en_niet_wat_al_aangeboden_is(vaste_lijst):
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    assert vervolgvragen.kies(steps, "  a1? ", ["A2?"]) == ["A3?"]


def test_kies_zonder_geladen_dataset_niets(vaste_lijst):
    assert (
        vervolgvragen.kies(
            [("search_catalog", json.dumps({"status": "candidates", "kandidaten": [{"_ckan_id": "duo-a"}]}))],
            "Vraag?",
            [],
        )
        == []
    )


# --- uit de vraagcontext (#615): zelfde maat, ander schooljaar, ontwikkeling; dan pas de dataset ---

_JAREN = (2019, 2020, 2021, 2022, 2023, 2024)
_META = KeyMeta(bron="cbs", dataset="85354NED", schooljaren=_JAREN, kolomtitels={"MboStudenten_1": "Mbo studenten"})


def _cite(
    selectie="Geslacht: Vrouwen · Niveau: Totaal · Perioden: 2021/'22", maat="MboStudenten_1", eenheid="Aantal", **extra
):
    return {
        "getal": "248.930",
        "vastgesteld": True,
        "maat": maat,
        "eenheid": eenheid,
        "selectie": selectie,
        "data_key": "cbs:85354NED:x",
        **extra,
    }


def test_contextvragen_zelfde_maat_en_selectie_nieuwste_jaar_en_ontwikkeling():
    assert vervolgvragen.kandidaten_uit_context([_cite()], lambda key: _META) == [
        "Hoeveel mbo studenten (vrouwen) waren er in 2024/25?",
        "Hoe ontwikkelde het aantal mbo studenten (vrouwen) zich van 2019/20 tot en met 2024/25?",
    ]


def test_contextvragen_zonder_selectie_en_bij_een_percentage():
    cite = _cite(selectie="Perioden: 2024/'25", maat="AandeelVrouwen_2", eenheid="%")
    meta = KeyMeta(bron="cbs", dataset="x", schooljaren=_JAREN, kolomtitels={"AandeelVrouwen_2": "Aandeel vrouwen"})
    assert vervolgvragen.kandidaten_uit_context([cite], lambda key: meta) == [
        "Hoe hoog was aandeel vrouwen in 2023/24?",
        "Hoe ontwikkelde aandeel vrouwen zich van 2019/20 tot en met 2024/25?",
    ]


def test_contextvragen_slaan_een_jaar_over_dat_het_antwoord_al_noemt_en_een_reeks_die_er_al_staat():
    alle = " · ".join(f"Perioden: {j}/'{(j + 1) % 100:02d}" for j in _JAREN)
    assert vervolgvragen.kandidaten_uit_context([_cite(selectie=alle)], lambda key: _META) == []
    twee = KeyMeta(bron="cbs", dataset="x", schooljaren=(2023, 2024), kolomtitels={"MboStudenten_1": "Mbo studenten"})
    assert vervolgvragen.kandidaten_uit_context([_cite(selectie="Perioden: 2023/'24")], lambda key: twee) == [
        "Hoeveel mbo studenten waren er in 2024/25?",
    ]


@pytest.mark.parametrize(
    ("cites", "meta"),
    [
        pytest.param(
            [_cite(maat="AANTAL")],
            KeyMeta(bron="duo", dataset="p", schooljaren=_JAREN),
            id="maat zonder leesbare titel",
        ),
        pytest.param(
            [_cite()],
            KeyMeta(bron="cbs", dataset="x", schooljaren=(2024,), kolomtitels={"MboStudenten_1": "Mbo studenten"}),
            id="één schooljaar",
        ),
        pytest.param([_cite()], None, id="bron niet meer in de store"),
        pytest.param([_cite(vastgesteld=False)], _META, id="getal zonder herkomst"),
        pytest.param([], _META, id="geen citaties"),
    ],
)
def test_zonder_bruikbare_context_geen_contextvragen(cites, meta):
    assert vervolgvragen.kandidaten_uit_context(cites, lambda key: meta) == []


def test_kies_zet_de_contextvragen_voor_de_datasetvraag(vaste_lijst, monkeypatch):
    monkeypatch.setattr(
        vervolgvragen, "uit_vraagcontext", lambda steps, tekst: ["Context 1?", "Context 2?"] if tekst else []
    )
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]
    assert vervolgvragen.kies(steps, "Vraag?", [], tekst="Antwoord.") == ["Context 1?", "Context 2?", "A1?"]
    # Zonder tekst (of zonder context): alles uit de dataset, zoals voorheen.
    assert vervolgvragen.kies(steps, "Vraag?", []) == ["A1?", "A2?", "A3?"]
    # Wat al aangeboden is, ook niet als contextvraag.
    assert vervolgvragen.kies(steps, "Vraag?", ["context 1?"], tekst="Antwoord.") == ["Context 2?", "A1?", "A2?"]


def test_contextvragen_uit_een_echt_antwoord_via_de_citaties():
    store.put("cbs:85354NED:c7", pd.DataFrame({"Perioden": ["2021SJ00"], "MboStudenten_1": [248930]}), _META)
    stap = json.dumps(
        {
            "data_key": "cbs:85354NED:c7",
            "totaal_rijen": 1,
            "preview": [{"Perioden": "2021SJ00", "MboStudenten_1": 248930}],
        }
    )
    vragen = vervolgvragen.uit_vraagcontext(
        [("get_cbs_data", stap)], "Er waren 248.930 vrouwelijke mbo-studenten in 2021/22."
    )
    assert vragen and all("mbo studenten" in v for v in vragen)


# --- periodestatus, alle citaties en de eenheid van get_maat (#1080, #1081, #1082) ---

_TOT_2025 = KeyMeta(
    bron="cbs", dataset="85354NED", schooljaren=(*_JAREN, 2025), kolomtitels={"MboStudenten_1": "Mbo-studenten"}
)


@pytest.mark.parametrize(
    "selectie",
    [
        "Perioden: 2025/'26 · Periodestatus: Voorlopig",
        "Perioden_label: 2025/'26 · Periodestatus: Voorlopig",
        "Perioden: 2025/'26 · Perioden_label: 2025/'26 · Periodestatus: Voorlopig",
    ],
)
def test_de_periodestatus_is_geen_onderwerpdeel(selectie):
    assert vervolgvragen._selectiedelen(selectie) == ({2025}, [])


def test_een_voorlopig_jaar_zet_geen_status_in_de_vervolgvragen():
    cite = _cite(selectie="Perioden: 2025/'26 · Periodestatus: Voorlopig", maat="MboStudenten_1", eenheid=None)
    assert vervolgvragen.kandidaten_uit_context([cite], lambda key: _TOT_2025) == [
        "Hoe hoog was mbo-studenten in 2024/25?",
        "Hoe ontwikkelde mbo-studenten zich van 2019/20 tot en met 2025/26?",
    ]


def test_een_definitief_jaar_noemt_geen_periodestatus_en_een_subgroep_blijft():
    cite = _cite(selectie="Perioden: 2024/'25 · Periodestatus: Definitief · Geslacht: Vrouwen")
    vragen = vervolgvragen.kandidaten_uit_context([cite], lambda key: _TOT_2025)
    assert vragen == [
        "Hoeveel mbo-studenten (vrouwen) waren er in 2025/26?",
        "Hoe ontwikkelde het aantal mbo-studenten (vrouwen) zich van 2019/20 tot en met 2025/26?",
    ]
    assert not any("voorlopig" in v.casefold() or "definitief" in v.casefold() for v in vragen)
    assert vervolgvragen._selectiedelen("Perioden: 2025/'26 · Geslacht: Vrouwen") == ({2025}, ["Vrouwen"])


def test_de_jaren_uit_alle_citaties_van_de_maat_tellen_als_genoemd():
    c1 = _cite(selectie="Perioden: 2019/'20", eenheid=None)
    c2 = _cite(selectie="Perioden: 2025/'26", eenheid=None)
    vragen = vervolgvragen.kandidaten_uit_context([c1, c2], lambda key: _TOT_2025)
    assert vragen[0] == "Hoe hoog was mbo-studenten in 2024/25?"
    assert not any("in 2025/26?" in v for v in vragen)
    # Een citatie van een andere maat of bron telt niet mee.
    anders = [
        c1,
        _cite(selectie="Perioden: 2025/'26", maat="Andere_2"),
        _cite(selectie="Perioden: 2025/'26", data_key="y"),
    ]
    assert (
        vervolgvragen.kandidaten_uit_context(anders, lambda key: _TOT_2025)[0]
        == "Hoe hoog was mbo-studenten in 2025/26?"
    )


def test_noemen_de_citaties_samen_alle_jaren_dan_geen_jaarvraag():
    cites = [_cite(selectie=f"Perioden: {j}/'{(j + 1) % 100:02d}") for j in (*_JAREN, 2025)]
    assert vervolgvragen.kandidaten_uit_context(cites, lambda key: _TOT_2025) == []


# --- jaren zonder vastgestelde herkomst en jaren uit de tabel (#1630) ---
# "Hoe ontwikkelde het aantal eerstejaars in het wo naar geslacht sinds 2019?": een tabel 2019/20 t/m 2025/26 voor
# mannen en vrouwen, waarvan alleen de cellen van 2025/26 een vastgestelde herkomst hadden. De knoppen vroegen naar
# 2024/25 en naar de ontwikkeling van 2019/20 tot en met 2025/26: beide stonden al in de tabel.

_EJ = "Eerstejaarsstudenten_1"
_EJ_META = KeyMeta(
    bron="cbs", dataset="85525NED", schooljaren=(*_JAREN, 2025), kolomtitels={_EJ: "Eerstejaarsstudenten"}
)
_REEKS = {2019: (30.1, 35.2), 2020: (31.0, 36.4), 2021: (30.5, 37.0), 2022: (31.8, 37.9), 2023: (32.2, 38.3)}
_REEKS |= {2024: (32.66, 38.75), 2025: (32.18, 39.12)}
_REEKSTABEL = (
    "Het aantal eerstejaars in het wo naar geslacht:\n\n| Studiejaar | Mannen | Vrouwen |\n|---|---:|---:|\n"
    + "\n".join(f"| {j}/{(j + 1) % 100:02d} | {m:.3f} | {v:.3f} |" for j, (m, v) in _REEKS.items())
)


def _ej_cite(jaar: int, geslacht: str, maat: str = _EJ, **extra) -> dict:
    return _cite(
        selectie=f"Geslacht: {geslacht} · Perioden: {jaar}/'{(jaar + 1) % 100:02d}",
        maat=maat,
        eenheid="Aantal",
        **extra,
    )


def _onbepaald(getal: str = "32.660") -> dict:
    """Een citatie zonder vastgestelde herkomst, zoals agent/citaties.py haar geeft: geen maat, geen selectie."""
    return {"getal": getal, "vastgesteld": False, "reden": "meerdere"}


def _reekscitaties() -> list[dict]:
    """Zoals in de beurt uit het issue: 2025/26 vastgesteld, de twaalf cellen ervoor niet."""
    vast = [_ej_cite(2025, "Mannen"), _ej_cite(2025, "Vrouwen")]
    return [*([_onbepaald()] * 12), *vast]


def test_een_jaar_uit_een_citatie_van_dezelfde_maat_zonder_vastgestelde_herkomst_telt_als_genoemd():
    ongebonden = [_ej_cite(j, "Mannen", vastgesteld=False) for j in _JAREN]
    vragen = vervolgvragen.kandidaten_uit_context([*ongebonden, _ej_cite(2025, "Mannen")], lambda key: _EJ_META)
    assert vragen == []
    # Van een andere maat of bron telt een citatie zonder herkomst niet: dan blijft de jaarvraag.
    anders = [_ej_cite(2024, "Mannen", vastgesteld=False, maat="Andere_2"), _ej_cite(2025, "Mannen")]
    assert vervolgvragen.kandidaten_uit_context(anders, lambda key: _EJ_META)[0] == (
        "Hoeveel eerstejaarsstudenten (mannen) waren er in 2024/25?"
    )


def test_de_hele_reeks_in_de_tabel_geeft_geen_jaarknop_en_geen_ontwikkelingsknop():
    vragen = vervolgvragen.kandidaten_uit_context(_reekscitaties(), lambda key: _EJ_META, _REEKSTABEL)
    assert vragen == []


def test_geen_hoeveel_vraag_voor_een_jaar_uit_de_reeks_van_de_tabel():
    for tot in range(2021, 2026):
        # De tabel tot en met `tot`: een jaarvraag mag alleen over een jaar dat er niet in staat.
        regels = _REEKSTABEL.split("\n")
        tabel = "\n".join(regels[: 4 + tot - 2019 + 1])
        vragen = vervolgvragen.kandidaten_uit_context(_reekscitaties(), lambda key: _EJ_META, tabel)
        genoemd = {f"{j}/{(j + 1) % 100:02d}" for j in range(2019, tot + 1)}
        assert not any(v.startswith(("Hoeveel", "Hoe hoog")) and any(f"in {g}?" in v for g in genoemd) for v in vragen)
        assert not any(v.startswith("Hoe ontwikkelde") for v in vragen), "drie of meer jaren in de tabel"


def test_jaren_als_kolommen_van_de_tabel_tellen_ook():
    tabel = "| Geslacht | 2023/24 | 2024/25 | 2025/26 |\n|---|---:|---:|---:|\n| Mannen | 32.200 | 32.660 | 32.180 |"
    assert vervolgvragen.kandidaten_uit_context(_reekscitaties(), lambda key: _EJ_META, tabel) == [
        "Hoeveel eerstejaarsstudenten (mannen) waren er in 2022/23?"
    ]


def test_een_antwoord_met_een_jaar_in_de_tabel_houdt_zijn_knoppen():
    tabel = "| Geslacht | Aantal |\n|---|---:|\n| Mannen | 32.180 |\n| Vrouwen | 39.120 |"
    tekst = f"In 2025/26 waren er zoveel eerstejaars in het wo:\n\n{tabel}"
    vast = [_ej_cite(2025, "Mannen"), _ej_cite(2025, "Vrouwen")]
    assert vervolgvragen.kandidaten_uit_context(vast, lambda key: _EJ_META, tekst) == [
        "Hoeveel eerstejaarsstudenten (mannen) waren er in 2024/25?",
        "Hoe ontwikkelde het aantal eerstejaarsstudenten (mannen) zich van 2019/20 tot en met 2025/26?",
    ]


def test_een_getal_dat_op_een_jaar_lijkt_is_geen_jaar_uit_de_tabel():
    """Een telling als 2021 in een waardekolom is geen schooljaar; alleen een label, een kop of een tijdkolom."""
    tabel = "| Instelling | Eerstejaars |\n|---|---:|\n| Universiteit A | 2021 |\n| Universiteit B | 2023 |"
    vast = [_ej_cite(2025, "Mannen")]
    assert vervolgvragen.kandidaten_uit_context(vast, lambda key: _EJ_META, tabel)[0] == (
        "Hoeveel eerstejaarsstudenten (mannen) waren er in 2024/25?"
    )


def test_uit_vraagcontext_leest_de_jaren_uit_de_tabel_van_de_antwoordtekst(monkeypatch):
    monkeypatch.setattr(vervolgvragen, "citaties", lambda tekst, steps: _reekscitaties())
    monkeypatch.setattr(vervolgvragen.store, "meta", lambda key: _EJ_META)
    assert vervolgvragen.uit_vraagcontext([], _REEKSTABEL) == []
    assert vervolgvragen.uit_vraagcontext([], "Er waren 32.180 mannen en 39.120 vrouwen in 2025/26.") != []


_MAAT_STAP = json.dumps(
    {
        "data_key": "cbs:85354NED:m1",
        "maat": "mbo_studenten_landelijk",
        "periodekolom": "Perioden",
        "waardekolom": "MboStudenten_1",
        "rijen": [
            {
                "Perioden": "2025SJ00",
                "Perioden_label": "2025/'26",
                "Periodestatus": "Voorlopig",
                "MboStudenten_1": 475460,
            }
        ],
        "recept": {"bron": "cbs", "dataset": "85354NED", "selectie": {}},
    }
)


def test_een_citatie_op_get_maat_krijgt_de_eenheid_uit_het_contract_en_vraagt_hoeveel():
    store.put("cbs:85354NED:m1", pd.DataFrame({"Perioden": ["2025SJ00"], "MboStudenten_1": [475460]}), _TOT_2025)
    steps = [("get_maat", _MAAT_STAP)]
    tekst = "In 2025/'26 waren er 475.460 mbo-studenten (voorlopig)."
    [cite] = citaties(tekst, steps)
    assert cite["eenheid"].casefold() == "aantal"
    assert vervolgvragen.uit_vraagcontext(steps, tekst) == [
        "Hoeveel mbo-studenten waren er in 2024/25?",
        "Hoe ontwikkelde het aantal mbo-studenten zich van 2019/20 tot en met 2025/26?",
    ]


def test_get_maat_buiten_cbs_of_zonder_bekende_eenheid_houdt_hoe_hoog():
    duo = json.loads(_MAAT_STAP) | {"recept": {"bron": "duo", "dataset": "p01hoinges"}}
    onbekend = json.loads(_MAAT_STAP) | {"recept": {"bron": "cbs", "dataset": "00000NED"}}
    for stap in (duo, onbekend):
        assert eenheden(json.dumps(stap)) == {}
    cite = _cite(selectie="Perioden: 2025/'26", eenheid=None)
    assert vervolgvragen.kandidaten_uit_context([cite], lambda key: _TOT_2025)[0].startswith("Hoe hoog was")


# --- de beurt: run() met een nagebootst model ---

_VRAAG = "Hoeveel eerstejaars had het hbo in 2024?"
_VETTED = {
    "p02ho1ejrs": (
        "Welke instellingen trekken de meeste eerstejaars?",
        "hoeveel eerstejaars had het  HBO in 2024?",  # de gestelde vraag, anders gespeld
        "Hoe verdelen eerstejaars zich over de provincies?",
        "Wat is de M/V-verhouding bij eerstejaars?",
    ),
    "85353NED": ("Hoeveel studenten volgen een wo-master?", "Hoe verdeelt het hbo zich over de studierichtingen?"),
    "p01hoinges": ("Welke hogescholen hebben de meeste studenten?",),
}
_LAAD = {"id": "l", "name": "get_duo_data", "arguments": '{"dataset_id": "p02ho1ejrs"}'}
_QUERY = {"id": "q", "name": "query_data", "arguments": '{"data_key": "duo:p02ho1ejrs:0", "group_by": ["JAAR"]}'}
_PLOT = {"id": "p", "name": "create_plot", "arguments": '{"data_key": "query:trend", "x": "JAAR", "y": "AANTAL"}'}
_LAAD_CBS = {"id": "c", "name": "get_cbs_data", "arguments": '{"dataset_id": "85353NED"}'}
_MAAT = {"id": "m", "name": "get_maat", "arguments": '{"maat": "ingeschreven_personen_ho"}'}
_ZOEK = {"id": "z", "name": "search_catalog", "arguments": '{"query": "eerstejaars hbo"}'}
_FORMULIER = {
    "id": "v",
    "name": "formulier_voorleggen",
    "arguments": json.dumps(
        {
            "vragen": [
                {
                    "vraag": "Welke opleidingsvorm?",
                    "opties": [{"label": "Voltijd", "aanbevolen": True}, {"label": "Deeltijd", "aanbevolen": False}],
                }
            ]
        }
    ),
}

_GELADEN = json.dumps({"data_key": "duo:p02ho1ejrs:0"})
# Wat elke nagebootste tool teruggeeft; create_plot geeft tekst zonder data_key, zoals de echte.
_RESULTATEN = {
    "get_duo_data": _GELADEN,
    "query_data": json.dumps({"data_key": "query:trend", "rijen": 5}),
    "create_plot": "Lijngrafiek 'Eerstejaars hbo' aangemaakt (5 datapunten).",
    "get_cbs_data": json.dumps({"data_key": "cbs:85353NED"}),
    "get_maat": json.dumps({"data_key": "maat:p01hoinges", "rijen": 3, "recept": {"maat": "ingeschreven_personen_ho"}}),
}


def _zet(key: str, dataset: str, bron: str = "duo", afgeleid_van: str | None = None) -> None:
    store.put(key, pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron=bron, dataset=dataset, afgeleid_van=afgeleid_van))


def _beurt(monkeypatch, steps, *, session=None, problemen=(), toolresultaat=None, kaart=None, max_iteraties=None):
    """Eén beurt met een nagebootst model.

    Een tool geeft `toolresultaat` terug als dat er is, anders zijn resultaat uit _RESULTATEN. Een stap
    mag een functie zijn: die krijgt het stopsignaal en geeft de modelronde."""
    _zet("duo:p02ho1ejrs:0", "p02ho1ejrs")
    _zet("query:trend", "p02ho1ejrs", afgeleid_van="duo:p02ho1ejrs:0")
    _zet("cbs:85353NED", "85353NED", "cbs")
    _zet("duo:p01hoinges:0", "p01hoinges")
    _zet("maat:p01hoinges", "p01hoinges", afgeleid_van="duo:p01hoinges:0")
    steps = list(steps)

    async def fake_completion(*a, **k):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        stap = steps.pop(0)
        return stap(stop_event) if callable(stap) else stap

    async def fake_execute(call, emit, recept_van=None):
        return (_RESULTATEN[call.name] if toolresultaat is None else toolresultaat), None

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    monkeypatch.setattr(loop_module, "_execute_tool", fake_execute)
    monkeypatch.setattr(run_module, "vaste_vragen", lambda vraag, settings, **_: [kaart] if kaart else [])
    monkeypatch.setattr(run_module, "antwoordcontrole", lambda *a: lambda text, results: list(problemen))
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: _VETTED.get(dataset_id, ()))
    if max_iteraties is not None:
        monkeypatch.setattr(run_module, "MAX_TOOL_ITERATIONS", max_iteraties)
    session = {} if session is None else session
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    text = asyncio.run(
        run_module.run([{"role": "user", "content": _VRAAG}], session, emit, asyncio.Event(), model="openai/gpt-4o")
    )
    return text, events, session


def _slot(events) -> dict:
    return [e for e in events if e["type"] == "message_end"][-1]


def _antwoord(*rondes: dict, tekst: str = "Het hbo had veel eerstejaars.") -> list[StreamResult]:
    """Het model roept per ronde één tool aan en antwoordt daarna met gewone tekst, zonder tool."""
    return [*(StreamResult(text="", tool_calls=[r]) for r in rondes), StreamResult(text=tekst, tool_calls=[])]


def _vorm(vraag: str) -> str:
    return " ".join(vraag.split()).casefold()


def _aanbod_uit_de_lijst(vragen: list[str], dataset_id: str) -> None:
    """Eén tot drie getoetste vragen van de dataset, en niet de vraag die de gebruiker net stelde."""
    assert 1 <= len(vragen) <= 3
    assert set(vragen) <= set(_VETTED[dataset_id])
    assert _vorm(_VRAAG) not in map(_vorm, vragen)


@pytest.fixture
def kies_aanroepen(monkeypatch) -> list[tuple]:
    """Elke aanroep van kies. Een stub die een fout gooit bewijst niets: _vervolgvragen slikt fouten in."""
    aanroepen: list[tuple] = []
    echte_kies = vervolgvragen.kies

    def kies(*args, **kwargs):
        aanroepen.append(args)
        return echte_kies(*args, **kwargs)

    monkeypatch.setattr(vervolgvragen, "kies", kies)
    return aanroepen


def test_een_data_antwoord_krijgt_vervolgvragen_zonder_dat_het_model_een_tool_kiest(monkeypatch, kies_aanroepen):
    # Het model laadt data en antwoordt met gewone tekst: code biedt de vervolgvragen aan (#539).
    text, events, session = _beurt(monkeypatch, _antwoord(_LAAD))

    vragen = _slot(events)["vervolgvragen"]
    assert text.startswith(f"Het hbo had veel eerstejaars.{_niet_meegeteld('p02ho1ejrs')}")
    assert len(kies_aanroepen) == 1
    _aanbod_uit_de_lijst(vragen, "p02ho1ejrs")
    assert session["vervolgvragen_getoond"] == vragen
    assert [c["name"] for c in session["_last_turn_tool_calls"]] == ["get_duo_data"]


@pytest.mark.parametrize(
    ("rondes", "dataset_id"),
    [((_LAAD, _QUERY, _PLOT), "p02ho1ejrs"), ((_LAAD_CBS,), "85353NED"), ((_MAAT,), "p01hoinges")],
    ids=["trend-en-grafiek", "cbs", "get_maat"],
)
def test_ook_na_een_grafiek_een_cbs_tabel_of_een_vaste_maat(monkeypatch, rondes, dataset_id):
    _, events, _ = _beurt(monkeypatch, _antwoord(*rondes))

    _aanbod_uit_de_lijst(_slot(events)["vervolgvragen"], dataset_id)


def test_wat_dit_gesprek_al_aanbood_komt_niet_terug(monkeypatch):
    session = {"vervolgvragen_getoond": ["Welke instellingen trekken de meeste eerstejaars?"]}

    _, events, _ = _beurt(monkeypatch, _antwoord(_LAAD), session=session)

    assert _slot(events)["vervolgvragen"] == [
        "Hoe verdelen eerstejaars zich over de provincies?",
        "Wat is de M/V-verhouding bij eerstejaars?",
    ]
    _, events, _ = _beurt(monkeypatch, _antwoord(_LAAD), session=session)
    assert "vervolgvragen" not in _slot(events)


@pytest.mark.parametrize(
    ("aanroep", "resultaat"),
    [
        (_ZOEK, "no_match: Geen resultaten gevonden."),
        (
            {"id": "u", "name": "get_uwv_vacatures", "arguments": '{"provincie": "Utrecht"}'},
            json.dumps({"bron": "UWV Open Match", "dataset": "uwv-open-match-data", "totaal_vacatures": 1200}),
        ),
        (
            {"id": "r", "name": "get_roa_benchmark", "arguments": "{}"},
            json.dumps({"bron": "ROA, AIS 2030", "dataset": "ais2030", "regio": "Nederland"}),
        ),
    ],
    ids=["alleen-zoeken", "uwv", "roa"],
)
def test_zonder_geladen_dataset_geen_vervolgvragen(monkeypatch, aanroep, resultaat):
    _, events, _ = _beurt(monkeypatch, _antwoord(aanroep, tekst="Dit laat de bron zien."), toolresultaat=resultaat)

    assert "vervolgvragen" not in _slot(events)


def _gestopt(stop_event: asyncio.Event) -> StreamResult:
    """Een modelronde waarin de gebruiker op stop drukt."""
    stop_event.set()
    return StreamResult(text="Het hbo had", tool_calls=[])


def _verduidelijkt(text: str, events: list[dict]) -> bool:
    return any(e["type"] == "clarification" for e in events)


_KAART = Kaart(slot="scope", vraag="Over welke instelling gaat het?", opties=[{"label": "Alle"}, {"label": "Eén"}])


@pytest.mark.parametrize(
    ("steps", "opties", "einde"),
    [
        pytest.param(
            [StreamResult(text="Ik kan geen antwoord geven.", tool_calls=[])],
            {},
            lambda text, events: text == WEIGER_ANTWOORD,
            id="weigering",
        ),
        pytest.param(
            [StreamResult(text="Het hbo had 12.345 eerstejaars.", tool_calls=[])],
            {},
            lambda text, events: text == WEIGER_ANTWOORD,
            id="getal-zonder-data",
        ),
        pytest.param(
            [*_antwoord(_LAAD, tekst="Fout."), StreamResult(text="Nog steeds fout.", tool_calls=[])],
            {"problemen": hard([Probleem("12.345 staat niet in de data.")])},
            lambda text, events: text == INGEHOUDEN,
            id="ingehouden",
        ),
        pytest.param(
            _antwoord(_LAAD, tekst=""),
            {},
            lambda text, events: text == run_module.LEEG_ANTWOORD,
            id="leeg",
        ),
        pytest.param(
            [
                StreamResult(text="", tool_calls=[_LAAD]),
                StreamResult(text="", tool_calls=[], finish_reason="content_filter"),
            ],
            {},
            lambda text, events: text == run_module.GEWEIGERD_ANTWOORD,
            id="geweigerd",
        ),
        pytest.param(
            _antwoord(_LAAD),  # het antwoord komt uit de afrondronde
            {"max_iteraties": 1},
            lambda text, events: text.startswith(DEELANTWOORD) and _slot(events)["partial"],
            id="deelantwoord",
        ),
        pytest.param(
            [
                StreamResult(text="", tool_calls=[_LAAD]),
                StreamResult(text="Het hbo", tool_calls=[], finish_reason="length"),
            ],
            {},
            lambda text, events: _slot(events)["truncated"],
            id="afgekapt",
        ),
        pytest.param(
            _antwoord(_LAAD, tekst=""),  # ook de afrondronde geeft geen antwoord
            {"max_iteraties": 1},
            lambda text, events: _slot(events)["partial"] and not text.startswith(DEELANTWOORD),
            id="uitgeput",
        ),
        pytest.param(
            [StreamResult(text="", tool_calls=[_LAAD]), _gestopt],
            {},
            lambda text, events: _slot(events)["aborted"],
            id="afgebroken",
        ),
        pytest.param([StreamResult(text="", tool_calls=[_FORMULIER])], {}, _verduidelijkt, id="formulier_voorleggen"),
        pytest.param([], {"kaart": _KAART}, _verduidelijkt, id="verduidelijkingskaart"),
    ],
)
def test_geen_vervolgvragen_na_een_beurt_zonder_gewoon_antwoord(monkeypatch, kies_aanroepen, steps, opties, einde):
    text, events, session = _beurt(monkeypatch, steps, **opties)

    assert einde(text, events)  # de beurt eindigde echt zo
    assert kies_aanroepen == []
    assert not any("vervolgvragen" in e for e in events)
    assert "vervolgvragen_getoond" not in session


@pytest.mark.parametrize(
    ("result", "tekst"),
    [
        (LoopResult(), WEIGER_ANTWOORD),
        (LoopResult(), INGEHOUDEN),
        (LoopResult(), run_module.LEEG_ANTWOORD),
        (LoopResult(finish_reason="content_filter"), run_module.GEWEIGERD_ANTWOORD),
        (LoopResult(wrapped_up=True), "Deelantwoord."),
        (LoopResult(finish_reason="length"), "Een afgekapt antw"),
    ],
    ids=["weigering", "ingehouden", "leeg", "geweigerd", "deelantwoord", "afgekapt"],
)
def test_geen_keuze_buiten_een_gewoon_antwoord(kies_aanroepen, result, tekst):
    assert asyncio.run(run_module._vervolgvragen(result, tekst, _VRAAG, {})) == []
    assert kies_aanroepen == []


def test_een_fout_bij_het_kiezen_kost_het_antwoord_niet(monkeypatch):
    def kapot(*a):
        raise RuntimeError("catalogus weg")

    monkeypatch.setattr(vervolgvragen, "kies", kapot)

    assert asyncio.run(run_module._vervolgvragen(LoopResult(), "Een antwoord.", _VRAAG, {})) == []


def test_elk_gewoon_antwoord_logt_het_aanbod_ook_zonder_vragen(monkeypatch, caplog):
    # Zo is na een deploy uit het log te tellen hoe vaak er knoppen komen (#539): alleen aantallen, geen vraagtekst.
    with caplog.at_level(logging.INFO, logger="agent.run"):
        _beurt(monkeypatch, _antwoord(_LAAD))
        _beurt(monkeypatch, _antwoord(_ZOEK, tekst="Daar vond ik niets."), toolresultaat="no_match: Geen resultaten.")

    regels = [r.getMessage() for r in caplog.records if r.getMessage().startswith("VERVOLGVRAGEN")]
    assert regels == ["VERVOLGVRAGEN  aangeboden=3  datasets=1", "VERVOLGVRAGEN  aangeboden=0  datasets=0"]


# --- de echte catalogus ---


def test_elke_vervolgvraag_uit_de_catalogus_is_beantwoordbaar():
    """Elke getoetste (dataset, vraag): binnen het profiel, op te halen en vindbaar met search_catalog."""
    lijst = beantwoordbare_vragen()

    assert lijst, "geen enkele beantwoordbare vervolgvraag: de toets is dan leeg"
    for dataset_id, vragen in lijst.items():
        assert catalog.scope_blokkade(dataset_id) is None, dataset_id
        assert catalog.opvraagbaar(dataset_id), dataset_id
        for vraag in vragen:
            treffers = json.loads(catalog.search_catalog(vraag)).get("kandidaten", [])
            assert dataset_id in [t.get("dataset_id") for t in treffers]


@pytest.mark.parametrize(
    ("tool", "dataset_id", "bron"),
    [("get_cbs_data", "85353NED", "cbs"), ("get_cbs_data", "85354NED", "cbs"), ("get_duo_data", "p01hoinges", "duo")],
)
def test_de_datasets_van_de_testronde_krijgen_vervolgvragen(tool, dataset_id, bron):
    # Onder antwoorden op deze datasets ontbraken de knoppen in de testronde van 14 oktober (#539).
    steps = [(tool, _laad(f"{bron}:{dataset_id}:0", dataset_id, bron))]

    gekozen = vervolgvragen.kies(steps, "Hoeveel studenten telt het hoger onderwijs?", [])

    assert 1 <= len(gekozen) <= 3
    # Wat beantwoordbare_vragen() voor deze dataset geeft, zonder de hele catalogus te toetsen.
    assert set(gekozen) <= set(vervolgvragen._beantwoordbaar(dataset_id))


# --- binnen de afbakening van het antwoord (#1351) ---

_HBO = Gespreksafbakening(vraag="Hoeveel eerstejaars had het hbo?", sectoren=frozenset({"hbo"}))
_TU_DELFT = Gespreksafbakening(
    vraag="Hoeveel eerstejaars had de TU Delft?",
    sectoren=frozenset({"wo"}),
    instellingen=("Technische Universiteit Delft",),
)
_RENDEMENT_5 = Gespreksafbakening(
    vraag="Rendement na 5 jaar in het hbo", sectoren=frozenset({"hbo"}), termijnen=frozenset({5})
)
_BACHELOR = Gespreksafbakening(vraag="Hoeveel wo-bachelors?", sectoren=frozenset({"wo"}), fasen=frozenset({"bachelor"}))


@pytest.mark.parametrize(
    ("vraag", "afbakening", "buiten"),
    [
        ("Hoeveel studenten volgen een wo-master?", _HBO, True),
        ("Hoeveel eerstejaars telt het mbo?", _HBO, True),
        ("Wat is de M/V-verhouding bij eerstejaars per type ho?", _HBO, True),
        ("Hoe verdeelt het hbo zich over de studierichtingen?", _HBO, False),
        ("Welk deel van HBO-instroom komt vanuit MBO?", _HBO, False),  # "vanuit MBO" is de vooropleiding
        ("Hoeveel hbo-studenten komen uit het vo?", _HBO, False),
        ("Hoeveel hbo'ers hebben een mbo-diploma?", _HBO, False),
        ("Hoeveel studenten per studierichting?", _HBO, False),
        ("Welk percentage HBO-studenten behaalt binnen 4 jaar een diploma?", _RENDEMENT_5, True),
        ("Welk percentage HBO-studenten behaalt binnen vijf jaar een diploma?", _RENDEMENT_5, False),
        ("Hoe verhoudt het rendement na 4 jaar zich ten opzichte van na 5 jaar?", _RENDEMENT_5, False),
        ("Rendement binnen 7 jaar vergeleken met 5 jaar", _RENDEMENT_5, False),
        ("Hoe heeft het rendement zich ontwikkeld over cohorten?", _RENDEMENT_5, False),
        ("Hoe lang doen WO-studenten over hun master?", _BACHELOR, True),
        ("Hoeveel wo-bachelors per studierichting?", _BACHELOR, False),
        ("Hoeveel studenten volgen een wo-master?", None, False),
    ],
)
def test_een_kandidaat_buiten_het_onderwijs_de_termijn_of_de_fase_van_het_antwoord_valt_af(vraag, afbakening, buiten):
    assert vervolgvragen.buiten_afbakening(vraag, afbakening) is buiten


@pytest.mark.parametrize(
    "vraag",
    [
        "In welke provincie liggen de vestigingen met de meeste ingeschrevenen?",
        "Hoeveel bachelor vs. masterstudenten zijn er per instelling?",
        "Welke instellingen trekken de meeste eerstejaars?",
        "Hoe verdelen eerstejaars zich over alle instellingen?",
        "In welke gemeente staan de meeste studenten ingeschreven?",
        "Hoe verdelen eerstejaars zich over de regio's?",
    ],
)
def test_bij_een_instelling_geen_vraag_over_de_instellingen_heen_of_naar_haar_plaats(vraag):
    assert vervolgvragen.buiten_afbakening(vraag, _TU_DELFT)
    # Landelijk is dezelfde vraag een andere snede van het antwoord.
    assert not vervolgvragen.buiten_afbakening(vraag, Gespreksafbakening(sectoren=frozenset({"wo"})))


def test_kies_laat_met_de_afbakening_vallen_wat_haar_verlaat(monkeypatch):
    lijst = {"duo-a": ("Hoeveel studenten volgen een wo-master?", "Hoeveel hbo-studenten per studierichting?")}
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    assert vervolgvragen.kies(steps, "Vraag?", [], afbakening=_HBO) == ["Hoeveel hbo-studenten per studierichting?"]
    # Zonder afbakening (een aanroeper van vóór #1351): alles zoals voorheen.
    assert vervolgvragen.kies(steps, "Vraag?", []) == list(lijst["duo-a"])


def test_een_contextvraag_met_een_ander_jaar_of_een_reeks_blijft():
    """Een vervolgvraag die zelf een dimensie verandert (een jaar, een reeks) blijft binnen de afbakening (#615)."""
    for vraag in vervolgvragen.kandidaten_uit_context(
        [_cite(selectie="Niveau: Mbo · Perioden: 2021/'22")], lambda key: _META
    ):
        assert not vervolgvragen.buiten_afbakening(vraag, Gespreksafbakening(sectoren=frozenset({"mbo"})))


_WAAROM = "Hoe komt het dat het aantal eerstejaars in de techniek daalt?"


@pytest.mark.parametrize(
    ("afbakening", "verwacht"),
    [
        (
            Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"hbo"})),
            "Hoe verschilt het aantal eerstejaars in de techniek in het hbo naar vooropleiding?",
        ),
        (
            Gespreksafbakening(vraag="Waarom daalt de instroom in het mbo?", sectoren=frozenset({"mbo"})),
            "Hoe verschilt de instroom in het mbo per studierichting?",
        ),
        (
            Gespreksafbakening(
                vraag=_WAAROM,
                sectoren=frozenset({"wo"}),
                instellingen=("Technische Universiteit Delft",),
                perioden=(2021, 2022, 2023, 2024),
            ),
            "Hoe ontwikkelde het aantal eerstejaars in de techniek zich landelijk in het wo van 2021/22 tot en met "
            "2024/25, vergeleken met Technische Universiteit Delft?",
        ),
    ],
    ids=["landelijk-richting", "landelijk-zonder-richting", "een-instelling"],
)
def test_de_verklarende_stap_noemt_onderwerp_en_afbakening_en_staat_op_zichzelf(afbakening, verwacht):
    vraag = vervolgvragen.verklarende_vraag(afbakening)

    assert vraag == verwacht
    assert vervolgvragen._leesbaar(verwacht)


def test_zonder_onderwerp_of_bij_meer_instellingen_geen_verklarende_stap():
    assert vervolgvragen.verklarende_vraag(Gespreksafbakening(vraag="Waarom?", sectoren=frozenset({"hbo"}))) is None
    meer = Gespreksafbakening(vraag=_WAAROM, instellingen=("Hogeschool Utrecht", "Hogeschool van Amsterdam"))
    assert vervolgvragen.verklarende_vraag(meer) is None


def test_een_waarom_vraag_krijgt_de_verklarende_stap_vooraan_een_telvraag_niet(vaste_lijst):
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]
    waarom = Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"hbo"}))
    telvraag = Gespreksafbakening(vraag="Hoeveel eerstejaars in de techniek?", sectoren=frozenset({"hbo"}))

    assert vervolgvragen.kies(steps, _WAAROM, [], afbakening=waarom) == [
        "Hoe verschilt het aantal eerstejaars in de techniek in het hbo naar vooropleiding?",
        "A1?",
        "A2?",
    ]
    assert vervolgvragen.kies(steps, telvraag.vraag, [], afbakening=telvraag) == ["A1?", "A2?", "A3?"]


_ALBEDA = Gespreksafbakening(
    vraag="Waarom daalt de instroom bij Albeda?",
    sectoren=frozenset({"mbo"}),
    instellingen=("Albeda",),
    perioden=(2021, 2022, 2023),
)


@pytest.mark.parametrize(
    "tekst",
    [
        "De instroom daalde.\n\n| Schooljaar | Landelijk | Albeda |\n|---|---|---|\n| 2021/22 | 100 | 90 |\n",
        "Ik heb Albeda naast het landelijke beeld gezet: beide dalen.",
    ],
    ids=["tabel", "zin"],
)
def test_bij_een_instelling_vervalt_de_verklarende_stap_als_het_antwoord_al_naast_landelijk_staat(vaste_lijst, tekst):
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    gekozen = vervolgvragen.kies(steps, _ALBEDA.vraag, [], tekst=tekst, afbakening=_ALBEDA)

    assert not any("landelijk" in v.lower() and "vergeleken met albeda" in v.lower() for v in gekozen)
    # De gewone kandidaat noemt Albeda (#1351, AC1).
    assert gekozen[0] == "A1 bij Albeda?"
    assert vervolgvragen.verklarende_vraag(_ALBEDA, tekst) is None


@pytest.mark.parametrize("tekst", ["", "Bij Albeda daalde de instroom van 5.000 naar 4.500 studenten."])
def test_bij_een_instelling_zonder_landelijke_vergelijking_blijft_de_verklarende_stap_vooraan(vaste_lijst, tekst):
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    gekozen = vervolgvragen.kies(steps, _ALBEDA.vraag, [], tekst=tekst, afbakening=_ALBEDA)

    assert gekozen[0] == (
        "Hoe ontwikkelde de instroom zich landelijk in het mbo van 2021/22 tot en met 2023/24, vergeleken met Albeda?"
    )


def test_de_landelijke_tak_negeert_een_landelijke_tabel_in_de_tekst():
    landelijk = Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"hbo"}))
    tekst = "| Schooljaar | Landelijk |\n|---|---|\n| 2021/22 | 100 |\n"

    assert vervolgvragen.verklarende_vraag(landelijk, tekst) == (
        "Hoe verschilt het aantal eerstejaars in de techniek in het hbo naar vooropleiding?"
    )


# De voorbeeldvragen uit de catalogus zoals ze er nu staan (p02ho1ejrs, 85422NED); vast, zodat de test niet met de
# catalogus meebeweegt.
_P02 = (
    "Hoeveel eerstejaars zijn er per instelling en studierichting?",
    "Wat is de M/V-verhouding bij eerstejaars per type ho?",
    "In welke provincie liggen de vestigingen met de meeste eerstejaars ingeschrevenen?",
)
_CBS_EERSTEJAARS = (
    "Welk deel van HBO-instroom komt vanuit MBO?",
    "Hoe is de verhouding HAVO/VWO-instroom bij WO bachelor veranderd?",
    "Welk aandeel eerstejaars had eerder een andere HO-opleiding?",
)
_TUD = {"naam": "Technische Universiteit Delft", "type": "wo", "aliassen": ["TU Delft"], "instellingscodes": ["21PF"]}


def _gesprek_90e6a271(monkeypatch) -> tuple[list[tuple[str, str]], Gespreksafbakening]:
    """Het antwoord uit DUO voor één wo-instelling: get_maat met de TU Delft."""
    monkeypatch.setattr("agent.scopevraag.get_all", lambda: [_TUD])
    maat = {
        "data_key": "maat:p02ho1ejrs:21PF",
        "maat": "eerstejaars_ho",
        "instelling": {"naam": _TUD["naam"], "instellingscode": "21PF"},
        "recept": {"bron": "duo", "dataset": "p02ho1ejrs"},
    }
    store.put("maat:p02ho1ejrs:21PF", pd.DataFrame({"AANTAL": [1]}), KeyMeta(bron="duo", dataset="p02ho1ejrs"))
    steps = [("get_maat", json.dumps(maat))]
    return steps, gespreksafbakening.uit_beurt(_WAAROM, [], "De TU Delft had minder eerstejaars.", steps)


def _gesprek_cb3040f1() -> tuple[list[tuple[str, str]], Gespreksafbakening]:
    """Het antwoord uit CBS voor het hbo landelijk: een selectie op hbo en techniek, zes schooljaren."""
    jaren = (2019, 2020, 2021, 2022, 2023, 2024)
    vast = {"Onderwijssoort": ("A1", "Hbo"), "Studierichting": ("A2", "Techniek")}
    df = pd.DataFrame(
        {
            **{dim: [code] * len(jaren) for dim, (code, _) in vast.items()},
            **{f"{dim}_label": [label] * len(jaren) for dim, (_, label) in vast.items()},
            "Perioden": [f"{j}SJ00" for j in jaren],
            "Eerstejaars_1": [9000 - 100 * i for i in range(len(jaren))],
        }
    )
    cbs.register_dimensions("85900NED", [*vast, "Perioden"])
    meta = KeyMeta(bron="cbs", dataset="85900NED", schooljaren=jaren, kolomtitels={"Eerstejaars_1": "Eerstejaars"})
    store.put("cbs:85900NED:t", df, meta)
    steps = [("get_cbs_data", json.dumps({"data_key": "cbs:85900NED:t"}))]
    return steps, gespreksafbakening.uit_beurt(_WAAROM, [], "Het aantal daalde.", steps)


@pytest.fixture
def twee_gesprekken(monkeypatch):
    lijst = {"p02ho1ejrs": _P02, "85900NED": _CBS_EERSTEJAARS}
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    # De contextknoppen van het CBS-antwoord, zoals ze uit de citaties komen (#615).
    cite = _cite(selectie="Onderwijssoort: Hbo · Studierichting: Techniek · Perioden: 2023/'24", maat="Eerstejaars_1")
    meta = KeyMeta(bron="cbs", dataset="85900NED", schooljaren=_JAREN, kolomtitels={"Eerstejaars_1": "Eerstejaars"})
    context = vervolgvragen.kandidaten_uit_context([cite], lambda key: meta)
    monkeypatch.setattr(
        vervolgvragen, "uit_vraagcontext", lambda steps, tekst: context if datasets_van_cbs(steps) else []
    )
    yield
    cbs.clear_dimensions()


def datasets_van_cbs(steps) -> bool:
    return "85900NED" in vervolgvragen.datasets_van(steps)


def test_dezelfde_waarom_vraag_bij_een_instelling_en_landelijk_geeft_verschillende_knoppen(
    monkeypatch, twee_gesprekken
):
    """90e6a271 en cb3040f1: dezelfde vraag, de knoppen volgen de afbakening van elk antwoord (#1351)."""
    steps_wo, wo = _gesprek_90e6a271(monkeypatch)
    steps_hbo, hbo = _gesprek_cb3040f1()
    assert (wo.sectoren, wo.instellingen) == (frozenset({"wo"}), ("Technische Universiteit Delft",))
    assert (hbo.sectoren, hbo.instellingen, hbo.perioden[-1]) == (frozenset({"hbo"}), (), 2024)

    bij_wo = vervolgvragen.kies(steps_wo, _WAAROM, [], tekst="De TU Delft had minder eerstejaars.", afbakening=wo)
    bij_hbo = vervolgvragen.kies(steps_hbo, _WAAROM, [], tekst="Het aantal daalde.", afbakening=hbo)

    assert bij_wo != bij_hbo
    # Eén instelling: geen knop per instelling, per type ho of naar de provincie; wel de vergelijking met landelijk.
    assert bij_wo == [
        "Hoe ontwikkelde het aantal eerstejaars in de techniek zich landelijk in het wo, "
        "vergeleken met Technische Universiteit Delft?"
    ]
    # Hbo landelijk: de uitsplitsing naar vooropleiding, dan de contextknoppen; geen wo- of ho-vraag.
    assert bij_hbo[0] == "Hoe verschilt het aantal eerstejaars in de techniek in het hbo naar vooropleiding?"
    assert bij_hbo[1:] == [
        "Hoeveel eerstejaars (hbo, techniek) waren er in 2024/25?",
        "Hoe ontwikkelde het aantal eerstejaars (hbo, techniek) zich van 2019/20 tot en met 2024/25?",
    ]
    for vragen, afbakening in ((bij_wo, wo), (bij_hbo, hbo)):
        assert all(vervolgvragen._leesbaar(v) for v in vragen)
        assert not any(vervolgvragen.buiten_afbakening(v, afbakening) for v in vragen)


def test_onder_rendement_na_5_jaar_geen_andere_termijn_en_wel_de_contextknoppen(monkeypatch):
    lijst = {
        "83286NED": (
            "Welk percentage HBO-studenten behaalt binnen 4 jaar een diploma?",
            "Hoe verschilt rendement per studierichting en startjaar?",
            "Hoe heeft het rendement zich ontwikkeld over cohorten?",
        )
    }
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    store.put("cbs:83286NED:r", pd.DataFrame({"Gediplomeerd_1": [55.0]}), KeyMeta(bron="cbs", dataset="83286NED"))
    steps = [("get_cbs_data", json.dumps({"data_key": "cbs:83286NED:r"}))]
    vraag = "Rendement na 5 jaar in het hbo"
    afbakening = gespreksafbakening.uit_beurt(vraag, [], "Het rendement is 55%.", steps)
    assert (afbakening.sectoren, afbakening.termijnen) == (frozenset({"hbo"}), frozenset({5}))
    context = ["Hoe hoog was gediplomeerd (na 5 jaar) in 2018/19?", "Hoe ontwikkelde gediplomeerd (na 5 jaar) zich?"]
    monkeypatch.setattr(vervolgvragen, "uit_vraagcontext", lambda steps, tekst: context)

    gekozen = vervolgvragen.kies(steps, vraag, [], tekst="Het rendement is 55%.", afbakening=afbakening)

    assert gekozen == [*context, "Hoe verschilt rendement per studierichting en startjaar?"]
    assert not any(gespreksafbakening.termijnen(v) - {5} for v in gekozen)


# --- bij één instelling noemt elke vervolgvraag haar, of zegt ze dat ze verbreedt (#1351, AC1) ---

_ALBEDA_TECHNIEK = Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"mbo"}), instellingen=("Albeda",))
# De vragen uit de regressie-audit van 2026-12-05: de eerste twee lieten Albeda stil los.
_ZONDER_ALBEDA = (
    "Hoe verschilt het aantal eerstejaars in de techniek in het mbo naar vooropleiding?",
    "Wat is de meest voorkomende vooropleiding bij mbo-instromers?",
)
_LANDELIJK = "Hoeveel mbo-studenten zijn er landelijk?"


def _noemt_of_verbreedt(vraag: str, naam: str) -> bool:
    return naam.casefold() in vraag.casefold() or bool(
        re.search(r"landelijk|alle instellingen|in nederland", vraag, re.IGNORECASE)
    )


def test_bij_een_instelling_noemt_elke_vervolgvraag_haar_of_verbreedt(monkeypatch):
    lijst = {"duo-a": (*_ZONDER_ALBEDA, _LANDELIJK)}
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]
    telvraag = Gespreksafbakening(
        vraag="Hoeveel eerstejaars in de techniek?", sectoren=frozenset({"mbo"}), instellingen=("Albeda",)
    )

    gekozen = vervolgvragen.kies(steps, telvraag.vraag, [], afbakening=telvraag)

    assert gekozen == [
        "Hoe verschilt het aantal eerstejaars in de techniek in het mbo naar vooropleiding bij Albeda?",
        "Wat is de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?",
        _LANDELIJK,
    ]
    assert all(_noemt_of_verbreedt(v, "Albeda") for v in gekozen)


def test_de_waarom_vraag_bij_albeda_houdt_albeda_vast_en_de_verklarende_stap_blijft(monkeypatch):
    lijst = {"duo-a": (*_ZONDER_ALBEDA, _LANDELIJK)}
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    gekozen = vervolgvragen.kies(steps, _WAAROM, [], afbakening=_ALBEDA_TECHNIEK)

    assert gekozen == [
        "Hoe ontwikkelde het aantal eerstejaars in de techniek zich landelijk in het mbo, vergeleken met Albeda?",
        "Hoe verschilt het aantal eerstejaars in de techniek in het mbo naar vooropleiding bij Albeda?",
        "Wat is de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?",
    ]
    assert all(_noemt_of_verbreedt(v, "Albeda") for v in gekozen)


@pytest.mark.parametrize(
    ("vraag", "verwacht"),
    [
        (
            _ZONDER_ALBEDA[0],
            "Hoe verschilt het aantal eerstejaars in de techniek in het mbo naar vooropleiding bij Albeda?",
        ),
        (_ZONDER_ALBEDA[1], "Wat is de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?"),
        (_LANDELIJK, _LANDELIJK),
        ("Hoeveel studenten telt het mbo in Nederland?", "Hoeveel studenten telt het mbo in Nederland?"),
        ("Hoeveel eerstejaars had ALBEDA in 2024/25?", "Hoeveel eerstejaars had ALBEDA in 2024/25?"),
        ("Rendement binnen 7 jaar vergeleken met 5 jaar", "Rendement binnen 7 jaar vergeleken met 5 jaar bij Albeda"),
    ],
)
def test_houd_instelling_vast_zet_de_instelling_erin_tenzij_ze_er_al_staat_of_de_vraag_verbreedt(vraag, verwacht):
    assert vervolgvragen.houd_instelling_vast(vraag, _ALBEDA_TECHNIEK) == verwacht


def test_houd_instelling_vast_herkent_de_naam_zonder_rechtsvorm_of_lidwoord_en_een_alias():
    tud = Gespreksafbakening(instellingen=("Technische Universiteit Delft",))
    assert vervolgvragen.houd_instelling_vast("Hoeveel eerstejaars had de TU Delft?", tud) == (
        "Hoeveel eerstejaars had de TU Delft?"
    )
    stichting = Gespreksafbakening(instellingen=("Stichting Hogeschool Utrecht",))
    assert vervolgvragen.houd_instelling_vast("Hoeveel studenten telt Hogeschool Utrecht?", stichting) == (
        "Hoeveel studenten telt Hogeschool Utrecht?"
    )


def test_een_vraag_die_een_andere_instelling_noemt_valt_af(monkeypatch):
    monkeypatch.setattr("tools.instelling.genoemde_namen", lambda vraag: {"Zadkine"} if "Zadkine" in vraag else set())

    assert vervolgvragen.houd_instelling_vast("Hoeveel eerstejaars had Zadkine?", _ALBEDA_TECHNIEK) is None
    # Landelijk naast een andere instelling verbreedt, en blijft.
    assert vervolgvragen.houd_instelling_vast("Hoe verhoudt Zadkine zich landelijk?", _ALBEDA_TECHNIEK) == (
        "Hoe verhoudt Zadkine zich landelijk?"
    )


@pytest.mark.parametrize(
    "afbakening",
    [
        None,
        Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"mbo"})),
        Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"mbo"}), instellingen=("Albeda", "Zadkine")),
    ],
    ids=["zonder-afbakening", "zonder-instelling", "twee-instellingen"],
)
def test_zonder_een_enkele_instelling_blijft_de_vraag_ongewijzigd(afbakening):
    for vraag in (*_ZONDER_ALBEDA, _LANDELIJK):
        assert vervolgvragen.houd_instelling_vast(vraag, afbakening) == vraag


def test_een_eerder_getoonde_vraag_komt_ook_met_de_instelling_erin_niet_terug(monkeypatch):
    lijst = {"duo-a": _ZONDER_ALBEDA}
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: lijst.get(dataset_id, ()))
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]
    telvraag = Gespreksafbakening(vraag="Hoeveel eerstejaars?", sectoren=frozenset({"mbo"}), instellingen=("Albeda",))

    gekozen = vervolgvragen.kies(steps, telvraag.vraag, [_ZONDER_ALBEDA[0]], afbakening=telvraag)

    assert gekozen == ["Wat is de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?"]


# --- een deelcategorie "Totaal niet in onderwijs" is geen totaal (#1479) ---

_NIET_IN_ONDERWIJS = vervolgvragen.SCHEIDING.join(
    [
        "Perioden: 2024/'25 naar 2025/'26",
        "Sectorkamer: Sectorkamer zorg, welzijn en sport",
        "OnderwijspositieBasisjaar: Mbo zonder diploma (excl.extranei)",
        "PositieInVolgendStudiejaar: Totaal niet in onderwijs",
    ]
)


def test_totaal_niet_in_onderwijs_blijft_in_de_selectiedelen():
    jaren, delen = vervolgvragen._selectiedelen(_NIET_IN_ONDERWIJS)
    assert jaren == {2024, 2025}
    assert delen == [
        "Sectorkamer zorg, welzijn en sport",
        "Mbo zonder diploma (excl.extranei)",
        "Totaal niet in onderwijs",
    ]


@pytest.mark.parametrize(
    "waarde",
    [
        "Totaal",
        "Totaal mannen en vrouwen",
        "Totaal leeftijd",
        "Opleidingsfase totaal",
        "Totaal mbo (incl. extranei)",
        "Totaal met of zonder uitkering",
        "Totaal met en zonder inkomsten",
        "Totaal wel/niet onderwijsvolgend",
    ],
)
def test_een_echt_totaal_valt_nog_weg(waarde):
    assert vervolgvragen._selectiedelen(f"Perioden: 2024/'25 · Dimensie: {waarde}") == ({2024}, [])


@pytest.mark.parametrize(
    "waarde", ["Totaal in onderwijs", "Totaal niet-internationale studenten", "Totaal met een of meerdere uitkeringen"]
)
def test_een_totaal_over_een_deelcategorie_blijft(waarde):
    assert vervolgvragen._selectiedelen(f"Perioden: 2024/'25 · Dimensie: {waarde}") == ({2024}, [waarde])


def test_de_contextknop_noemt_niet_in_onderwijs():
    meta = KeyMeta(bron="cbs", dataset="85519NED", schooljaren=_JAREN, kolomtitels={"Studenten_1": "Studenten mbo"})
    cite = _cite(selectie=_NIET_IN_ONDERWIJS, maat="Studenten_1", data_key="cbs:85519NED:x")
    vragen = vervolgvragen.kandidaten_uit_context([cite], lambda key: meta)
    assert vragen and all("niet in onderwijs" in v for v in vragen)


# --- geen voorbeeldvraag belooft een significantietoets (#1480) ---


def _catalogusvragen(pad) -> list[str]:
    return [v for record in json.loads(pad.read_text(encoding="utf-8")) for v in record.get("voorbeeldvragen") or []]


@pytest.mark.parametrize("naam", ["cbs_datasets_ai.json", "cbs_datasets_enriched.json"])
@pytest.mark.parametrize("map_", ["data/02-prepared", "src/onderwijsbronnen/cbs/catalogusdata"])
def test_geen_catalogusvraag_belooft_een_significantietoets(map_, naam):
    from pathlib import Path

    pad = Path(__file__).parent.parent / "packages/onderwijsbronnen" / map_ / naam
    vragen = _catalogusvragen(pad)
    assert vragen
    assert [v for v in vragen if "significant" in v.casefold()] == []


def test_de_herschreven_vragen_staan_in_de_catalogus():
    vragen = {v for lijst in catalog.voorbeeldvragen().values() for v in lijst}
    assert "Hoe verschilt de uitstroom naar herkomst?" in vragen
    assert not any("significant" in v.casefold() for v in vragen)


@pytest.mark.parametrize(
    "vraag",
    ["Verschilt uitstroom significant naar herkomst?", "Is er een significant verschil tussen mannen en vrouwen?"],
)
def test_een_vraag_naar_significantie_is_geen_vervolgknop(vraag):
    """Een vangnet als een regeneratie van de catalogus zo'n vraag terugbrengt: de chat toetst niet."""
    assert not vervolgvragen._leesbaar(vraag)


# --- de profielinstelling bij een landelijk antwoord (#1720) ---
# Run 1 van de eval vervolgvragen-houden-instelling-vast (profiel Albeda): het antwoord rustte op landelijke data, dus
# de afbakening had geen instelling en `houd_instelling_vast` liet de knoppen zoals ze waren. Beide knoppen noemden
# Albeda noch landelijk. Met een profielinstelling zegt zo'n knop nu dat hij landelijk is.

_RUN_1 = (
    "Hoe verschilt het aantal eerstejaars in de techniek in het mbo naar vooropleiding?",
    "Wat is de meest voorkomende vooropleiding bij mbo-instromers?",
)
_MBO_LANDELIJK = Gespreksafbakening(vraag=_WAAROM, sectoren=frozenset({"mbo"}))


@pytest.mark.parametrize("knop", _RUN_1)
def test_een_knop_zonder_instelling_of_landelijk_wordt_landelijk_bij_een_profielinstelling(knop):
    uit = vervolgvragen.houd_profiel_vast(knop, _MBO_LANDELIJK, "Albeda")

    assert uit == f"{knop[:-1]}, landelijk?"


@pytest.mark.parametrize(
    ("knop", "verwacht"),
    [
        ("Hoeveel eerstejaars had Albeda in 2023/24?", "Hoeveel eerstejaars had Albeda in 2023/24?"),
        ("Hoe ontwikkelde de instroom zich landelijk?", "Hoe ontwikkelde de instroom zich landelijk?"),
        ("Hoeveel eerstejaars had het Grafisch Lyceum Rotterdam?", None),  # een andere instelling: valt af
    ],
)
def test_een_knop_die_de_instelling_of_landelijk_al_noemt_blijft(monkeypatch, knop, verwacht):
    monkeypatch.setattr(
        vervolgvragen.instelling,
        "genoemde_namen",
        lambda vraag: {"Grafisch Lyceum Rotterdam"} if "Grafisch Lyceum" in vraag else set(),
    )
    assert vervolgvragen.houd_profiel_vast(knop, _MBO_LANDELIJK, "Albeda") == verwacht


def test_zonder_profiel_of_met_een_instelling_in_de_afbakening_verandert_er_niets():
    knop = _RUN_1[1]
    assert vervolgvragen.houd_profiel_vast(knop, _MBO_LANDELIJK, None) == knop
    assert vervolgvragen.houd_profiel_vast(knop, _MBO_LANDELIJK, "") == knop
    # Eén instelling in de afbakening: daar zorgt `houd_instelling_vast` voor (#1351).
    assert vervolgvragen.houd_profiel_vast(knop, _ALBEDA, "Albeda") == knop


def test_kies_met_profielinstelling_geeft_alleen_knoppen_met_de_instelling_of_landelijk(monkeypatch):
    """De twee knoppen van run 1 als uitvoer van kies: de verklarende stap en een voorbeeldvraag uit de catalogus."""
    monkeypatch.setattr(vervolgvragen, "_beantwoordbaar", lambda dataset_id: (_RUN_1[1],))
    steps = [("get_duo_data", _laad("duo:duo-a:0", "duo-a"))]

    zonder = vervolgvragen.kies(steps, _WAAROM, [], afbakening=_MBO_LANDELIJK)
    met = vervolgvragen.kies(steps, _WAAROM, [], afbakening=_MBO_LANDELIJK, profielinstelling="Albeda")

    assert zonder == list(_RUN_1)
    assert met == [f"{knop[:-1]}, landelijk?" for knop in _RUN_1]
    assert all("Albeda" in knop or "landelijk" in knop for knop in met)
