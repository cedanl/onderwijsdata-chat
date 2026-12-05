"""Opleidingen in het hbo en wo uit de Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (#957).

Eén tool, zes weergaven: per opleiding van een instelling (NSE naast landelijk, doorstroom, rendement, numerus
fixus), per landelijke studie (met de arbeidsmarkt van de SOI-rubriek en het ROA-opleidingstype), de toelating, de
numerus-fixuslijst en de doorstroom mbo-4 → hbo en bachelor → master. De bron staat aan waar
`STUDIEKEUZEDATABASE_API_KEY` gezet is (tools/beschikbaarheid.py): test en playground.

Wat hier in code staat en niet bij het model (ADR-001, epic #191):

- de instelling wordt een BRIN-code via de export zelf of via het register (`data.instellingen`); een mbo-instelling
  krijgt een vaste melding, want de bron heeft alleen hbo en wo;
- een opleiding wordt een CROHO-code, een studiecode of een naamfilter; bij meer studies met dezelfde naam kiest de
  gebruiker, de tool gokt niet;
- elke rij komt uit `onderwijsbronnen.skdb` (dezelfde functie als de snippet); afronden, sorteren en het landelijke
  oordeel ernaast doet het pakket, niet het model;
- de verplichte bronvermelding van LCSK (met het versienummer van de export) staat in de bronregel van elke uitkomst.
"""

from __future__ import annotations

import hashlib
import json
import math
import numbers
import re
from collections.abc import Mapping
from dataclasses import dataclass

import pandas as pd
from onderwijsbronnen import skdb

from core import actualiteit, config
from data import instellingen

from . import fouten, store
from .buiten_de_bron import ALLEEN_AANBIEDEN
from .schemas import TOOL_GET_STUDIEKEUZE

BRONNAAM = skdb.LEVERANCIER
BRONTITEL = "Studiekeuzedatabase"
# Het ID in het bron:id-contract; de tabel achter een uitkomst staat onder dit ID in de store.
DATASET = "skdb:studiekeuzedatabase"

WEERGAVEN = ("opleidingen", "studie", "toelating", "numerus_fixus", "doorstroom_mbo_hbo", "doorstroom_bachelor_master")
MAX_RIJEN = 15  # rijen in het toolresultaat; de hele tabel staat in de store (data_key)
MAX_THEMARIJEN = 3  # de NSE-thema's alleen bij zo weinig rijen, anders wordt het resultaat te lang
MAX_OPTIES = 15
# Onder dit aantal respondenten markeert de tool een NSE-oordeel als onzeker (zie NSE en docs/databronnen.md).
MIN_RESPONDENTEN = 30
_BRIN = re.compile(r"^\d{2}[A-Z]{2}$")
_CODE = re.compile(r"^\d{5}$")
_MBO = ("mbo", "roc", "mbo-instelling", "mbo-instellingen")

# --- vaste zinnen ----------------------------------------------------------------------------------------------

