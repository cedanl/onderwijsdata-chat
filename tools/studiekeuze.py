"""Opleidingen in het hbo en wo uit de Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (#957).

Eén tool, zeven weergaven: per opleiding van een instelling (NSE naast landelijk, doorstroom, rendement, numerus
fixus), per landelijke studie (met de arbeidsmarkt van de SOI-rubriek en het ROA-opleidingstype), de toelating, de
numerus-fixuslijst, de doorstroom mbo-4 → hbo en bachelor → master, en de vergelijking van alle aanbieders van één
studie (eigen naast landelijke waarde, zonder rangorde, #1486). De bron staat aan waar
`STUDIEKEUZEDATABASE_API_KEY` gezet is (tools/beschikbaarheid.py): test en playground.

Wat hier in code staat en niet bij het model (ADR-001, epic #191):

- de instelling wordt een BRIN-code via de export zelf of via het register (`data.instellingen`); een mbo-instelling
  krijgt een vaste melding, want de bron heeft alleen hbo en wo;
- een opleiding wordt een CROHO-code, een studiecode of een naamfilter; een naam wordt de studiecode van de landelijke
  studie waar hij bij hoort, zodat alle aanbieders meedoen, ook onder een andere naam (#1484); bij meer studies met
  dezelfde naam kiest de gebruiker, de tool gokt niet;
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
from typing import Any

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

WEERGAVEN = (
    "opleidingen",
    "studie",
    "toelating",
    "numerus_fixus",
    "doorstroom_mbo_hbo",
    "doorstroom_bachelor_master",
    "vergelijking",
)
# De weergaven met rijen per opleiding waarin een opleidingsnaam de landelijke studie wordt (#1484, #1600); de
# weergaven per studie (studie, doorstroom) en de vergelijking lossen de naam op dezelfde manier op, elk in een eigen tak.
_NAAM_WORDT_STUDIE = ("opleidingen", "vergelijking", "numerus_fixus", "toelating")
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
# De definities van doorstroom en rendement, voor de tool en het dashboard Opleidingen (data/dashboards/opleidingen.py).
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
    "Dit is een rangorde op één cijfer uit de Studiekeuzedatabase. Zeg dat erbij en presenteer het niet als oordeel "
    "over de kwaliteit van een opleiding."
)
# #1487: het aantal respondenten hoort alleen bij een rangorde op het NSE-oordeel; bij doorstroom las het model het als
# omvang van het cohort.
RANGORDE_NSE = "Noem bij deze rangorde op het NSE-oordeel per opleiding het aantal respondenten (nse_respondenten)."
RESPONDENTEN = (
    "nse_respondenten hoort alleen bij het NSE-oordeel (en de NSE-thema's): het is het aantal antwoorden op de "
    "enquête. Het zegt niets over de omvang van het cohort en niets over de zekerheid van doorstroom_jaar2_pct of "
    "diploma_opleiding_pct; noem het niet bij die cijfers."
)
# #1486: de vergelijking in plaats van een eigen rangorde of gemiddelde van het model (art. 5 van de voorwaarden).
VERGELIJKING = (
    "Een vergelijking zonder rangorde: per opleiding de eigen waarde naast de landelijke waarde van dezelfde studie en "
    "vorm (de kolommen met 'landelijk', zoals LCSK ze over alle instellingen berekent; geen gemiddelde van de rijen), "
    "en aantal_aanbieders, het aantal opleidingen van deze studie in die vorm. De rijen staan op naam. Maak er geen "
    "rangorde, top-lijst of eigen gemiddelde van, ook niet met query_data of run_analysis: noem per opleiding de eigen "
    "en de landelijke waarde, en zeg bij elk cijfer hoeveel aanbieders er geen hebben (zie 'vergelijking')."
)
# #1484: wat de naam werd, met het aantal rijen op de naam alleen en het aantal van de hele studie.
NAAM_WORDT_STUDIE = (
    "De naam {zoekterm!r} hoort bij de landelijke studie {studie!r} (studiecode {studiecode}): deze rijen zijn alle "
    "opleidingen van die studie in de selectie, ook als een instelling haar anders noemt. Op de naam alleen pasten er "
    "{op_naam} van de {totaal}."
)
# #1600: "Fysiotherapie" gaf in de weergave numerus_fixus 0 rijen, en het antwoord zei "landelijk geen numerus fixus".
NAAM_BEKEND = (
    "De naam {naam!r} hoort wel bij landelijke studies in de Studiekeuzedatabase (zie studies_bij_naam): de opleiding "
    "bestaat. Alleen deze weergave met deze selectie geeft geen rijen. Zeg niet dat de opleiding niet bestaat of "
    "nergens wordt aangeboden; zeg welke selectie niets gaf, en vraag zo nodig welke studie de gebruiker bedoelt."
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

# Een vaste titel per kolom van elke weergave, voor de assen en de legenda van een grafiek (#1517): "Doorstroom naar
# jaar 2 (%)" in plaats van "doorstroom_jaar2_pct". In de store als `kolomtitels`, zoals de titels van CBS.
_NSE_THEMATITELS = {
    "nse_inhoud_opzet": "NSE: inhoud en opzet (1-5)",
    "nse_docenten": "NSE: docenten (1-5)",
    "nse_toetsing": "NSE: toetsing en beoordeling (1-5)",
    "nse_begeleiding": "NSE: studiebegeleiding (1-5)",
    "nse_betrokkenheid": "NSE: betrokkenheid en contact (1-5)",
    "nse_aansluiting_beroep": "NSE: aansluiting op het beroep (1-5)",
    "nse_faciliteiten": "NSE: studiefaciliteiten (1-5)",
    "nse_sfeer": "NSE: sfeer (1-5)",
    "nse_opnieuw_kiezen": "NSE: opnieuw kiezen (1-5)",
    "nse_studiedruk": "NSE: studiedruk (1-5)",
}
KOLOMTITELS: dict[str, str] = {
    "instelling": "Instelling",
    "brin": "BRIN",
    "opleiding": "Opleiding",
    "croho": "CROHO-code",
    "studiecode": "Studiecode",
    "studie": "Studie",
    "graad": "Graad",
    "soort_ho": "Hbo of wo",
    "vorm": "Vorm",
    "plaats": "Plaats",
    "bekostigd": "Bekostigd",
    "nse_oordeel": "NSE-oordeel (1-5)",
    "nse_respondenten": "NSE-respondenten",
    "nse_oordeel_landelijk": "NSE-oordeel landelijk (1-5)",
    **_NSE_THEMATITELS,
    "doorstroom_jaar2_pct": "Doorstroom naar jaar 2 (%)",
    "doorstroom_jaar2_landelijk_pct": "Doorstroom naar jaar 2, landelijk (%)",
    "diploma_opleiding_pct": "Diplomarendement (%)",
    "diploma_opleiding_landelijk_pct": "Diplomarendement, landelijk (%)",
    "aantal_aanbieders": "Aantal aanbieders",
    "numerus_fixus_capaciteit": "Numerus fixus: capaciteit",
    "numerus_fixus_studiejaar": "Numerus fixus: studiejaar",
    "aantal_opleidingen": "Aantal opleidingen",
    "roa_opleidingstype": "ROA-opleidingstype",
    "soi_rubriek": "SOI-rubriek",
    "salaris_mediaan_bruto_maand": "Mediaan brutomaandsalaris (€)",
    "werkloos_pct": "Werkloos (%)",
    "baan_op_niveau_pct": "Baan op niveau (%)",
    "baan_in_vakgebied_pct": "Baan in vakgebied (%)",
    "vast_contract_pct": "Vast contract (%)",
    "maanden_tot_substantiele_baan": "Maanden tot substantiële baan",
    "achteraf_zelfde_keuze_pct": "Achteraf dezelfde studiekeuze (%)",
    "havo": "Havo",
    "vwo": "Vwo",
    "mbo": "Mbo",
    "aanvullend_havo": "Aanvullende eisen havo",
    "aanvullend_vwo": "Aanvullende eisen vwo",
    "instellingen": "Instellingen",
    "aantal_instellingen": "Aantal instellingen",
    "voertaal": "Voertaal",
    "studiejaar": "Studiejaar",
    "capaciteit": "Capaciteit",
    "keren_meedoen": "Maximaal aantal keren meedoen",
    "aanmelden_uiterlijk": "Uiterlijk aanmelden",
    "url": "Webpagina",
    "mbo_opleiding": "Mbo-opleiding",
    "mbo_kwalificatie_id": "Mbo-kwalificatie",
    "hbo_studie": "Hbo-studie",
    "afgestudeerden_mbo": "Mbo-gediplomeerden",
    "doorstromers": "Doorstromers",
    "doorstroom_pct": "Doorstroom (%)",
    "rang": "Rang (LCSK)",
    "bachelor": "Bachelor",
    "master": "Master",
    "master_studiecode": "Studiecode master",
    "master_croho": "CROHO-code master",
}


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
    # De naam uit de vraag en de landelijke studie waar hij bij hoort (#1484); niet in de laadargumenten, die hebben de
    # code, zodat herladen en de snippet dezelfde rijen geven.
    zoekterm: str | None = None
    studienaam: str | None = None
    # De opleidingsnaam uit de vraag in elke weergave, ook als hij geen studie werd: bij 0 rijen zegt de uitkomst welke
    # studies die naam kent (#1600).
    gezocht: str | None = None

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
    if weergave == "vergelijking":
        return "vergelijking", {k: v for k, v in {"studiecode": code, "vorm": args.get("vorm")}.items() if v}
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


def _een_studie(tekst, treffers: list[dict], exacte_codes: frozenset = frozenset()) -> dict | str | None:
    """Eén studie uit de treffers (een exacte naam gaat voor), de keuzemelding bij meer, None zonder treffer. Dezelfde
    melding voor de weergave studie en voor een opleidingsnaam (#1484). Exact is de naam van de studie, of (met
    `exacte_codes`) de naam van een opleiding van die studie: "Fysiotherapie" is de naam van de wo-master en van de
    hbo-opleidingen van studie "Opleiding tot Fysiotherapeut", en kiest dus niet stil de master (#1600)."""
    exact = [
        t for t in treffers if str(t["studie"]).lower() == str(tekst).lower().strip() or t["studiecode"] in exacte_codes
    ]
    if len(exact) == 1:
        return exact[0]
    if len(treffers) == 1:
        return treffers[0]
    if not treffers:
        return None
    opties = "; ".join(
        f"{t['studie']} ({t['soort_ho']} {t['graad']}, studiecode {t['studiecode']})" for t in treffers[:MAX_OPTIES]
    )
    meer = f" (en {len(treffers) - MAX_OPTIES} meer)" if len(treffers) > MAX_OPTIES else ""
    return (
        f"Meer studies passen bij {tekst!r}: {opties}{meer}. {KIES_EERST} Na de keuze: de studiecode als opleiding, of "
        "soort_ho en graad. Geen gok."
    )


def _geen_studie(tekst, soort_ho, graad) -> str:
    return f"Geen studie {tekst!r} in de Studiekeuzedatabase{' met deze filters' if soort_ho or graad else ''}."


def _studie_bij_naam(
    export: skdb.Export,
    tekst: str,
    *,
    brin=None,
    soort_ho=None,
    graad=None,
    plaats=None,
    ook_zonder_opleiding: bool = False,
) -> dict | str | None:
    """De landelijke studie bij een opleidingsnaam: in elke weergave dezelfde regel (#1484, #1600). De studies van
    `studies_bij_naam` (de naam van een opleiding of van de studie); met `ook_zonder_opleiding` (de weergaven per
    studie) ook een studie zonder opleiding in de selectie, op haar eigen naam. Eén studie, de keuzemelding, of None."""
    treffers = skdb.studies_bij_naam(export, tekst, brin=brin, soort_ho=soort_ho, graad=graad, plaats=plaats)
    if ook_zonder_opleiding:
        bekend = {t["studiecode"] for t in treffers}
        extra = [
            t for t in skdb.zoek_studies(export, tekst, soort_ho=soort_ho, graad=graad) if t["studiecode"] not in bekend
        ]
        treffers = sorted([*treffers, *extra], key=lambda r: (str(r["studie"]), str(r["soort_ho"]), str(r["graad"])))
    if len(treffers) < 2:
        return _een_studie(tekst, treffers)
    # Welke studies een opleiding hebben die precies zo heet: die tellen als exacte naam, net als de studienaam.
    zoek = str(tekst).lower().strip()
    exact = frozenset(
        r["studiecode"]
        for r in skdb.opleidingen(
            export, brin=brin, naam=tekst, soort_ho=soort_ho, graad=graad, plaats=plaats, themas=False
        )
        if str(r["opleiding"] or "").lower().strip() == zoek and r["studiecode"] is not None
    )
    return _een_studie(tekst, treffers, exact)


def _studie(tekst, export: skdb.Export, soort_ho, graad) -> int | str:
    """De studiecode van één landelijke studie voor de weergaven per studie, of een melding met de opties."""
    gekozen = _studie_bij_naam(export, str(tekst), soort_ho=soort_ho, graad=graad, ook_zonder_opleiding=True)
    if gekozen is None:
        return _geen_studie(tekst, soort_ho, graad)
    return gekozen if isinstance(gekozen, str) else gekozen["studiecode"]


def _studie_van_code(code: int, export: skdb.Export) -> dict | str | None:
    """Een vijfcijferige code als landelijke studie (#1486): een studiecode, of de CROHO-code van opleidingen die bij
    één studie horen; None als de code bij geen studie hoort."""
    if treffers := skdb.zoek_studies(export, str(code)):
        return treffers[0]
    codes = {r["studiecode"] for r in skdb.opleidingen(export, croho=code, themas=False) if r["studiecode"] is not None}
    studies = [t for c in sorted(codes) for t in skdb.zoek_studies(export, str(c))]
    return _een_studie(str(code), studies)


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
        return Keuze(
            weergave=weergave,
            croho=studiecode,
            soort_ho=soort_ho,
            graad=graad,
            vorm=vorm,
            gezocht=None if code is not None else opleiding,
        )
    if weergave == "vergelijking":
        if not opleiding:
            return "Weergave vergelijking vraagt een opleiding: naam, CROHO-code of studiecode."
        if code is not None:
            gekozen = _studie_van_code(code, export)
        else:
            # Met een instelling eerst haar opleiding: "Verpleegkunde van de HU" is de studie waar die bij hoort.
            gekozen = _studie_bij_naam(export, opleiding, brin=brin, soort_ho=soort_ho, graad=graad)
            if gekozen is None and brin:
                gekozen = _studie_bij_naam(export, opleiding, soort_ho=soort_ho, graad=graad)
        if gekozen is None:
            return _geen_studie(opleiding, soort_ho, graad)
        if isinstance(gekozen, str):
            return gekozen
        return Keuze(
            weergave=weergave,
            brin=brin,
            instelling=naam_instelling,
            croho=gekozen["studiecode"],
            vorm=vorm,
            zoekterm=None if code is not None else opleiding,
            studienaam=gekozen["studie"],
            gezocht=None if code is not None else opleiding,
        )
    if weergave == "doorstroom_mbo_hbo":
        mbo = _tekst(mbo_opleiding)
        if not mbo and not opleiding:
            return "Weergave doorstroom_mbo_hbo vraagt een mbo_opleiding (naam of beroep_id) of een hbo-opleiding."
        studiecode = None
        if opleiding:
            studiecode = code if code is not None else _studie(opleiding, export, "HBO", None)
            if isinstance(studiecode, str):
                return studiecode
        return Keuze(weergave=weergave, croho=studiecode, mbo=mbo, gezocht=None if code is not None else opleiding)
    if weergave == "opleidingen" and not (brin or opleiding or _tekst(plaats) or alleen_numerus_fixus):
        return "Geef een instelling, een opleiding of een plaats: alle 4.400 opleidingsvormen tegelijk is te veel."
    if weergave == "toelating" and not (brin or opleiding):
        return "Weergave toelating vraagt een opleiding (naam of CROHO-code) of een instelling."
    studie = None
    gezocht = opleiding if opleiding and code is None else None
    if weergave in _NAAM_WORDT_STUDIE and gezocht:
        # #1484, #1600: de naam wordt de landelijke studie, zodat ook aanbieders meedoen die haar anders noemen (ook in
        # numerus_fixus en toelating). Zonder studie (een opleiding zonder studiecode) blijft het naamfilter.
        studie = _studie_bij_naam(export, gezocht, brin=brin, soort_ho=soort_ho, graad=graad, plaats=_tekst(plaats))
        if isinstance(studie, str):
            return studie
        if studie is not None:
            code = studie["studiecode"]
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
        zoekterm=opleiding if studie else None,
        studienaam=studie["studie"] if studie else None,
        gezocht=gezocht,
    )


