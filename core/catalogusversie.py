"""Welke catalogusdata een omgeving draait (#361).

De CBS- en RIO/DUO-catalogus komen uit het pakket `onderwijsbronnen` (tot #910 de packages `onderwijsdata` en
`riodata`). Die waren git-dependencies, met de commit uit uv.lock; sinds #885 is het een workspace-lid (packages/), dat
uit dezelfde commit komt als de app.
Hun metadata heeft geen vcs-commit meer, dus noemt /version per pakket de commit van de chat-repo waaruit het image is
gebouwd (#888, `core/pakketherkomst.py`). /version noemde alleen de app-commit (#231), zodat niet te zien was dat
playground een catalogus-commit achter liep. Dit leest de gebouwde revisie uit de geïnstalleerde
package-metadata: geen netwerk, geen GitHub-HEAD.

UWV en ROA zitten niet als eigen package in de catalogus; hun dataversie staat in de statische
catalogusrecords van onderwijsbronnen (CH-46). Ook dat zonder download: de app laadt die data pas bij het
eerste gebruik. De CBS-vacaturetabellen (83599NED, 85081NED; #1291) staan ervoor, met hun laatste periode uit de
vastgelegde CBS-catalogus, zoals /api/bronactualiteit haar leest; UWV is een archief (`archief: true`).
"""

from functools import cache

from core.pakketherkomst import pakketversie

# Importnaam van de package, zoals in packages/<naam>/pyproject.toml.
PAKKETTEN = ("onderwijsbronnen",)


def _pakket(naam: str, commit: str | None) -> dict:
    versie = pakketversie(naam)
    return {"pakket": naam, "versie": versie, "commit": commit if versie else None}


def _cbs_manifest() -> dict | None:
    """Welke CBS-catalogus de package werkelijk levert (#370): revisie, consistentie en versheid.

    Uit `catalog_manifest()` van de package, volledig offline. None bij een package zonder
    manifest of een artefact dat niet te lezen is: /version blijft dan werken.
    """
    try:
        from onderwijsbronnen.cbs import catalog_manifest  # hier en niet bovenaan: zie arbeidsmarktversie

        manifest = catalog_manifest()
    except Exception:
        return None
    bouw = manifest.get("bouw") or {}
    return {
        "catalogusrevisie": manifest.get("catalogusrevisie"),
        "consistent": manifest.get("consistent"),
        "aantal": manifest.get("aantal"),
        "laatste_succesvolle_controle": bouw.get("laatste_succesvolle_controle"),
        "versheid": bouw.get("versheid"),
    }


@cache
def catalogusversie(commit: str | None = None) -> list[dict]:
    """Per pakket de versie en `commit`: de chat-commit waaruit het pakket komt (None als de build hem niet kent)."""
    pakketten = [_pakket(naam, commit) for naam in PAKKETTEN]
    for pakket in pakketten:
        if pakket["pakket"] == "onderwijsbronnen":
            pakket["manifest"] = _cbs_manifest()
    return pakketten


def catalogusdigest() -> str | None:
    """De digest van de catalogus die dit proces geladen heeft, met zijn bronvlaggen: `catalogus` in het manifest (#1029).

    `catalogusrevisie` zegt welk CBS-artefact is meegebouwd; dit zegt welke catalogus het manifest van een antwoord
    noemt. None als de catalogus niet laadt: /version blijft dan werken.
    """
    try:
        from tools import catalog  # hier en niet bovenaan: zie arbeidsmarktversie

        return catalog.catalogus_digest()
    except Exception:
        return None


def _arbeidsmarktbron(bron: str, dataset: str, records: list[dict], sleutel: str) -> dict:
    """De periode uit het catalogusrecord van `dataset`, letterlijk; None als het record ontbreekt."""
    periode = next((r.get("periode") for r in records if r.get(sleutel) == dataset), None)
    return {"bron": bron, "dataset": dataset, "periode": periode}


def _cbs_vacaturebron(dataset: str, records: list[dict]) -> dict:
    """De laatste periode van een CBS-tabel uit de vastgelegde catalogus (#1291); None als het record ontbreekt."""
    from core.bronactualiteit_overzicht import cbs_laatste_periode

    record = next((r for r in records if str(r.get("dataset_id", "")).split(":", 1)[-1] == dataset), None)
    return {"bron": "CBS", "dataset": dataset, "periode": cbs_laatste_periode(record) if record else None}


@cache
def arbeidsmarktversie() -> list[dict]:
    """De dataversie per arbeidsmarktbron: de CBS-vacaturetabellen van de chat, ROA en UWV (een archief), zonder download."""
    # Hier en niet bovenaan: server.py importeert deze module vóór de logging-setup, en tools trekt pandas mee.
    from onderwijsbronnen import roa, uwv
    from onderwijsbronnen.cbs import catalog_records

    from data import arbeidsmarkt
    from tools.arbeidsmarkt import ROA_ID, UWV_ID
    from tools.catalog import VACATURETABELLEN

    # De editie en het SIS-jaar van het bestand dat de app laadt (`roa_bestand`, #1091), uit het schema in de catalogus:
    # het venster Databronnen noemt ze zoals het bronblok van de dashboards en de bronregel in de chat.
    # Zonder ROA-record in de catalogus blijft /version werken, zonder editie.
    try:
        bestand = arbeidsmarkt.roa_bestand()
        roa_editie = {"editie": bestand.editie, "sis": arbeidsmarkt.roa_sis(bestand.themas)}
    except ValueError:
        roa_editie = {"editie": None, "sis": None}
    cbs_records = catalog_records()
    return [
        *(_cbs_vacaturebron(dataset, cbs_records) | {"archief": False} for dataset in VACATURETABELLEN),
        _arbeidsmarktbron("ROA", ROA_ID, roa.catalog(), "_roa_id") | {"archief": False} | roa_editie,
        # UWV werkt Open Match sinds mei 2023 niet meer bij: in de chat een archief (#1226).
        _arbeidsmarktbron("UWV", UWV_ID, uwv.catalog(live=False), "_ckan_id") | {"archief": True},
    ]