ALLEEN_HO = (
    "De Studiekeuzedatabase heeft alleen opleidingen van hogescholen en universiteiten (hbo en wo). Voor mbo-"
    "opleidingen staat er alleen in waar mbo-4-gediplomeerden in het hbo naartoe gaan (weergave doorstroom_mbo_hbo). "
    f"{ALLEEN_AANBIEDEN}"
)
NSE = (
    "NSE-oordelen zijn gewogen gemiddelden op een schaal van 1 (zeer ontevreden) tot 5 (zeer tevreden) uit de "
    "Nationale Studenten Enquête {nse}; nse_respondenten is het aantal antwoorden. Een verschil van een paar "
    "honderdsten is geen verschil. Een rij met nse_onzeker: true heeft minder dan 30 respondenten of geen bekend aantal: "
    "noem het oordeel en de thema's in die rij onzeker. Bij de thema's (nse_docenten, nse_toetsing, …) heeft de bron "
    "geen aantal respondenten per thema; het getoonde aantal is dat van het algemeen oordeel."
)
LANDELIJK = (
    "nse_oordeel_landelijk is het oordeel over dezelfde studie in dezelfde vorm over alle instellingen samen, zoals LCSK "
    "het berekent; geen gemiddelde van de rijen hierboven."
)
# De definities van doorstroom en rendement, voor de tool en het dashboard Opleidingen (data/dashboard_opleidingen.py).
DOORSTROOM_JAAR2 = "aandeel eerstejaars dat een jaar later nog aan dezelfde opleiding staat ingeschreven"
DIPLOMARENDEMENT = (
    "aandeel eerstejaars dat het diploma van de opleiding haalt binnen de nominale duur plus 1 jaar (voltijd en duaal) "
    "of plus 2 jaar (deeltijd)"
)
STUDIEVERLOOP = (
    "doorstroom_jaar2_pct: " + DOORSTROOM_JAAR2 + "; diploma_opleiding_pct: " + DIPLOMARENDEMENT + ". LCSK berekent "
    "beide uit 1cijferHO (collegejaar {jaar}, niet openbaar); de omvang van het cohort staat niet in de bron. Een leeg "
    "veld is leeg in de bron: noem geen getal, ook geen 0."
)
# Afspraken #878: wat een andere bron leidend heeft, geeft deze tool niet.
ANDERE_BRON = (
    "Aantallen studenten en eerstejaars staan hier niet: die komen uit DUO (get_maat of get_duo_data), want de "
    "Studiekeuzedatabase telt anders. Zo ook het wettelijk collegegeld (get_collegegeld) en de accreditatie "
    "(get_accreditatie)."
)
ARBEIDSMARKT = (
    "De arbeidsmarktcijfers (salaris, werkloosheid, baan op niveau) gaan over een SOI-rubriek: een bundel verwante "
    "studies, niet deze ene studie. Ze bestaan alleen voor voltijd hbo-bachelor, associate degree en wo-master; voor "
    "een wo-bachelor staan ze bij de master waar de meeste afgestudeerden naartoe gaan. Bron: CBS-microdata en de "
    "NAE/HBO-monitor, bewerkt door LCSK; geen reeks met CBS StatLine. roa_opleidingstype is de sleutel naar de "
    "ROA-cijfers (get_roa_benchmark); de aansluiting studie-baan komt uit ROA, niet hieruit."
)
TOELATING = (
    "Toelating: de wettelijke vooropleidingseisen (havo, vwo, mbo, aanvullende eisen) zoals LCSK ze uit de regeling "
    "(RATHO) overneemt, per opleiding, met de instellingen die dezelfde eisen noemen. Een instelling kan meer vragen "
    "(selectie, numerus fixus, deficiënties): verwijs voor zekerheid naar de instelling. Een profiel als 'EM, CM, NG, NT' "
    "betekent dat elk van die profielen toegang geeft."
)
RANGORDE = (
    "Dit is een rangorde op één cijfer uit de Studiekeuzedatabase. Zeg dat erbij, noem het aantal respondenten, en "
    "presenteer het niet als oordeel over de kwaliteit van een opleiding."
)
# #1392: zonder uitleg las het model `keren_meedoen` als "doet drie keer mee" of "staat niet in de bron".
NUMERUS_FIXUS = (
    "Numerus fixus: het aantal plaatsen (capaciteit) per taaltraject (voertaal) en studiejaar, met loting of "
    "decentrale selectie en de uiterste aanmelddatum (aanmelden_uiterlijk). keren_meedoen is het maximale aantal keren "
    "dat een kandidaat over de jaren aan de selectie voor deze opleiding mag meedoen: landelijk hoogstens 3, de "
    "instelling kan minder kiezen (bron: Studiekeuze123, https://www.studiekeuze123.nl/numerus-fixus/selectiepogingen). "
    "Het is geen aantal deelnemers of pogingen. Bij opleidingen staat het nieuwste studiejaar, opgeteld over de "
    "taaltrajecten."
)
DOORSTROOM_MBO = (
    "Doorstroom mbo-hbo: per mbo-4-kwalificatie (beroep_id van het doorstroombestand) het aantal en aandeel "
    "gediplomeerden dat naar een hbo-studie gaat, met rang 1 voor de grootste stroom. Het aandeel is van alle "
    "gediplomeerden van die mbo-opleiding, niet van wie doorstroomt."
)
DOORSTROOM_MASTER = (
    "Doorstroom bachelor-master: het aantal en aandeel afgestudeerden van de bachelor dat naar een master gaat, met "
    "rang 1 voor de grootste stroom."
)
# Review 08-C1/C4 (#962): een inner join en dropna lieten opleidingen zonder match verdwijnen (161 rijen werden 68).
KOPPELEN = (
    "brin en croho zijn de codes van RIO en DUO: met BRIN-code en opleidingscode vind je dezelfde opleiding in de "
    "DUO-bestanden (inschrijvingen, diploma's) en in RIO. Koppel zo: direct koppel_data(data_key, andere_key, "
    'sleutels) op brin en croho, zodat elke rij blijft, en geen eigen merge of how="left" in run_analysis; '
    "relatie(data_key, andere_key) alleen als die koppeling mislukt (geen sleutelkolom, geen rij beide). Filter "
    "vóór de koppeling niet op een lege score. Een rij zonder match houdt een leeg veld: zeg welke en waarom (andere "
    "bron, andere afbakening), vul nooit 0 in, en gooi geen rijen weg met dropna of een inner join. studiecode is een "
    "code van LCSK en niet altijd een CROHO-code."
)
# Review 08-B5 (#961): na "Meer studies passen …" haalde het model zelf drie studies op en beantwoordde ze allemaal.
# Na een formulier voor de vraag is formulier_voorleggen niet meer in de toolset (agent/run.py, #1306); dan stelt het
# model de keuze in tekst (#970).
KIES_EERST = (
    "Leg de gebruiker deze keuze voor met formulier_voorleggen; is formulier_voorleggen er niet meer, stel de keuze "
    "dan als vraag met deze opties in je antwoord. Wacht op het antwoord: haal geen studie of instelling op die de "
    "gebruiker niet koos, en geef nog geen cijfers."
)
# Toolbeperkingen in vaste woorden (#979, B1): het antwoord zei "de bron geeft de thema's alleen voor HU, niet
# landelijk", terwijl `studievormen` ze wel heeft. Wat een weergave weglaat, is een keuze van de tool, geen gat in de bron.
NIET_IN_DE_BRON = (
    "Staat iets niet in deze rijen, zeg dan dat deze weergave het niet geeft; zeg niet dat de bron het niet heeft, "
    "tenzij een voorbehoud dat zegt."
)
LANDELIJKE_THEMAS = (
    "Per opleiding staat hier het landelijke algemeen oordeel (nse_oordeel_landelijk), maar deze weergave geeft de "
    "landelijke thema's niet door. De bron heeft ze wel: de weergave studie (met de studiecode) geeft ze per vorm."
)
THEMAS_WEGGELATEN = (
    "De NSE-thema's (nse_docenten, nse_toetsing, …) staan niet in deze rijen omdat het er te veel zijn: een keuze van "
    "deze tool om het resultaat kort te houden, niet uit de bron. Ze staan in de hele tabel onder data_key (query_data)."
)
# S1 (#979): het antwoord zei geen bestand te kunnen klaarzetten. Een tabel van deze tool krijgt altijd de CSV-knop
# (tools/csv_export._EIGEN_VORM); het label is csv_export.KNOP, hier letterlijk want csv_export importeert via herlaad
# deze module (tests/test_studiekeuze.py houdt ze gelijk). De knop staat er alleen met de instelling "Geavanceerd" (#1269).
BESTAND = (
    "De app zet de hele tabel ({n} rijen) als CSV-bestand onder je antwoord, met de knop 'Download data als CSV'; die "
    "staat er als de gebruiker de instelling 'Geavanceerd' aan heeft. Zeg niet dat je geen bestand kunt geven: verwijs "
    "naar die knop en die instelling. Een eigen selectie maak je met query_data; die krijgt dezelfde knop."
)
OVERNEMEN = (
    "Neem de getallen letterlijk over en reken niet zelf; elk getal staat in `rijen`. Noem de bron met de bronregel: "
    "de vermelding van LCSK is verplicht."
)
_AFGEKAPT = "Er zijn {n} rijen; hier de eerste {m}. De hele tabel staat onder data_key (query_data, create_plot)."


