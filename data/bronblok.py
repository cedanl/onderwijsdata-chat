"""Het bronblok van een dashboard (#904): per gebruikte bron wat de lading echt laadde.

De laders melden elk bestand dat ze met succes laadden (`core.brongebruik`): DUO in `_duo_load` van data/dashboards/duo_bronnen.py,
ROA in `_roa` van data/arbeidsmarkt.py, de vacatures van CBS (83599NED) in `_tabel` van data/vacatures_cbs.py, LCSK in
`_export` van data/dashboards/opleidingen.py. Een bron die niet laadde, meldt niets en staat er dus niet in;
hij staat in `niet_beschikbaar` (#901). Per dataset één regel, in de volgorde waarin het dashboard ze laadde:

- `bron`, `dataset`, `titel` en `url`: de titel uit de riodata-catalogus, zoals de chat de bron noemt
  (`catalogus_titel`), en dezelfde link als de bronregel in de chat en het rapport (`catalog.documentatie_url`): bij
  DUO de datasetpagina, bij CBS de StatLine-tabelpagina. Een bron die die functie niet kent (de Studiekeuzedatabase)
  houdt het http(s)-adres uit haar catalogusrecord.
- `editie`, `last_modified` en `peilmoment`: de versie van wat er geladen is. DUO: `last_modified` per bestand (#717)
  en het peilmoment in de woorden van de bronregel in de chat ("versie van 08-04-2026"), met dezelfde regel: is
  `metadata_modified` van het pakket later dan `last_modified`, dan is die dag de versie (`tools/bestandsversie.py`,
  #1593). Een bestand met het jaar in de kolomnaam en een jaarkolomregel met peilmoment (gediplomeerde-mbo-studenten)
  noemt de peildatum van het nieuwste kolomjaar ("peildatum 1 oktober 2025"), uit `kolomjaar` van de melding. ROA: de editie uit het schema van riodata, het SIS-jaar uit de thema's van het bestand (`sis`, #1091) en de
  kolom `versie` van het bestand.
  CBS 83599NED (de vacatures, #1225): geen editie; het peilmoment is het laatste kwartaal en het gemiddelde dat de
  dashboards tonen ("2026 3e kwartaal; gemiddelde 2025 4e kwartaal t/m 2026 3e kwartaal"), met de licentie (CC BY 4.0),
  titel en link uit de melding, en `voorlopig_jaren` de kwartalen daarvan die CBS voorlopig noemt.
  LCSK (de Studiekeuzedatabase, dashboard Opleidingen): het versienummer van de export als editie, en als peilmoment
  versie, exportdatum, NSE-jaar en 1cijferHO-jaar; `vermelding` is de bronregel met de zin die LCSK verplicht stelt.
- `peildatum`: DUO de teldatum uit de DUO-beschrijving ("1 oktober"); bij CBS niets, het kwartaal staat in het peilmoment.
- Een bron met een editie in plaats van een versie per bestand (de financiën van DUO, #935; WOPI van UNL, #936): de
  lader meldt editie, peildatum en versie zelf (`tools/financien._bron`, `tools/wo_personeel._wopi`), en titel en link
  als de catalogus de bron niet kent.
- `voorlopig` en `voorlopig_jaren`: de jaren die de DUO-beschrijving voorlopig noemt (gepind met de catalogus); bij
  CBS de voorlopige kwartalen uit de Perioden van de tabel.
- `licentie`: alleen bij een bron die haar meldt (CBS: CC BY 4.0).
- `opgehaald_op`: het vroegste ophaalmoment van de bestanden, ISO met tijdzone.
"""

import functools
from collections.abc import Callable, Iterable, Mapping

import onderwijsbronnen

# Direct, niet via het pakket `tools`: dat registreert de chattools, en twee daarvan laden de dashboards
# (tests/test_importcyclus.py).
import tools.bestandsversie as bestandsversie
import tools.catalog as catalog
import tools.periode as periode
from data import arbeidsmarkt
from tools.scopeprofiel import dataset_id


@functools.cache
def _catalogus() -> dict[str, dict]:
    """Het catalogusrecord per dataset-ID, met het ID zoals de rest van de chat het leest (`scopeprofiel.dataset_id`,
    één lijst, #967/#971). De Studiekeuzedatabase staat niet in "all": de chat zoekt haar alleen waar de sleutel staat."""
    records = (*onderwijsbronnen.catalog(source="all"), *onderwijsbronnen.catalog(source="skdb"))
    return {dataset: record for record in records if (dataset := dataset_id(record))}


def _duo(meldingen: list[Mapping]) -> dict:
    """De bestanden van één DUO-dataset, elk één keer, en de jongste versie onder hen als peilmoment."""
    bestanden = {
        m["resource"]: {
            "resource": m["resource"],
            "resource_id": m.get("resource_id"),
            "last_modified": m.get("last_modified"),
        }
        for m in meldingen
    }
    versies = [b["last_modified"] for b in bestanden.values() if isinstance(b["last_modified"], str)]
    # Het peilmoment met dezelfde regel als de bronregel in de chat (`bestandsversie.peilmoment`, #1593): een bestand
    # met het jaar in de kolomnaam noemt de peildatum van het nieuwste kolomjaar, anders de versie, waarbij een
    # last_modified ouder dan metadata_modified van het pakket niet de versie is.
    dagen = [dag for m in meldingen if (dag := bestandsversie.versiedag(m))]
    jaren = [jaar for m in meldingen if isinstance(jaar := m.get("kolomjaar"), int)]
    kolompeilmoment = periode.kolompeilmoment(meldingen[0].get("dataset"), max(jaren, default=None))
    return {
        "bestanden": list(bestanden.values()),
        "last_modified": max(versies, default=None),
        "peilmoment": kolompeilmoment or bestandsversie.in_woorden(max(dagen, default=None)),
    }