# --- uitkomst ----------------------------------------------------------------------------------------------------


def rijen(export: skdb.Export, args: dict) -> list[dict]:
    """De rijen van een aanroep met opgeloste laadargumenten; de snippet roept dezelfde pakketfunctie aan."""
    functie, kwargs = pakketaanroep(args)
    return getattr(skdb, functie)(export, **kwargs)


# De oorspronkelijke bron achter een weergave, voor de bronregel (#878): LCSK bewerkt, de herkomst wordt genoemd.
_HERKOMST = {
    "opleidingen": "studieverloop uit 1cijferHO{eencijfer}, bewerkt door LCSK",
    "vergelijking": "studieverloop uit 1cijferHO{eencijfer}, bewerkt door LCSK",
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
    delen = (
        [f"NSE {jaren['nse']}"]
        if jaren.get("nse") and weergave in (None, "opleidingen", "studie", "vergelijking")
        else []
    )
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
        # Leesbare titels voor grafiekassen en legenda (#1517), zoals CBS ze per kolom geeft.
        kolomtitels={k: v for k, v in KOLOMTITELS.items() if k in df.columns},
    )
    store.put(key, df, meta)
    return key


def _voorbehouden(keuze: Keuze, export: skdb.Export) -> list[str]:
    jaren = skdb.jaren(export)
    nse = NSE.format(nse=jaren["nse"] or "(jaar onbekend)")
    collegejaar = f"{jaren['1cijferho']}-{jaren['1cijferho'] + 1}" if jaren["1cijferho"] else "onbekend"
    verloop = STUDIEVERLOOP.format(jaar=collegejaar)
    per_weergave = {
        "opleidingen": [nse, RESPONDENTEN, LANDELIJK, verloop, NUMERUS_FIXUS, ANDERE_BRON],
        "studie": [nse, RESPONDENTEN, verloop, ARBEIDSMARKT, ANDERE_BRON],
        "vergelijking": [VERGELIJKING, nse, RESPONDENTEN, verloop, ANDERE_BRON],
        "toelating": [TOELATING],
        "numerus_fixus": [NUMERUS_FIXUS],
        "doorstroom_mbo_hbo": [DOORSTROOM_MBO],
        "doorstroom_bachelor_master": [DOORSTROOM_MASTER],
    }[keuze.weergave]
    if keuze.sorteer != "naam":
        per_weergave.append(RANGORDE)
    if keuze.sorteer == "oordeel":
        per_weergave.append(RANGORDE_NSE)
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
    if keuze.weergave == "vergelijking":
        uit["vergelijking"] = _vergelijking(alle, keuze)
    elif keuze.zoekterm:
        uit["opleiding_opgelost"] = opgelost = _opgelost(alle, keuze, export)
        uit["opleiding_opgelost_toelichting"] = NAAM_WORDT_STUDIE.format(**opgelost)
    if len(alle) > MAX_RIJEN:
        uit["afgekapt"] = _AFGEKAPT.format(n=len(alle), m=MAX_RIJEN)
    if not alle:
        uit["melding"] = "Geen rijen voor deze selectie in de Studiekeuzedatabase. Noem geen getal, ook geen 0."
        uit.pop("data_key")
        uit.pop("bestand")
        # #1600: 0 rijen op een naam is geen "bestaat niet" als de naam bij landelijke studies hoort.
        if keuze.gezocht and (bekend := skdb.studies_bij_naam(export, keuze.gezocht)):
            uit["studies_bij_naam"] = [
                f"{t['studie']} ({t['soort_ho']} {t['graad']}, studiecode {t['studiecode']})"
                for t in bekend[:MAX_OPTIES]
            ]
            uit["melding"] += " " + NAAM_BEKEND.format(naam=keuze.gezocht)
    return uit