@dataclass(frozen=True)
class Keuze:
    """Een aanroep na controle: de weergave met de opgeloste BRIN-code en opleiding (of studie)."""

    weergave: str
    brin: str | None = None
    instelling: str | None = None  # naam, voor de uitkomst
    croho: int | None = None
    naam: str | None = None
    soort_ho: str | None = None
    graad: str | None = None
    vorm: str | None = None
    plaats: str | None = None
    mbo: str | None = None
    alleen_numerus_fixus: bool = False
    sorteer: str = "naam"

    @property
    def laadargumenten(self) -> dict:
        """De aanroep die deze keuze opnieuw maakt (herladen, snippet): de BRIN in plaats van de naam en de code in
        plaats van een zoekterm, zodat dezelfde aanroep later dezelfde selectie geeft."""
        args = {
            "weergave": self.weergave,
            "instelling": self.brin,
            "opleiding": str(self.croho) if self.croho is not None else self.naam,
            "soort_ho": self.soort_ho,
            "graad": self.graad,
            "vorm": self.vorm,
            "plaats": self.plaats,
            "mbo_opleiding": self.mbo,
            "alleen_numerus_fixus": self.alleen_numerus_fixus or None,
            "sorteer": None if self.sorteer == "naam" else self.sorteer,
        }
        return {k: v for k, v in args.items() if v is not None}


