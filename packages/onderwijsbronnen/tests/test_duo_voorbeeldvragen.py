"""Voorbeeldvragen in de DUO-catalogus horen bij hun eigen dataset (#1454).

`sectorale_ontwikkelpaden` droeg drie vragen over de functiemix (LB/LC/LD), met de hand
meegekomen bij het aanmaken van de catalogus. Deze tests vangen zo'n verwisseling:
een vraag die een andere dataset bij naam noemt, of een vraag die in meer datasets staat
dan de bekende sjabloonvragen hieronder.
"""

import json
import re
from collections import defaultdict
from importlib.resources import files
from pathlib import Path

import pytest

_DATA = files("onderwijsbronnen.duo").joinpath("data")
_SITE = Path(__file__).resolve().parents[1] / "docs" / "rio" / "duo_data.json"

BESTANDEN = {
    "duo_resources.json": lambda: _DATA.joinpath("duo_resources.json").read_text(encoding="utf-8"),
    "duo_resources_enriched.json": lambda: _DATA.joinpath("duo_resources_enriched.json").read_text(encoding="utf-8"),
    "docs/rio/duo_data.json": lambda: _SITE.read_text(encoding="utf-8"),
}

# Algemene sjabloonvragen die al in meer datasets stonden. Ze gaan niet over een andere
# dataset, maar zijn ook niet specifiek; een nieuwe dataset erbij laat deze test falen.
BEKENDE_GEDEELDE_VRAGEN: dict[str, frozenset[str]] = {
    vraag: frozenset(ids)
    for vraag, ids in {
        "In welke gemeenten zitten de meeste instellingen?": {
            "adressen_bo",
            "adressen_so",
            "adressen_vo",
            "adressen_mbo",
            "adressen_ho",
            "overzicht-erkenningen-ho",
        },
        "Hoe is de verdeling bijzonder vs. openbaar per gemeente?": {
            "adressen_bo",
            "adressen_so",
            "adressen_vo",
            "adressen_mbo",
            "adressen_ho",
        },
        "Welke instellingen hebben geen website geregistreerd?": {
            "adressen_bo",
            "adressen_so",
            "adressen_vo",
            "adressen_mbo",
            "adressen_ho",
        },
        "Welke opleidingen kennen het hoogste diplomarendement?": {"p04hogdipl", "gediplomeerde-mbo-studenten"},
        "Welke instellingen zijn er gevestigd in mijn gemeente?": {
            "mbo-studenten-per-instelling",
            "overzicht-erkenningen-ho",
        },
        "Hoe verhoudt dit zich tot andere jaren of regio's?": {
            "oordelen-v02",
            "wpoleerjaar",
            "rio_nfo_po_vo_vavo_mbo_ho-changelog",
            "p03hoinschr",
            "persbek_bo_en_sbo",
            "mbo_opleidingsaanbod-changelog",
            "ho_opleidingsoverzicht-changelog",
            "boschoolgewicht",
            "mibek_bo_en_sbo",
            "leerling_so_en_vso-v1",
            "mbo-studenten-per-sectorkamer-en-leerweg",
            "sectorale_ontwikkelpaden-changelog",
        },
        "Welke uitschieters zijn er te zien in de data?": {
            "oordelen-v02",
            "wpoleerjaar",
            "rio_nfo_po_vo_vavo_mbo_ho-changelog",
            "p03hoinschr",
            "persbek_bo_en_sbo",
            "mbo_opleidingsaanbod-changelog",
            "ho_opleidingsoverzicht-changelog",
            "boschoolgewicht",
            "mibek_bo_en_sbo",
            "leerling_so_en_vso-v1",
            "mbo-studenten-per-sectorkamer-en-leerweg",
            "sectorale_ontwikkelpaden-changelog",
        },
        "Wat zijn de meest recente cijfers voor Overig?": {
            "rio_nfo_po_vo_vavo_mbo_ho-changelog",
            "mbo_opleidingsaanbod-changelog",
            "ho_opleidingsoverzicht-changelog",
            "mbo-studenten-per-sectorkamer-en-leerweg",
            "sectorale_ontwikkelpaden-changelog",
        },
        "Wat zijn de meest recente cijfers voor PO/SO?": {"wpoleerjaar", "mibek_bo_en_sbo", "persbek_bo_en_sbo"},
        "Hoeveel leerlingen zijn er per onderwijstype en peiljaar?": {
            "pobestuur",
            "pogeslacht-v1",
            "pogemeente",
            "poswv",
            "poleerlingen-v1",
            "poleeftijd-v2",
            "popostcode4-v1",
            "wporeferentieniveau-v1",
            "wpo-eindscores",
            "wpoheroverweging-v1",
            "wpoadvies-v1",
            "poachtergrond",
            "wpozittenblijvers-v1",
            "weccluster-v1",
            "po-impulsgebied",
        },
        "Wat is de trend in leerlingenaantallen over 10 jaar?": {
            "pobestuur",
            "pogeslacht-v1",
            "pogemeente",
            "poswv",
            "poleerlingen-v1",
            "poleeftijd-v2",
            "popostcode4-v1",
            "wporeferentieniveau-v1",
            "wpo-eindscores",
            "wpoheroverweging-v1",
            "wpoadvies-v1",
            "poachtergrond",
            "wpozittenblijvers-v1",
            "weccluster-v1",
            "po-impulsgebied",
            "historische-leerlingenaantallen-po",
        },
        "Hoe is de M/V-verhouding per onderwijstype?": {"pobestuur", "pogeslacht-v1", "pogemeente", "poswv"},
        "Welke scholen zijn de afgelopen 5 jaar het sterkst gegroeid?": {
            "poleerlingen-v1",
            "poleeftijd-v2",
            "popostcode4-v1",
            "wporeferentieniveau-v1",
            "wpo-eindscores",
            "wpoheroverweging-v1",
            "wpoadvies-v1",
            "poachtergrond",
            "wpozittenblijvers-v1",
            "weccluster-v1",
            "historische-leerlingenaantallen-po",
        },
    }.items()
}