def _cbs(meldingen: list[Mapping]) -> dict:
    """De vacatures van CBS 83599NED (#1225): het laatste kwartaal en het gemiddelde, de voorlopige kwartalen daarvan,
    de licentie, en titel en link uit de melding (de CBS-tabellen staan niet in de catalogus van `_catalogus`)."""
    melding = meldingen[0]
    gemiddeld = melding.get("gemiddeld_over") or []
    delen = [
        melding.get("laatste_periode"),
        f"gemiddelde {gemiddeld[0]} t/m {gemiddeld[-1]}" if len(gemiddeld) > 1 else None,
    ]
    voorlopig = [str(p) for p in melding.get("voorlopig_perioden") or []]
    return {
        "titel": melding["titel"],
        "url": melding["url"],
        "licentie": melding.get("licentie"),
        "peilmoment": "; ".join(d for d in delen if d) or None,
        "voorlopig": bool(voorlopig),
        "voorlopig_jaren": voorlopig,
    }


def _roa(meldingen: list[Mapping]) -> dict:
    """Editie, SIS-jaar en versie van het geladen bestand, in dezelfde woorden als de bronregel in de chat (#1091)."""
    melding = meldingen[0]
    editie, sis, versie = melding.get("editie"), melding.get("sis"), melding.get("versie")
    return {
        "editie": editie,
        "sis": sis,
        "versie": versie,
        "peilmoment": arbeidsmarkt.roa_peiltekst(editie, sis, versie),
    }


def _lcsk(meldingen: list[Mapping]) -> dict:
    """De export van de Studiekeuzedatabase: het versienummer, de jaren en de vermelding die LCSK bij elke uiting
    verplicht stelt (art. 4 van de leveringsvoorwaarden: de zin, de link en de versie)."""
    melding = meldingen[0]
    return {
        "editie": melding.get("versie"),
        "peilmoment": melding.get("peilmoment"),
        "vermelding": melding["vermelding"],
    }


def _editie(meldingen: list[Mapping]) -> dict:
    melding = meldingen[0]
    editie, versie = melding.get("editie"), melding.get("versie")
    delen = [f"editie {editie}" if editie else None, f"versie van {versie}" if versie else None]
    uit = {
        "editie": editie,
        "peildatum": melding.get("peildatum"),
        "peilmoment": ", ".join(d for d in delen if d) or None,
    }
    return uit | {k: melding[k] for k in ("titel", "url") if melding.get(k)}


_VERSIE: dict[str, Callable[[list[Mapping]], dict]] = {"DUO": _duo, "CBS": _cbs, "ROA": _roa, "LCSK": _lcsk}
# Per dataset, vóór de regel van de bron: de financiën zijn DUO, maar zonder bestanden met een eigen versie.
_VERSIE_PER_DATASET: dict[str, Callable[[list[Mapping]], dict]] = {
    "financien": _editie,
    "unl:wopi": _editie,
    # DUO's indicatoren per instelling (jaardocument mbo, #1537): een editie per jaar, geen bestand in de catalogus.
    "duo:mbo_indicatoren": _editie,
}


def _http(url: object) -> str | None:
    """Alleen een http(s)-adres wordt een link, zoals in `catalog.documentatie_url`: de regel komt in HTML terecht."""
    return url if isinstance(url, str) and url.lower().startswith(("https://", "http://")) else None


def _regel(bron: str, dataset: str, meldingen: list[Mapping]) -> dict:
    record = _catalogus().get(dataset, {})
    tijd = (record.get("_zoekkaart") or {}).get("tijd") or {}
    voorlopig = [str(j) for j in tijd.get("voorlopig") or []]
    return {
        "bron": bron,
        "dataset": dataset,
        "titel": record.get("bron") or dataset,
        "url": catalog.documentatie_url(dataset) or _http((record.get("documentatie") or {}).get("url")),
        "editie": None,
        "last_modified": None,
        "peilmoment": None,
        "peildatum": tijd.get("peildatum"),
        "voorlopig": bool(voorlopig),
        "voorlopig_jaren": voorlopig,
        **(_VERSIE_PER_DATASET.get(dataset) or _VERSIE[bron])(meldingen),
        "opgehaald_op": min(m["opgehaald_op"] for m in meldingen),
    }


def blok(gemeld: Iterable[Mapping]) -> list[dict]:
    """De regels van het bronblok uit de meldingen van één lading; een dataset met meer bestanden is één regel."""
    per_dataset: dict[tuple[str, str], list[Mapping]] = {}
    for melding in gemeld:
        per_dataset.setdefault((melding["bron"], melding["dataset"]), []).append(melding)
    return [_regel(bron, dataset, meldingen) for (bron, dataset), meldingen in per_dataset.items()]