def pakketaanroep(args: dict) -> tuple[str, dict]:
    """De functie van `onderwijsbronnen.skdb` en haar argumenten bij opgeloste laadargumenten: dezelfde voor de tool en
    de snippet (tools/snippet.py), zodat die twee per constructie dezelfde rijen geven."""
    weergave = args.get("weergave", "opleidingen")
    opleiding = args.get("opleiding")
    code = int(opleiding) if opleiding and _CODE.match(str(opleiding)) else None
    naam = None if code is not None else opleiding
    if weergave == "studie":
        return "studie", {"studiecode": code}
    if weergave == "doorstroom_bachelor_master":
        return "doorstroom_bachelor_master", {"studiecode": code}
    if weergave == "doorstroom_mbo_hbo":
        return "doorstroom_mbo_hbo", {
            k: v for k, v in {"mbo": args.get("mbo_opleiding"), "studiecode": code}.items() if v
        }
    if weergave == "numerus_fixus":
        kwargs = {"brin": args.get("instelling"), "croho": code, "naam": naam}
        return "numerus_fixus", {k: v for k, v in kwargs.items() if v is not None}
    if weergave == "toelating":
        kwargs = {
            "brin": args.get("instelling"),
            "croho": code,
            "naam": naam,
            "soort_ho": args.get("soort_ho"),
            "graad": args.get("graad"),
        }
        return "toelating", {k: v for k, v in kwargs.items() if v is not None}
    kwargs = {
        "brin": args.get("instelling"),
        "croho": code,
        "naam": naam,
        "soort_ho": args.get("soort_ho"),
        "graad": args.get("graad"),
        "vorm": args.get("vorm"),
        "plaats": args.get("plaats"),
        "alleen_numerus_fixus": args.get("alleen_numerus_fixus"),
        "sorteer": args.get("sorteer"),
    }
    return "opleidingen", {k: v for k, v in kwargs.items() if v is not None}


@actualiteit.Lading
def _export() -> skdb.Export:
    """De export van vandaag, één keer per TTL opgehaald (core/actualiteit.py); de sleutel uit core.config."""
    return skdb.lees(*skdb.haal_op(config.STUDIEKEUZEDATABASE_API_KEY))


# --- oplossen ----------------------------------------------------------------------------------------------------


def _instelling(tekst, export: skdb.Export) -> tuple[str, str] | str | None:
    """(BRIN, naam) van een hogeschool of universiteit in de export, None zonder instelling, of een vaste melding."""
    schoon = " ".join(str(tekst or "").split())
    if not schoon:
        return None
    if schoon.lower() in _MBO:
        return ALLEEN_HO
    namen = {r["brin"]: r["naam"] for r in skdb.instellingen(export)}
    if schoon.upper() in namen:
        return schoon.upper(), namen[schoon.upper()]
    profiel = instellingen.instellingsprofiel(schoon)
    if profiel is not None:
        if profiel.get("sector") == "mbo":
            return f"{profiel['naam']} is een mbo-instelling. {ALLEEN_HO}"
        brin = str(profiel.get("instellingscode") or "")
        if brin in namen:
            return brin, namen[brin]
        return f"{profiel['naam']} ({brin}) staat niet in de Studiekeuzedatabase. Noem geen cijfers. {ALLEEN_AANBIEDEN}"
    if _BRIN.match(schoon.upper()):
        return (
            f"BRIN-code {schoon.upper()} staat niet in de Studiekeuzedatabase (alleen hogescholen en universiteiten)."
        )
    # Op woordbegin, zoals de opleidingen (#960, #971): "school" vond als substring ook "Hogeschool Utrecht".
    treffers = sorted((r["brin"], r["naam"]) for r in skdb.instellingen(export, naam=schoon))
    if len(treffers) == 1:
        return treffers[0]
    if treffers:
        opties = "; ".join(f"{n} ({b})" for b, n in treffers[:MAX_OPTIES])
        return f"Meer instellingen passen bij {schoon!r}: {opties}. Geef de BRIN-code als je hem weet. {KIES_EERST} Geen gok."
    return (
        f"Onbekende instelling {schoon!r} in de Studiekeuzedatabase (109 hogescholen en universiteiten, ook "
        "niet-bekostigde). Geef de naam of BRIN-code. Geen gok."
    )