def _records(naam: str) -> list[dict]:
    return json.loads(BESTANDEN[naam]())


def _norm(tekst: str) -> str:
    return re.sub(r"[\s_\-]+", " ", tekst.lower()).strip()


@pytest.fixture(params=list(BESTANDEN), ids=list(BESTANDEN))
def records(request) -> list[dict]:
    return _records(request.param)


def test_geen_vraag_noemt_een_andere_dataset_bij_naam(records):
    namen = {r["_ckan_id"]: {_norm(r["_ckan_id"]), _norm(r["bron"])} for r in records}
    fout = [
        f"{r['_ckan_id']}: {vraag!r} noemt {ander}"
        for r in records
        for vraag in r.get("voorbeeldvragen") or []
        for ander, andere_namen in namen.items()
        if ander != r["_ckan_id"]
        and any(len(naam) >= 4 and re.search(rf"\b{re.escape(naam)}\b", _norm(vraag)) for naam in andere_namen)
    ]
    assert not fout, "\n".join(fout)


def test_geen_twee_datasets_met_dezelfde_vragenlijst(records):
    per_lijst = defaultdict(set)
    for r in records:
        vragen = tuple(r.get("voorbeeldvragen") or [])
        if vragen:
            per_lijst[vragen].add(r["_ckan_id"])
    fout = [
        f"{sorted(ids)} delen {list(vragen)}"
        for vragen, ids in per_lijst.items()
        if len(ids) > 1 and not all(ids <= BEKENDE_GEDEELDE_VRAGEN.get(v, frozenset()) for v in vragen)
    ]
    assert not fout, "\n".join(fout)


def test_een_vraag_staat_niet_in_twee_datasets(records):
    per_vraag = defaultdict(set)
    for r in records:
        for vraag in r.get("voorbeeldvragen") or []:
            per_vraag[vraag].add(r["_ckan_id"])
    fout = [
        f"{vraag!r} staat in {sorted(ids)}"
        for vraag, ids in per_vraag.items()
        if len(ids) > 1 and not ids <= BEKENDE_GEDEELDE_VRAGEN.get(vraag, frozenset())
    ]
    assert not fout, "\n".join(fout)


def test_sectorale_ontwikkelpaden_vraagt_naar_ontwikkelpaden_niet_naar_functiemix(records):
    (rec,) = [r for r in records if r["_ckan_id"] == "sectorale_ontwikkelpaden"]
    (functiemix,) = [r for r in records if r["_ckan_id"] == "functiemix"]
    vragen = rec["voorbeeldvragen"]
    assert len(vragen) == 3
    assert not set(vragen) & set(functiemix["voorbeeldvragen"])
    for vraag in vragen:
        assert "functiemix" not in vraag.lower(), vraag
        assert not re.search(r"\bL[ABCD]\b", vraag), vraag
    tekst = " ".join(vragen).lower()
    assert "ontwikkelpad" in tekst
    assert "opleiding" in tekst
    assert "slim" in tekst
