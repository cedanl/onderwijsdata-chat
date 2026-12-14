#!/usr/bin/env python
"""
Bron-ping: één aanroep per bron door de toollaag van de chat, zonder LLM (#627).

Gebruik:
    uv run python scripts/bronping.py                # elke bron één keer; exitcode 1 zodra één bron niet antwoordt
    uv run python scripts/bronping.py --alleen rio   # komma-gescheiden: cbs, duo, rio, inspectie, kaart, collegegeld, skdb
    uv run python scripts/bronping.py --sweep --rapport bronping-sweep.json
                                                     # plus de sweep over elke CBS-, DUO- en RIO-dataset (#869)

De CI-job `bron:ping` draait dit gepland op main (.gitlab-ci.yml). Een verwijderde API (RIO v2 gaf op
19-10-2026 HTTP 410 op elke aanroep), een gewijzigd filtercontract (HTTP 400) of een onbereikbare bron
komt zo bij de beheerder binnen in plaats van via een gebruiker: pytest mockt de bronnen en /health
toetst er geen. Dezelfde code als de chat (tools.cbs, tools.duo, tools.rio_instelling en de GeoJSON van
de kaart), met de selecties van de ijkwaarden (tests/ijkwaarden/harnas.py). Waarden vergelijkt dit niet:
dat doet scripts/ijkwaarden.py.

De tabel met het wettelijk collegegeld (tools/collegegeld.py, #729) haalt de chat niet bij een bron op: haar ping
vraagt het lopende studiejaar door de tool en wordt rood zodra dat er niet in staat. Zo komt rond 1 september de
jaarlijkse controle tegen de wettekst (docs/promoten.md, "Jaarlijks") vanzelf binnen.

Zo ook de vaste DUO-bestanden achter de mbo-eerstejaars (#924) en de ingeschrevenen per hoofdgroep (#934) van de
dashboards (data/dashboards/duo_bronnen.py): de ping duo-instroom-mbo wordt rood zodra DUO een jaar publiceert dat er niet in staat,
of de volgorde verschuift. Een vaste lijst houdt de pytest-job zonder netwerk; deze ping is de live controle erop.

De Studiekeuzedatabase (SKDB) vraagt voor de export een sleutel van LCSK, en die staat niet in CI (afspraak #878,
04-11: alleen als secret in de clusters). Haar ping leest daarom de openbare OpenAPI-spec en wordt rood zodra
`/export/json` of een tabel die get_studiekeuze leest er niet meer in staat (onderwijsbronnen.skdb.spec).

Met --sweep volgt een goedkope controle van elke dataset die de chat kan opvragen (scripts/bronsweep.py, #869): een
afwijking daar is een waarschuwing in de log en het rapport, de exitcode blijft die van de pings.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from onderwijsbronnen.duo import financien as xbrl
from onderwijsbronnen.duo import herkomst as hk
from onderwijsbronnen.duo import kwaliteitsafspraken as ka
from onderwijsbronnen.duo import mbo_locaties as ml
from onderwijsbronnen.duo import studentenprognoses_ho as sp
from onderwijsbronnen.skdb import spec as skdb_spec

from data.dashboards import duo_bronnen
from scripts import bronsweep
from tests.ijkwaarden import harnas
from tools import (
    cbs,
    collegegeld,
    duo,
    fouten,
    fusies,
    inspectie,
    inspectie_vo,
    mbo_indicatoren,
    plot,
    rio_instelling,
)

_MAX_DETAIL = 200
_PROVINCIES = 12
# Op 1 oktober 2026 noemden 164 besturen mbo; minder dan dit is een kapot of half bestand (#749).
_MIN_MBO_BESTUREN = 100
# Vo-afdelingen in het po-so-vo-bestand: op 01-11-2026 3634 (#881).
_MIN_VO_AFDELINGEN = 3000
# De editie 2026 heeft 54 mbo-instellingen; minder dan dit is een kapot of half bestand (#727).
_MIN_MBO_INSTELLINGEN = 40
_AERES = "30TX"  # de instellingscode achter de RIO-ijkwaarde rio-aeres-hogeschool
# Vonk, KW1C, Firda, Drenthe College Terra en Talland: vijf van de zes instellingen met een fusie binnen de
# DUO-reeksen 2021-2025 (onderzoek #728, 04-11-2026). Elk hoort de vaste fusieregel te krijgen.
FUSIES_IN_REEKS = ("25EF", "04FO", "08PG", "25PW", "25PT")
# De zesde, Landstede, nam een vmbo-school op (Morgen College, WVO); die hoort niet in de regel bij een mbo-reeks
# (#937). Noemt de regel haar toch, dan geeft RIO de wet niet meer zoals de chat hem leest.
VO_VOORGANGERS = {"01AA": "02EX"}
_DUO_REEKS = (2021, 2025)


@dataclass(frozen=True)
class Ping:
    id: str
    bron: str  # cbs | duo | rio | inspectie | kaart | collegegeld | skdb
    omschrijving: str
    haal: Callable[[], str | dict]  # de aanroep, zoals de chat hem doet
    bewijs: Callable[[dict], str | None]  # waarom de uitkomst geen echt antwoord is; None als ze dat wel is


@dataclass(frozen=True)
class Uitslag:
    ping: Ping
    ok: bool
    detail: str = ""
    duur: float = 0.0


def _ijkpunt(id: str) -> harnas.Ijkpunt:
    return next(p for p in harnas.IJKPUNTEN if p.id == id)


def _rijen(uitkomst: dict) -> str | None:
    return None if uitkomst.get("totaal_rijen") or uitkomst.get("opgehaalde_rijen") else "geen rijen in het antwoord"


def _cbs() -> str:
    s = _ijkpunt("cbs-hbo-voltijd-2024").selectie
    return cbs.get_cbs_data(s["dataset"], filters={**s["dimensies"], "Perioden": s["periode"]})


def _duo() -> str:
    s = _ijkpunt("duo-hu-voltijd-2024").selectie
    return duo.get_duo_data(s["dataset"], s["resource"])


def _rio() -> str:
    return rio_instelling.get_rio_instelling(_ijkpunt("rio-aeres-hogeschool").selectie["volledigeNaam"])


def _rio_bewijs(uitkomst: dict) -> str | None:
    codes = [i.get("code") for i in uitkomst.get("instellingen") or []]
    return None if _AERES in codes else f"instelling {_AERES} ontbreekt (gevonden: {codes})"


def _fusies() -> dict:
    # Dezelfde weg als een DUO-reeks per instelling (dekking.van): RIO-voorgangers, dagcache, vaste regel (#728).
    return {code: list(fusies.in_reeks({code: code}, _DUO_REEKS)) for code in (*FUSIES_IN_REEKS, *VO_VOORGANGERS)}


def _fusies_bewijs(uitkomst: dict) -> str | None:
    zonder = [code for code in FUSIES_IN_REEKS if not uitkomst.get(code)]
    vo = [
        f"{code} noemt {vo}"
        for code, vo in VO_VOORGANGERS.items()
        if any(f"({vo})" in r for r in uitkomst.get(code) or [])
    ]
    fouten = ([f"geen fusieregel voor {', '.join(zonder)}"] if zonder else []) + (
        [f"vo-voorganger in de regel: {', '.join(vo)}"] if vo else []
    )
    return "; ".join(fouten) or None


def _kaart() -> dict:
    # Dezelfde lader als create_choropleth_map; privé omdat niets anders in de app hem nodig heeft.
    return plot._load_geojson("provincie")


def _inspectie() -> dict:
    # Dezelfde weg als de chat: overzicht, schooljaarpagina, document, bg-bestand (#749).
    bestand = inspectie.haal_peilbestand()
    return {"peildatum": bestand.peildatum, "mbo_besturen": len(inspectie.oordelen_mbo(bestand))}


def _inspectie_bewijs(uitkomst: dict) -> str | None:
    n = uitkomst.get("mbo_besturen", 0)
    return (
        None if n >= _MIN_MBO_BESTUREN else f"{n} mbo-besturen in het bg-bestand, minstens {_MIN_MBO_BESTUREN} verwacht"
    )


def _inspectie_vo() -> dict:
    # Dezelfde weg als get_inspectieoordeel_vo: het po-so-vo-bestand uit hetzelfde document, gefilterd op vo (#881).
    bestand = inspectie_vo.haal_peilbestand_vo()
    return {"peildatum": bestand.peildatum, "vo_afdelingen": len(inspectie_vo.afdelingen_vo(bestand.rijen))}


def _inspectie_vo_bewijs(uitkomst: dict) -> str | None:
    n = uitkomst.get("vo_afdelingen", 0)
    return (
        None
        if n >= _MIN_VO_AFDELINGEN
        else f"{n} vo-afdelingen in het po-so-vo-bestand, minstens {_MIN_VO_AFDELINGEN} verwacht"
    )


def _mbo_indicatoren() -> dict:
    # Dezelfde weg als de chat: indicatorenpagina, nieuwste xlsx-editie, de koppen en regels van de tool (#727).
    gelezen = mbo_indicatoren.haal_editie()
    return {"editie": gelezen.jaar, "instellingen": len(gelezen.instellingen)}


def _mbo_indicatoren_bewijs(uitkomst: dict) -> str | None:
    n = uitkomst.get("instellingen", 0)
    return None if n >= _MIN_MBO_INSTELLINGEN else f"{n} instellingen, minstens {_MIN_MBO_INSTELLINGEN} verwacht"


# Zoveel eenheden per sector staan er minstens in het laatste verslagjaar van DUO's verantwoording uit XBRL; editie
# 2021-2025: mbo 53, hbo 35, wo 18 (#935).
_MIN_FINANCIEN = {"MBO": 45, "HBO": 30, "WO": 15}


def _financien() -> dict:
    # Dezelfde weg als get_bestuursfinancien: de pagina, de nieuwste editie en de vier bestanden, soft 404 herkend (#935).
    gelezen = xbrl.laad()
    laatste = gelezen.editie.laatste_jaar
    per_sector = {s: sum(r.sector == s and r.verslagjaar == laatste for r in gelezen.rijen) for s in _MIN_FINANCIEN}
    return {"editie": gelezen.editie.jaren, "eenheden": per_sector}


def _financien_bewijs(uitkomst: dict) -> str | None:
    te_weinig = [f"{s} {n}" for s, n in uitkomst.get("eenheden", {}).items() if n < _MIN_FINANCIEN[s]]
    return f"te weinig eenheden in het laatste verslagjaar: {', '.join(te_weinig)}" if te_weinig else None


# Zoveel instellingen staan er minstens in de totaalrijen van de kwaliteitsafspraken; levering 2026: 55 bij de vsv, 54
# bij het startersresultaat.
_MIN_KWALITEITSAFSPRAKEN = 45


def _kwaliteitsafspraken() -> dict:
    # Dezelfde weg als get_kwaliteitsafspraken_mbo: de indexpagina, de nieuwste levering en het bestand, soft 404
    # herkend, elk gelezen tabblad door zijn eigen parser (een gewijzigde kop is een fout, dus een rode ping).
    gelezen = ka.laad()
    instellingen = {
        sleutel: len({r.instellingscode for r in tabel.rijen if r.soort == "instelling"})
        for sleutel, tabel in gelezen.tabellen.items()
    }
    return {
        "levering": gelezen.levering.jaar,
        "bestand": gelezen.levering.bestand,
        "peildatum": gelezen.levering.peildatum,
        "instellingen": instellingen,
        "onbekende_tabbladen": list(gelezen.onbekende_tabbladen),
    }


def _kwaliteitsafspraken_bewijs(uitkomst: dict) -> str | None:
    """Rood bij een levering of bestandsnaam die niet is nagekeken, een nieuw tabblad of te weinig instellingen: dan
    moet iemand de kopregels en de definities naast de nieuwe levering leggen (en BEKENDE_LEVERING ophogen)."""
    meldingen = []
    if uitkomst.get("levering") != ka.BEKENDE_LEVERING or uitkomst.get("bestand") != ka.BEKEND_BESTAND:
        meldingen.append(
            f"nieuwe levering of bestandsnaam: {uitkomst.get('bestand')} (nagekeken: {ka.BEKEND_BESTAND}); loop de "
            "kopregels en definities na"
        )
    if onbekend := uitkomst.get("onbekende_tabbladen"):
        meldingen.append(f"onbekende tabbladen: {', '.join(onbekend)}")
    te_weinig = [f"{s} {n}" for s, n in (uitkomst.get("instellingen") or {}).items() if n < _MIN_KWALITEITSAFSPRAKEN]
    if s := ", ".join(te_weinig):
        meldingen.append(f"te weinig instellingen: {s}")
    return "; ".join(meldingen) or None


# Zoveel locatierijen staan er minstens in elk locatiebestand; 2021-2025: 563 tot 940 (verwisseld: 940 en 915 zijn de
# aanbiedersrijen van 2021 en 2022 onder de naam 02).
_MIN_MBO_LOCATIES = 450


def _mbo_locaties() -> dict:
    # Dezelfde weg als get_mbo_studenten_locatie: de indexpagina en elk CSV, soft 404 herkend, elke kop door de parser
    # (een onbekende kolom is een fout, dus een rode ping).
    gelezen = ml.laad()
    laatste = gelezen.jaren()[-1]
    return {
        "jaren": gelezen.jaren(),
        "bestanden": sorted(t.bestand.naam for t in gelezen.tabellen),
        "publicatiedatum": gelezen.tabel(ml.LOCATIE, laatste).bestand.publicatiedatum,
        "peildatums": {t.bestand.naam: t.bestand.peildatum for t in gelezen.tabellen},
        "verwisseld": gelezen.verwisseld(),
        "locaties": {str(j): len(gelezen.tabel(ml.LOCATIE, j).rijen) for j in gelezen.jaren()},
    }


def _mbo_locaties_bewijs(uitkomst: dict) -> str | None:
    """Rood bij een nieuw jaar, een nieuwe publicatiedatum of bestandsnaam, een andere peildatum dan 1 oktober, een
    verwisseling in een ander jaar, of te weinig locaties: dan moet iemand de kop en de definities naast het nieuwe
    bestand leggen (en BEKENDE_JAREN, BEKENDE_PUBLICATIEDATUM en BEKEND_VERWISSELD bijwerken)."""
    meldingen = []
    jaren = list(uitkomst.get("jaren") or [])
    if jaren != list(ml.BEKENDE_JAREN):
        meldingen.append(f"andere jaren: {jaren} (nagekeken: {list(ml.BEKENDE_JAREN)}); loop de kop en definities na")
    bekend = sorted(n.format(jaar=j) for j in ml.BEKENDE_JAREN for n in ml.BESTANDSNAMEN.values())
    if nieuw := sorted(set(uitkomst.get("bestanden") or []) - set(bekend)):
        meldingen.append(f"nieuwe bestandsnaam: {', '.join(nieuw)}")
    if uitkomst.get("publicatiedatum") != ml.BEKENDE_PUBLICATIEDATUM:
        meldingen.append(
            f"nieuwe levering: publicatiedatum {uitkomst.get('publicatiedatum')} (nagekeken: {ml.BEKENDE_PUBLICATIEDATUM})"
        )
    afwijkend = [n for n, p in (uitkomst.get("peildatums") or {}).items() if not str(p or "").startswith(ml.PEILDATUM)]
    if afwijkend:
        meldingen.append(f"peildatum niet 1 oktober: {', '.join(afwijkend)}")
    if list(uitkomst.get("verwisseld") or []) != list(ml.BEKEND_VERWISSELD):
        meldingen.append(
            f"andere verwisselde jaren: {uitkomst.get('verwisseld')} (bekend: {list(ml.BEKEND_VERWISSELD)})"
        )
    te_weinig = [f"{j} {n}" for j, n in (uitkomst.get("locaties") or {}).items() if n < _MIN_MBO_LOCATIES]
    if s := ", ".join(te_weinig):
        meldingen.append(f"te weinig locaties: {s}")
    return "; ".join(meldingen) or None


# Zoveel rijen geeft de lezer minstens per nieuwste herkomstbestand (na het samenvoegen van de vo-rijen); 2021-2025:
# ho 16.676 tot 17.739, mbo 23.809 tot 25.693.
_MIN_HERKOMST_RIJEN = {hk.HO: 12_000, hk.MBO: 18_000}


def _herkomst() -> dict:
    # Dezelfde weg als get_studenten_herkomst: de indexpagina en per bestemming het nieuwste CSV, soft 404 herkend, elke
    # kop en onderwijssoort door de parser (een onbekende is een fout, dus een rode ping). De oudere jaren alleen op de
    # pagina: elk bestand is 7-9 MB.
    bestanden = hk.index()
    nieuwste = {b: hk.laad(b) for b in hk.BESTEMMINGEN}
    return {
        "jaren": {b: sorted(x.jaar for x in bestanden if x.bestemming == b) for b in hk.BESTEMMINGEN},
        "bestanden": sorted(x.naam for x in bestanden),
        "publicatiedatum": {b: d.bestand.publicatiedatum for b, d in nieuwste.items()},
        "peildatums": {x.naam: x.peildatum for x in bestanden},
        "voorlopig": sorted({x.jaar for x in bestanden if x.voorlopig}),
        "rijen": {b: len(d.rijen) for b, d in nieuwste.items()},
    }


def _herkomst_bewijs(uitkomst: dict) -> str | None:
    """Rood bij een nieuw jaar, een nieuwe publicatiedatum of bestandsnaam, een andere peildatum dan 1 oktober, een
    ander voorlopig jaar of te weinig rijen: dan moet iemand de kop, de onderwijssoorten en de definities naast het
    nieuwe bestand leggen (en BEKENDE_JAREN, BEKENDE_PUBLICATIEDATUM en BEKEND_VOORLOPIG bijwerken)."""
    meldingen = []
    for bestemming, jaren in (uitkomst.get("jaren") or {}).items():
        if list(jaren) != list(hk.BEKENDE_JAREN):
            meldingen.append(f"andere jaren {bestemming}: {jaren} (nagekeken: {list(hk.BEKENDE_JAREN)})")
    bekend = sorted(n.format(jaar=j) for j in hk.BEKENDE_JAREN for n in hk.BESTANDSNAMEN.values())
    if nieuw := sorted(set(uitkomst.get("bestanden") or []) - set(bekend)):
        meldingen.append(f"nieuwe bestandsnaam: {', '.join(nieuw)}")
    for bestemming, datum in (uitkomst.get("publicatiedatum") or {}).items():
        if datum != hk.BEKENDE_PUBLICATIEDATUM:
            meldingen.append(
                f"nieuwe levering {bestemming}: publicatiedatum {datum} (nagekeken: {hk.BEKENDE_PUBLICATIEDATUM})"
            )
    afwijkend = [n for n, p in (uitkomst.get("peildatums") or {}).items() if not str(p or "").startswith(hk.PEILDATUM)]
    if afwijkend:
        meldingen.append(f"peildatum niet 1 oktober: {', '.join(afwijkend)}")
    if list(uitkomst.get("voorlopig") or []) != list(hk.BEKEND_VOORLOPIG):
        meldingen.append(f"ander voorlopig jaar: {uitkomst.get('voorlopig')} (bekend: {list(hk.BEKEND_VOORLOPIG)})")
    te_weinig = [f"{b} {n}" for b, n in (uitkomst.get("rijen") or {}).items() if n < _MIN_HERKOMST_RIJEN.get(b, 0)]
    if s := ", ".join(te_weinig):
        meldingen.append(f"te weinig rijen: {s}")
    return "; ".join(meldingen) or None


# Zoveel rijen heeft het tabblad per instelling minstens; editie 2026: 1.188 (54 instellingen, 22 jaren).
_MIN_PROGNOSE_RIJEN = 900


def _studentenprognoses_ho() -> dict:
    # Dezelfde weg als get_duo_data op duo:studentenprognoses-ho (#1678): de pagina, het nieuwste xlsx (9 MB), soft 404
    # herkend, de kop en elke status en getalcel door de parser (een afwijking is een fout, dus een rode ping).
    gelezen = sp.laad()
    return {
        "bestand": gelezen.bestand.naam,
        "peildatum": gelezen.bestand.peildatum,
        "publicatiedatum": gelezen.bestand.publicatiedatum,
        "prognoseversie": gelezen.prognoseversie,
        "teljaren": list(gelezen.teljaren),
        "prognosejaren": list(gelezen.prognosejaren),
        "onbekende_tabbladen": list(gelezen.onbekende_tabbladen),
        "rijen": len(gelezen.rijen),
    }


def _studentenprognoses_ho_bewijs(uitkomst: dict) -> str | None:
    """Rood bij een nieuwe editie (bestandsnaam, publicatiedatum, prognoseversie), een andere peildatum, andere
    tel- of prognosejaren, een nieuw tabblad of te weinig rijen: dan legt iemand de kop, de jaren en de definities naast
    het nieuwe bestand (en werkt de BEKEND-constanten in duo/studentenprognoses_ho.py en het catalogusrecord bij)."""
    verwacht = {
        "bestand": sp.BEKEND_BESTAND,
        "peildatum": sp.BEKENDE_PEILDATUM,
        "publicatiedatum": sp.BEKENDE_PUBLICATIEDATUM,
        "prognoseversie": sp.BEKENDE_PROGNOSEVERSIE,
        "teljaren": list(sp.BEKENDE_TELJAREN),
        "prognosejaren": list(sp.BEKENDE_PROGNOSEJAREN),
        "onbekende_tabbladen": [],
    }
    meldingen = [
        f"ander(e) {veld}: {uitkomst.get(veld)} (nagekeken: {waarde})"
        for veld, waarde in verwacht.items()
        if uitkomst.get(veld) != waarde
    ]
    if (rijen := uitkomst.get("rijen") or 0) < _MIN_PROGNOSE_RIJEN:
        meldingen.append(f"te weinig rijen: {rijen}")
    return "; ".join(meldingen) or None


def _instroom_mbo() -> dict:
    # De vaste bestanden van de mbo-eerstejaars en -hoofdgroepen in de dashboards tegen wat DUO nu publiceert (#924, #934).
    return {"afwijkingen": duo_bronnen.instromende_mbo_afwijkingen()}


def _instroom_mbo_bewijs(uitkomst: dict) -> str | None:
    return "; ".join(uitkomst["afwijkingen"]) or None


def _skdb_bewijs(spec: dict) -> str | None:
    # De openbare spec tegen de export en de tabellen van get_studiekeuze; de sleutel staat niet in CI (#878).
    return "; ".join(skdb_spec.ontbreekt(spec)) or None


def _collegegeld_bewijs(uitkomst: dict) -> str | None:
    return None if "voltijd" in uitkomst else "geen bedrag voor het lopende studiejaar"


def _kaart_bewijs(uitkomst: dict) -> str | None:
    n = len(uitkomst.get("features") or [])
    return None if n >= _PROVINCIES else f"{n} vormen in de provincie-GeoJSON, minstens {_PROVINCIES} verwacht"


PINGS: tuple[Ping, ...] = (
    Ping("cbs-85423NED", "cbs", "hbo voltijd 2024/25 uit 85423NED (get_cbs_data)", _cbs, _rijen),
    Ping("duo-p01hoinges", "duo", "ingeschrevenen ho, bestand 3 (get_duo_data)", _duo, _rijen),
    Ping(
        "rio-aeres-hogeschool",
        "rio",
        "Aeres Hogeschool, bestuur en vestigingen (get_rio_instelling)",
        _rio,
        _rio_bewijs,
    ),
    Ping(
        "rio-fusies",
        "rio",
        "fusies binnen de DUO-reeks van vijf mbo-instellingen, zonder vo-voorganger bij Landstede (RIO-overgangen)",
        _fusies,
        _fusies_bewijs,
    ),
    Ping(
        "inspectie-bg",
        "inspectie",
        "nieuwste Inspectie-peilbestand per bestuur, mbo (bg.ods)",
        _inspectie,
        _inspectie_bewijs,
    ),
    Ping(
        "inspectie-po-so-vo",
        "inspectie",
        "nieuwste Inspectie-peilbestand per school, vo-afdelingen (po-so-vo.ods)",
        _inspectie_vo,
        _inspectie_vo_bewijs,
    ),
    Ping(
        "duo-indicatoren",
        "duo",
        "nieuwste editie indicatoren per mbo-instelling (xlsx)",
        _mbo_indicatoren,
        _mbo_indicatoren_bewijs,
    ),
    Ping(
        "duo-financien",
        "duo",
        "nieuwste editie van de financiële verantwoording uit XBRL, mbo/hbo/wo (get_bestuursfinancien)",
        _financien,
        _financien_bewijs,
    ),
    Ping(
        "duo-kwaliteitsafspraken",
        "duo",
        "nieuwste levering van de kwaliteitsafspraken mbo 2024-2027 (get_kwaliteitsafspraken_mbo)",
        _kwaliteitsafspraken,
        _kwaliteitsafspraken_bewijs,
    ),
    Ping(
        "duo-mbo-locaties",
        "duo",
        "mbo-studenten per onderwijslocatie en onderwijsaanbieder, alle jaren (get_mbo_studenten_locatie)",
        _mbo_locaties,
        _mbo_locaties_bewijs,
    ),
    Ping(
        "duo-herkomst",
        "duo",
        "herkomst van eerstejaars mbo en ho, het nieuwste jaar per bestemming (get_studenten_herkomst)",
        _herkomst,
        _herkomst_bewijs,
    ),
    Ping(
        "duo-studentenprognoses-ho",
        "duo",
        "studentenprognoses hbo en wo per instelling, nieuwste editie (get_duo_data duo:studentenprognoses-ho)",
        _studentenprognoses_ho,
        _studentenprognoses_ho_bewijs,
    ),
    Ping(
        "duo-instroom-mbo",
        "duo",
        "de jaren van instromende-mbo-studenten in de dashboards tegen de bestanden bij DUO",
        _instroom_mbo,
        _instroom_mbo_bewijs,
    ),
    Ping(
        "skdb-openapi",
        "skdb",
        "OpenAPI-spec van de Studiekeuzedatabase: /export/json en de tabellen van get_studiekeuze (zonder sleutel)",
        skdb_spec.haal_spec,
        _skdb_bewijs,
    ),
    Ping(
        "collegegeld-tabel",
        "collegegeld",
        "wettelijk collegegeld van het lopende studiejaar in de tabel (get_collegegeld)",
        collegegeld.get_collegegeld,
        _collegegeld_bewijs,
    ),
    Ping(
        "kaart-provincies",
        "kaart",
        "GeoJSON van de provincies, cartomap (create_choropleth_map)",
        _kaart,
        _kaart_bewijs,
    ),
)


def _kort(tekst: str) -> str:
    tekst = " ".join(tekst.split())
    return tekst if len(tekst) <= _MAX_DETAIL else tekst[: _MAX_DETAIL - 1] + "…"


def beoordeel(ping: Ping, uitkomst: str | dict) -> Uitslag:
    """Een echt antwoord of niet: de gecodeerde fout van de tool, platte tekst, of JSON zonder het bewijs."""
    if isinstance(uitkomst, str):
        if fouten.code(uitkomst) is not None:
            return Uitslag(ping, False, _kort(uitkomst))
        try:
            uitkomst = json.loads(uitkomst)
        except ValueError:
            return Uitslag(ping, False, _kort(uitkomst))
    if not isinstance(uitkomst, dict):
        return Uitslag(ping, False, f"onverwachte uitkomst ({type(uitkomst).__name__})")
    reden = ping.bewijs(uitkomst)
    return Uitslag(ping, reden is None, reden or "")


def ping(p: Ping) -> Uitslag:
    """Eén aanroep, met de tijd; elke exception uit de bron of het package is een rode ping."""
    start = time.monotonic()
    try:
        uitkomst = p.haal()
    except Exception as e:
        return Uitslag(p, False, f"{type(e).__name__}: {_kort(str(e))}", time.monotonic() - start)
    uitslag = beoordeel(p, uitkomst)
    return Uitslag(p, uitslag.ok, uitslag.detail, time.monotonic() - start)


def _regel(u: Uitslag) -> str:
    detail = f" — {u.detail}" if u.detail else ""
    return f"  {'ok' if u.ok else '! '}  {u.ping.bron:<5} {u.ping.id:<22} {u.duur:5.1f}s  {u.ping.omschrijving}{detail}"


def _argumenten(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Eén aanroep per bron door de toollaag van de chat (#627).")
    parser.add_argument(
        "--alleen",
        default="",
        help="komma-gescheiden bronnen: cbs, duo, rio, inspectie, kaart, collegegeld, skdb (standaard alle)",
    )
    parser.add_argument("--sweep", action="store_true", help="controleer ook elke CBS-, DUO- en RIO-dataset (#869)")
    parser.add_argument("--rapport", type=Path, help="schrijf de bevindingen van de sweep als JSON naar dit pad")
    return parser.parse_args(argv)


def _sweep(gekozen: set[str], rapport: Path | None) -> None:
    """De sweep over de gekozen bronnen, als tabel in de log en desgewenst als JSON; raakt de exitcode niet."""
    bronnen = [b for b in bronsweep.BRONNEN if not gekozen or b in gekozen]
    start = time.monotonic()
    bevindingen = bronsweep.voer_uit(bronsweep.controles(bronnen))
    duur = time.monotonic() - start
    print(f"\nSweep over elke dataset die de chat kan opvragen ({duur:.0f} s; een afwijking is een waarschuwing):")
    for b in bevindingen:
        print(bronsweep.regel(b))
    print(bronsweep.samenvatting(bevindingen))
    if rapport:
        rapport.write_text(json.dumps(bronsweep.rapport(bevindingen, duur), ensure_ascii=False, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    args = _argumenten(argv)
    gekozen = {b.strip() for b in args.alleen.split(",") if b.strip()}
    if onbekend := gekozen - {p.bron for p in PINGS}:
        print(f"Onbekende bron(nen): {', '.join(sorted(onbekend))}", file=sys.stderr)
        return 2
    uitslagen = [ping(p) for p in PINGS if not gekozen or p.bron in gekozen]
    print("Bron-ping, één aanroep per bron door de toollaag van de chat:")
    for u in uitslagen:
        print(_regel(u))
    if args.sweep:
        _sweep(gekozen, args.rapport)
    fout = [u for u in uitslagen if not u.ok]
    if fout:
        print(f"\n{len(fout)} van {len(uitslagen)} bronnen antwoordt niet: {', '.join(u.ping.bron for u in fout)}.")
        return 1
    print(f"\nBron-ping: alle {len(uitslagen)} bronnen antwoorden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