def _studie(tekst, export: skdb.Export, soort_ho, graad) -> int | str:
    """De studiecode van één landelijke studie, of een melding met de opties."""
    treffers = skdb.zoek_studies(export, str(tekst), soort_ho=soort_ho, graad=graad)
    exact = [t for t in treffers if str(t["studie"]).lower() == str(tekst).lower().strip()]
    if len(exact) == 1:
        return exact[0]["studiecode"]
    if len(treffers) == 1:
        return treffers[0]["studiecode"]
    if not treffers:
        return f"Geen studie {tekst!r} in de Studiekeuzedatabase{' met deze filters' if soort_ho or graad else ''}."
    opties = "; ".join(
        f"{t['studie']} ({t['soort_ho']} {t['graad']}, studiecode {t['studiecode']})" for t in treffers[:MAX_OPTIES]
    )
    meer = f" (en {len(treffers) - MAX_OPTIES} meer)" if len(treffers) > MAX_OPTIES else ""
    return (
        f"Meer studies passen bij {tekst!r}: {opties}{meer}. {KIES_EERST} Na de keuze: de studiecode als opleiding, of "
        "soort_ho en graad. Geen gok."
    )


def _tekst(waarde) -> str | None:
    schoon = " ".join(str(waarde or "").split())
    return schoon or None


def _keuze(
    export: skdb.Export,
    weergave,
    instelling,
    opleiding,
    soort_ho,
    graad,
    vorm,
    plaats,
    mbo_opleiding,
    alleen_numerus_fixus,
    sorteer,
) -> Keuze | str:
    weergave = str(weergave or "opleidingen").lower()
    if weergave not in WEERGAVEN:
        return f"Weergave '{weergave}' bestaat niet: kies uit {', '.join(WEERGAVEN)}."
    sorteer = str(sorteer or "naam").lower()
    if sorteer not in skdb.SORTERINGEN:
        return f"Sorteren op '{sorteer}' kan niet: kies uit {', '.join(skdb.SORTERINGEN)}."
    soort_ho = _tekst(soort_ho)
    if soort_ho and soort_ho.lower() not in ("hbo", "wo"):
        return ALLEEN_HO if soort_ho.lower() == "mbo" else "soort_ho is 'hbo' of 'wo'."
    soort_ho = soort_ho.upper() if soort_ho else None
    graad = _tekst(graad)
    if graad and graad.lower() not in skdb.overzicht.GRADEN:
        return "graad is 'bachelor', 'master' of 'associate degree'."
    vorm = _tekst(vorm)
    if vorm and vorm.lower() not in skdb.VORMEN.values():
        return "vorm is 'voltijd', 'deeltijd' of 'duaal'."
    gevonden = _instelling(instelling, export)
    if isinstance(gevonden, str):
        return gevonden
    brin, naam_instelling = gevonden or (None, None)
    opleiding = _tekst(opleiding)
    code = int(opleiding) if opleiding and _CODE.match(opleiding) else None
    graad = graad.lower() if graad else None
    vorm = vorm.lower() if vorm else None
    if weergave in ("studie", "doorstroom_bachelor_master"):
        if not opleiding:
            return f"Weergave {weergave} vraagt een opleiding: naam of studiecode van een landelijke studie."
        graad_studie = "bachelor" if weergave == "doorstroom_bachelor_master" else graad
        studiecode = code if code is not None else _studie(opleiding, export, soort_ho, graad_studie)
        if isinstance(studiecode, str):
            return studiecode
        return Keuze(weergave=weergave, croho=studiecode, soort_ho=soort_ho, graad=graad, vorm=vorm)
    if weergave == "doorstroom_mbo_hbo":
        mbo = _tekst(mbo_opleiding)
        if not mbo and not opleiding:
            return "Weergave doorstroom_mbo_hbo vraagt een mbo_opleiding (naam of beroep_id) of een hbo-opleiding."
        studiecode = None
        if opleiding:
            studiecode = code if code is not None else _studie(opleiding, export, "HBO", None)
            if isinstance(studiecode, str):
                return studiecode
        return Keuze(weergave=weergave, croho=studiecode, mbo=mbo)
    if weergave == "opleidingen" and not (brin or opleiding or _tekst(plaats) or alleen_numerus_fixus):
        return "Geef een instelling, een opleiding of een plaats: alle 4.400 opleidingsvormen tegelijk is te veel."
    if weergave == "toelating" and not (brin or opleiding):
        return "Weergave toelating vraagt een opleiding (naam of CROHO-code) of een instelling."
    return Keuze(
        weergave=weergave,
        brin=brin,
        instelling=naam_instelling,
        soort_ho=soort_ho,
        graad=graad,
        vorm=vorm,
        croho=code,
        naam=None if code is not None else opleiding,
        plaats=_tekst(plaats),
        alleen_numerus_fixus=bool(alleen_numerus_fixus) and weergave == "opleidingen",
        sorteer=sorteer if weergave == "opleidingen" else "naam",
    )