_NSE_KERN = {"nse_oordeel", "nse_respondenten", "nse_oordeel_landelijk"}


def _opgelost(alle: list[dict], keuze: Keuze, export: skdb.Export) -> dict:
    """Wat de naam werd (#1484): de studie, en hoeveel rijen op de naam alleen pasten van alle rijen van de studie. In
    elke weergave met rijen per opleiding (opleidingen, numerus_fixus, toelating; #1600) met haar eigen pakketfunctie."""
    functie, kwargs = pakketaanroep(keuze.laadargumenten)
    extra: dict[str, Any] = {"naam": keuze.zoekterm, **({"themas": False} if functie == "opleidingen" else {})}
    op_naam = getattr(skdb, functie)(export, **kwargs, **extra)
    return {
        "zoekterm": keuze.zoekterm,
        "studie": keuze.studienaam,
        "studiecode": keuze.croho,
        "op_naam": len(op_naam),
        "totaal": len(alle),
    }


# Per cijfer van de vergelijking: de kolom en de naam in de telling (#1486).
_VERGELEKEN = {
    "met_nse_oordeel": "nse_oordeel",
    "met_doorstroom_jaar2": "doorstroom_jaar2_pct",
    "met_diplomarendement": "diploma_opleiding_pct",
}


def _vergelijking(alle: list[dict], keuze: Keuze) -> dict:
    """De selectie van een vergelijking (#1486): welke studie, en per vorm hoeveel aanbieders er zijn en hoeveel daarvan
    elk cijfer hebben. Tellen, geen rangorde: zo zegt het antwoord hoeveel er ontbreken."""
    per_vorm: dict[str, dict] = {}
    for rij in alle:
        telling = per_vorm.setdefault(str(rij["vorm"]), {"aanbieders": 0, **dict.fromkeys(_VERGELEKEN, 0)})
        telling["aanbieders"] += 1
        for naam, kolom in _VERGELEKEN.items():
            telling[naam] += rij.get(kolom) is not None
    return {"studie": keuze.studienaam, "studiecode": keuze.croho, "per_vorm": per_vorm}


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