# --- uitkomst ----------------------------------------------------------------------------------------------------


def rijen(export: skdb.Export, args: dict) -> list[dict]:
    """De rijen van een aanroep met opgeloste laadargumenten; de snippet roept dezelfde pakketfunctie aan."""
    functie, kwargs = pakketaanroep(args)
    return getattr(skdb, functie)(export, **kwargs)


# De oorspronkelijke bron achter een weergave, voor de bronregel (#878): LCSK bewerkt, de herkomst wordt genoemd.
_HERKOMST = {
    "opleidingen": "studieverloop uit 1cijferHO{eencijfer}, bewerkt door LCSK",
    "studie": "studieverloop uit 1cijferHO{eencijfer}; arbeidsmarkt uit CBS-microdata en de NAE/HBO-monitor; bewerkt door LCSK",
    "toelating": "vooropleidingseisen uit de regeling (RATHO)",
    "numerus_fixus": "capaciteit uit Studielink",
    "doorstroom_mbo_hbo": "doorstroombestand mbo-hbo, bewerkt door LCSK",
}


def bronregel(herkomst: skdb.Herkomst, jaren: dict | None = None, weergave: str | None = None) -> str:
    """'Studiekeuzedatabase 26.6 (NSE 2026; studieverloop uit 1cijferHO 2025, bewerkt door LCSK), Landelijk Centrum
    Studiekeuze, export van 2026-11-06, opgehaald op 2026-11-09. Er is gebruik gemaakt …': versie en NSE-jaar zijn
    verplicht (art. 4.2); de exportdatum en de laaddatum zeggen welke lading het was (#981)."""
    jaren = jaren or {}
    delen = [f"NSE {jaren['nse']}"] if jaren.get("nse") and weergave in (None, "opleidingen", "studie") else []
    if weergave in _HERKOMST:
        eencijfer = f" {jaren['1cijferho']}" if jaren.get("1cijferho") else ""
        delen.append(_HERKOMST[weergave].format(eencijfer=eencijfer))
    versie = f" {herkomst.versie}" if herkomst.versie else ""
    toelichting = f" ({'; '.join(delen)})" if delen else ""
    datum = f", export van {herkomst.datum}" if herkomst.datum else ""
    return (
        f"{BRONTITEL}{versie}{toelichting}, {BRONNAAM}{datum}, opgehaald op {herkomst.laaddatum}. {skdb.VERPLICHTE_ZIN}"
    )


def met_hash(regel: str, sha256: str) -> str:
    """De bronregel met de eerste twaalf tekens van de sha256 van de geladen export, vóór de verplichte zin (#981). Voor
    de bronvermelding onder het antwoord en op het dashboard, niet voor het toolresultaat: het model heeft de hash niet
    nodig, en de cijferreeksen erin zouden als bewijsgetal gelden (agent/grounding.py)."""
    return regel.replace(f". {skdb.VERPLICHTE_ZIN}", f", sha256 {sha256[:12]}. {skdb.VERPLICHTE_ZIN}", 1)


def peilmoment(herkomst: skdb.Herkomst) -> str:
    """'versie 26.6, export van 2026-11-06, opgehaald op 2026-11-09': de lading in woorden, voor de store (#981)."""
    delen = [f"versie {herkomst.versie or 'onbekend'}", f"export van {herkomst.datum}" if herkomst.datum else None]
    return ", ".join([*(d for d in delen if d), f"opgehaald op {herkomst.laaddatum}"])


# Het peilmoment in de store is de lading plus de verplichte vermelding; de snippet neemt alleen de lading over.
_VERMELDING = "; "


def lading(known: store.KeyMeta | None) -> tuple[str, str] | None:
    """De lading achter een SKDB-tabel in de store: (peilmoment zonder de vermelding, sha256); None zonder (#981)."""
    if known is None or known.bron != "skdb" or not known.peilmoment or not known.bronhash:
        return None
    return known.peilmoment.partition(_VERMELDING)[0], known.bronhash


def _bewaar(df: pd.DataFrame, keuze: Keuze, herkomst: skdb.Herkomst) -> str:
    args = keuze.laadargumenten
    vingerafdruk = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()[:8]
    key = f"skdb:{keuze.weergave}:{vingerafdruk}"
    meta = store.KeyMeta(
        bron="skdb",
        dataset=DATASET,
        laad=(TOOL_GET_STUDIEKEUZE, args),
        # De lading (#981) en de vermelding van LCSK, die verplicht is bij elke uiting (art. 4.1): zo staan ze ook in de
        # kop van een CSV-export en in de bronregel van een selectie op deze tabel.
        peilmoment=f"{peilmoment(herkomst)}{_VERMELDING}{skdb.VERPLICHTE_ZIN} ({skdb.DOCUMENTATIE})",
        # De sha256 van de export-ZIP, zoals de md5 van een DUO-bestand: manifest, logregel en CSV-kop (#981).
        bronhash=herkomst.sha256,
        instellingskolom="brin" if "brin" in df.columns else None,
        instellingen=tuple(sorted(df["brin"].dropna().unique())) if "brin" in df.columns else None,
    )
    store.put(key, df, meta)
    return key


def _voorbehouden(keuze: Keuze, export: skdb.Export) -> list[str]:
    jaren = skdb.jaren(export)
    nse = NSE.format(nse=jaren["nse"] or "(jaar onbekend)")
    collegejaar = f"{jaren['1cijferho']}-{jaren['1cijferho'] + 1}" if jaren["1cijferho"] else "onbekend"
    verloop = STUDIEVERLOOP.format(jaar=collegejaar)
    per_weergave = {
        "opleidingen": [nse, LANDELIJK, verloop, NUMERUS_FIXUS, ANDERE_BRON],
        "studie": [nse, verloop, ARBEIDSMARKT, ANDERE_BRON],
        "toelating": [TOELATING],
        "numerus_fixus": [NUMERUS_FIXUS],
        "doorstroom_mbo_hbo": [DOORSTROOM_MBO],
        "doorstroom_bachelor_master": [DOORSTROOM_MASTER],
    }[keuze.weergave]
    if keuze.sorteer != "naam":
        per_weergave.append(RANGORDE)
    return per_weergave


# De NSE-cijfers van een rij: het algemeen oordeel en de thema's. Ook koppel_data leest ze (#1231).
NSE_CIJFERS = ("nse_oordeel", *skdb.NSE_THEMAS.values())


def _ingevuld(waarde) -> bool:
    """Een cel met een waarde: niet None en geen lege cel van pandas (NaN, NA), zoals na een koppeling."""
    return waarde is not None and not (isinstance(waarde, numbers.Real) and math.isnan(waarde)) and waarde is not pd.NA


def is_onzeker(rij: Mapping) -> bool:
    """Is het NSE-oordeel of een -thema in deze rij onzeker: minder dan MIN_RESPONDENTEN antwoorden, of geen bekend
    aantal terwijl er een cijfer is (een thema zonder algemeen oordeel, #979)? De ene regel voor get_studiekeuze, het
    dashboard Opleidingen en koppel_data (#1231). Een aantal als 28.0 (een kolom met lege cellen na een koppeling)
    telt als 28."""
    n = rij.get("nse_respondenten")
    genoeg = isinstance(n, numbers.Real) and not isinstance(n, bool) and _ingevuld(n) and n >= MIN_RESPONDENTEN
    return not genoeg and any(_ingevuld(rij.get(k)) for k in NSE_CIJFERS)


def met_onzekerheid(rij: dict) -> dict:
    """Een NSE-oordeel of -thema op minder dan MIN_RESPONDENTEN antwoorden, of zonder bekend aantal (een thema zonder
    algemeen oordeel, #979), krijgt `nse_onzeker: true`: de code markeert het, het model hoeft niet zelf te tellen.
    Alleen in het toolresultaat en op het dashboard Opleidingen, niet in de tabel in de store (die is gelijk aan de
    snippet)."""
    return {**rij, "nse_onzeker": True} if is_onzeker(rij) else rij


def _uitkomst(alle: list[dict], keuze: Keuze, export: skdb.Export) -> dict:
    herkomst = export.herkomst
    df = pd.DataFrame(alle)
    getoond = alle[:MAX_RIJEN]
    beperkingen = [NIET_IN_DE_BRON]
    if keuze.weergave == "opleidingen":
        beperkingen.append(LANDELIJKE_THEMAS)
    if len(alle) > min(MAX_THEMARIJEN, MAX_RIJEN):  # thema's alleen als alles getoond wordt en het weinig is
        weg = [{k: v for k, v in r.items() if not k.startswith("nse_") or k in _NSE_KERN} for r in getoond]
        if weg != getoond:
            beperkingen.append(THEMAS_WEGGELATEN)
        getoond = weg
    getoond = [met_onzekerheid(r) for r in getoond]
    uit: dict = {
        "dataset": DATASET,
        "data_key": _bewaar(df, keuze, herkomst) if alle else None,
        "weergave": keuze.weergave,
        "selectie": keuze.laadargumenten,
        "aantal_rijen": len(alle),
        "rijen": getoond,
        "voorbehouden": _voorbehouden(keuze, export),
        "toolbeperkingen": beperkingen,
        "koppelen": KOPPELEN,
        "instructie": OVERNEMEN,
        "bestand": BESTAND.format(n=len(alle)),
        "bron": {
            "naam": f"{BRONNAAM}, {BRONTITEL}",
            "regel": bronregel(herkomst, skdb.jaren(export), keuze.weergave),
            "url": skdb.DOCUMENTATIE,
            "versie": herkomst.versie,
            "exportdatum": herkomst.datum,
            "opgehaald": herkomst.laaddatum,
        },
    }
    if keuze.instelling:
        uit["instelling"] = {"naam": keuze.instelling, "brin": keuze.brin}
    if len(alle) > MAX_RIJEN:
        uit["afgekapt"] = _AFGEKAPT.format(n=len(alle), m=MAX_RIJEN)
    if not alle:
        uit["melding"] = "Geen rijen voor deze selectie in de Studiekeuzedatabase. Noem geen getal, ook geen 0."
        uit.pop("data_key")
        uit.pop("bestand")
    return uit


_NSE_KERN = {"nse_oordeel", "nse_respondenten", "nse_oordeel_landelijk"}


def get_studiekeuze(
    weergave: str = "opleidingen",
    instelling: str | None = None,
    opleiding: str | None = None,
    soort_ho: str | None = None,
    graad: str | None = None,
    vorm: str | None = None,
    plaats: str | None = None,
    mbo_opleiding: str | None = None,
    alleen_numerus_fixus: bool = False,
    sorteer: str = "naam",
) -> str:
    """Opleidingen, studies, numerus fixus en doorstroom uit de Studiekeuzedatabase; zie de moduledocstring."""
    try:
        export = _export()
    except skdb.GeenSleutel:
        return fouten.melding(
            fouten.Fout.BRON_FOUT,
            f"{BRONNAAM}: de Studiekeuzedatabase is in deze omgeving niet beschikbaar (geen sleutel). Noem geen cijfers.",
        )
    except skdb.SkdbFout as e:
        return fouten.melding(fouten.Fout.BRON_FOUT, f"{BRONNAAM}: {e} Geen cijfers; noem geen schatting.")
    except Exception as e:  # netwerk, onverwacht
        return fouten.bronfout(BRONNAAM, e, " Studiekeuzedatabase.")
    keuze = _keuze(
        export,
        weergave,
        instelling,
        opleiding,
        soort_ho,
        graad,
        vorm,
        plaats,
        mbo_opleiding,
        alleen_numerus_fixus,
        sorteer,
    )
    if isinstance(keuze, str):
        return keuze
    alle = rijen(export, keuze.laadargumenten)
    return json.dumps(_uitkomst(alle, keuze, export), ensure_ascii=False, separators=(",", ":"), default=str)
