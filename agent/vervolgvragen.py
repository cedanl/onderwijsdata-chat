"""Vervolgvragen onder een data-antwoord: uit de catalogus, niet van het model (#364).

Het model beslist er niets over: de app biedt ze aan onder elk gewoon antwoord met data (#539). Welke,
beslist code: de voorbeeldvragen uit de catalogus van de datasets die de beurt laadde, alleen als de
chat ze kan beantwoorden. Een voorbeeldvraag valt af als ze

- in de eerste persoon staat ("mijn regio", "onze instelling"): zonder profiel eindigde zo'n vraag
  in een scopeweigering (CH-42);
- een ruwe veldnaam, codewaarde of technische term noemt (AANGEBODENBOOPLEIDING, eindeAanmeldperiode,
  code C0001, sub-resource), of een dataset bij zijn ID (aangeboden-opleidingen, 85423NED);
- naar het antwoord ervoor wijst ("hoe verhoudt dit zich …", "de data"): als knop zegt ze dan niets;
- naar significantie vraagt ("Verschilt uitstroom significant naar herkomst?"): de chat doet geen statistische toets
  (#1480);
- over po, so of vo gaat ("BO-opleidingen", vmbo, havo): buiten de scope van de chat (#355). Een vo-contextrecord
  (`scopeprofiel.VO_CONTEXT`) houdt zo'n vraag als ze over vervolgonderwijs gaat (`opent_vo_context`: het ho, of
  doorstroom uit het vo): dezelfde regel als de zoekpoort voor die records (#557, #558, #877);
- om een aantal uit een RIO-register vraagt: get_rio_data levert één pagina en geen totalen (#170);
- een maat vraagt die haar dataset niet heeft (`vraagt_ontbrekende_maat`): de DUO-catalogus geeft de bestanden met
  gediplomeerden "Welke opleidingen kennen het hoogste diplomarendement?" mee, maar ze tellen alleen diploma's, zonder
  instroomcohort, dus zonder rendement; als knop liep die vraag uit op een weigering (#1629);
- haar eigen dataset niet terugvindt met search_catalog: dan vindt het model hem ook niet.

Toetsen kost een zoekactie per vraag; dat gebeurt per dataset één keer per proces, pas als een beurt
de dataset laadt (alle vragen samen kosten zo'n vijftien seconden).

Sinds #615 komen de eerste twee knoppen uit de vraag zelf: dezelfde maat als in het antwoord, met de selectie
die het antwoord citeert, voor een ander schooljaar en als ontwikkeling over de jaren. De derde komt uit de
voorbeeldvragen van de dataset (andere snede). Beide in code: de maat en de selectie staan in de citaties
(agent/citaties.py), de schooljaren in de store; er komt geen model aan te pas (#191). Welke jaren het antwoord al
noemt, komt uit alle citaties van die maat en bron, ook zonder vastgestelde herkomst, en uit de tabellen in de
antwoordtekst (#1630): een reeks die er al staat, krijgt geen knop naar een van haar jaren of naar haar ontwikkeling.

Sinds #1351 volgen de knoppen de afbakening van het antwoord (agent/gespreksafbakening.py). Een kandidaat valt af als
ze ander onderwijs noemt dan het antwoord (hbo, wo, mbo, ho; "uit het mbo" is de vooropleiding, geen onderwijs), een
andere termijn van een rendement ("binnen 4 jaar" onder "na 5 jaar"; behalve als ze vergelijkt: "vergeleken met", "ten
opzichte van", "versus") of een andere fase (bachelor, master). Rust het antwoord op één instelling, dan valt ook een
vraag over de instellingen heen af ("per instelling", "welke instellingen", "alle instellingen") en een vraag naar de
provincie, gemeente, regio of plaats van haar vestigingen. Een vervolgvraag die zelf een jaar of een reeks noemt, blijft:
dat is de andere snede die de contextknoppen bieden. Op een waarom-vraag komt er een verklarende stap vooraan, uit
code: bij één instelling het landelijke verloop in haar onderwijs, landelijk een uitsplitsing naar vooropleiding (bij
een studierichting) of per studierichting. Zette het antwoord de instelling al naast landelijk (een tabelkolom
"Landelijk", "naast het landelijke beeld"), dan vervalt die stap bij één instelling (#1441).

Bij één instelling noemt elke andere vervolgvraag die instelling, of zegt ze zelf dat ze verbreedt ("landelijk", "alle
instellingen", "in Nederland"; #1351, AC1). Een kandidaat zonder een van beide krijgt de instelling erin ("… bij
Albeda?"); noemt ze een andere instelling, dan valt ze af (`houd_instelling_vast`). De verklarende stap noemt de
instelling al en blijft zoals ze is.
"""

import json
import re
from functools import cache
from itertools import chain, zip_longest

from data.instellingen import ALIASSEN
from tools import catalog, instelling, periode, scopeprofiel, store
from tools.ho_markers import opent_vo_context
from tools.verklaring_markers import vraagt_verklaring

from . import dimensielabels, gespreksafbakening
from .citaties import citaties
from .gespreksafbakening import Gespreksafbakening
from .mdtabel import tabellen
from .selectie import SCHEIDING, laadkey, stapkeys
from .telprofielen.afbakening import _DOMEIN

MAX_VERVOLGVRAGEN = 3
# Hoeveel knoppen uit de vraagcontext komen (#615); de rest uit de voorbeeldvragen van de dataset.
UIT_VRAAGCONTEXT = 2

_EERSTE_PERSOON = re.compile(r"\b(?:mijn|ons|onze)\b", re.IGNORECASE)
# Een veldnaam, codewaarde of technische term uit de bron: met een underscore, zes of meer hoofdletters,
# camelCase, een code als C0001, of het woord resource.
_VELDNAAM = re.compile(r"\w_\w|\b[A-Z]{6,}\b|\b[a-z]+[A-Z]\w*|\b[A-Z]+\d{3,}\b|\bresources?\b")
# Een sjabloonvraag die naar het antwoord erboven wijst.
_VERWIJZEND = re.compile(r"\b(?:dit|de data)\b", re.IGNORECASE)
_AANTAL = re.compile(r"\b(?:hoeveel|aantal)\b", re.IGNORECASE)
# Een vraag naar significantie belooft een statistische toets die de chat niet doet (#1480).
_SIGNIFICANT = re.compile(r"\bsignifican\w*", re.IGNORECASE)
# Per dataset de maten die haar voorbeeldvragen noemen maar die ze niet heeft (#1629). De bestanden met gediplomeerden
# tellen diploma's per jaar; een rendement vraagt het instroomcohort erbij, en dat staat er niet in.
_RENDEMENT = re.compile(r"rendement", re.IGNORECASE)
_ONTBREKENDE_MATEN: dict[str, re.Pattern] = {
    "gediplomeerde-mbo-studenten": _RENDEMENT,
    "p04hogdipl": _RENDEMENT,
}


def _noemt_dataset_id(vraag: str) -> bool:
    """Noemt de vraag een dataset bij zijn ID? Een ID dat een gewoon woord is ("opleidingen") telt niet."""
    return any(not dataset_id.isalpha() for dataset_id in catalog.genoemde_datasets(vraag))


def _buiten_scope(vraag: str, dataset_id: str | None) -> bool:
    """Gaat de vraag over po, so of vo? Bij een vo-contextrecord niet als ze over vervolgonderwijs gaat (#558, #877)."""
    if not scopeprofiel.PO_SO_VO.search(vraag):
        return False
    return not (dataset_id and scopeprofiel.is_vo_context(dataset_id) and opent_vo_context(vraag))


def _leesbaar(vraag: str, dataset_id: str | None = None) -> bool:
    """Een vraag die een gebruiker zo kan stellen, die op zichzelf staat en binnen de scope van de chat valt.

    `dataset_id` is de dataset waar de vraag bij hoort; zonder ID geldt de po/so/vo-uitsluiting altijd.
    """
    return not (
        _EERSTE_PERSOON.search(vraag)
        or _VELDNAAM.search(vraag)
        or _VERWIJZEND.search(vraag)
        or _SIGNIFICANT.search(vraag)
        or _buiten_scope(vraag, dataset_id)
        or _noemt_dataset_id(vraag)
    )


def vraagt_ontbrekende_maat(vraag: str, dataset_id: str) -> bool:
    """Vraagt de voorbeeldvraag een maat die haar dataset niet heeft (#1629)?"""
    patroon = _ONTBREKENDE_MATEN.get(dataset_id)
    return bool(patroon and patroon.search(vraag))


def _vindt_eigen_dataset(vraag: str, dataset_id: str) -> bool:
    """Zet search_catalog de dataset van de vraag bij zijn treffers?"""
    try:
        envelop = json.loads(catalog.search_catalog(vraag))
    except ValueError:
        return False
    if not isinstance(envelop, dict) or envelop.get("status") != "candidates":  # geen treffers: een melding
        return False
    return any(
        isinstance(t, dict) and scopeprofiel.dataset_id(t) == dataset_id for t in envelop.get("kandidaten") or []
    )


@cache
def _beantwoordbaar(dataset_id: str) -> tuple[str, ...]:
    """De voorbeeldvragen van één dataset die de chat kan beantwoorden; leeg als hij er geen heeft."""
    rio = catalog.leverancier(dataset_id) == "RIO"
    with catalog.stil():
        return tuple(
            vraag
            for vraag in catalog.voorbeeldvragen().get(dataset_id, [])
            if _leesbaar(vraag, dataset_id)
            and not (rio and _AANTAL.search(vraag))
            and not vraagt_ontbrekende_maat(vraag, dataset_id)
            and _vindt_eigen_dataset(vraag, dataset_id)
        )


def datasets_van(steps: list[tuple[str, str]]) -> list[str]:
    """De datasets waarop de stappen van een beurt rusten, in de volgorde waarin ze voor het eerst gebruikt zijn."""
    datasets: list[str] = []
    for _, resultaat in steps:
        for key in stapkeys(resultaat):
            if (meta := store.meta(laadkey(key))) and meta.dataset not in datasets:
                datasets.append(meta.dataset)
    return datasets


def _vorm(vraag: str) -> str:
    return " ".join(vraag.split()).casefold()


# --- uit de vraagcontext (#615) ---

# Een schooljaar in een selectie uit de citaties: CBS "2021/'22", DUO "2021/2022", of een los jaar.
_SCHOOLJAAR = re.compile(r"\b(20\d{2})(?:/'?\d{2,4})?\b")
# De periode en wat erbij hoort (Perioden_label, Periodestatus): geen onderwerp. De status ("Voorlopig") hoort bij het
# geciteerde jaar, niet bij het jaar of de reeks waar de vervolgvraag over gaat (#1080).
_TIJDDIMENSIE = re.compile(r"^(?:period\w*|studiejaar|jaar)$", re.IGNORECASE)
# "Totaal" vooraan een deelcategorie: "Totaal niet in onderwijs", "Totaal in onderwijs", "Totaal niet-internationale
# studenten", "Totaal met een of meerdere uitkeringen" (#1479). Geen deelcategorie: een totaal dat beide kanten noemt
# ("Totaal met of zonder uitkering", "Totaal met en zonder inkomsten", "Totaal met/zonder uitkering").
_TOTAAL_DEELCATEGORIE = re.compile(r"^totaal\s+(?:niet\b|in\s+(?!%)|met\s+)", re.IGNORECASE)
_BEIDE_KANTEN = re.compile(r"\b(?:en|of)\s+zonder\b|/", re.IGNORECASE)


def _is_totaal(waarde: str) -> bool:
    """Is deze selectiewaarde het totaal van haar dimensie (`dimensielabels.is_totaal`), en geen deelcategorie?

    Grens (#1479): "Totaal", "Totaal mannen en vrouwen", "Opleidingsfase totaal" en "Totaal mbo (incl. extranei)" zijn
    totalen en vallen weg, net als "Totaal met of zonder uitkering" (beide kanten). "Totaal" vooraan een deelcategorie
    (gevolgd door "niet", "in" of "met") is er geen: "Totaal niet in onderwijs" blijft, want de vervolgvraag moet over
    dezelfde groep gaan als het geciteerde getal. Een deeltotaal als "Totaal hbo" of "Totaal mbo (excl. extranei)" is
    volgens `is_totaal` ook geen totaal en blijft.
    """
    if _TOTAAL_DEELCATEGORIE.match(waarde):
        return bool(_BEIDE_KANTEN.search(waarde))
    return dimensielabels.is_totaal(None, waarde)


def _selectiedelen(selectie: str) -> tuple[set[int], list[str]]:
    """De schooljaren in een geciteerde selectie, en de andere delen die geen totaal zijn ("Vrouwen", "Totaal niet
    in onderwijs"; zie `_is_totaal`)."""
    jaren: set[int] = set()
    delen: list[str] = []
    for deel in selectie.split(SCHEIDING):
        naam, _, waarde = deel.partition(":")
        waarde = waarde.strip()
        if _TIJDDIMENSIE.match(naam.strip()) or _SCHOOLJAAR.search(waarde):
            jaren.update(int(m.group(1)) for m in _SCHOOLJAAR.finditer(waarde))
        elif waarde and not _is_totaal(waarde):
            delen.append(waarde)
    return jaren, delen


def _onderwerp(maat: str, delen: list[str], eenheid: str | None) -> tuple[str, bool]:
    """ "mbo studenten (vrouwen)" en of het een aantal is (dan "hoeveel … waren er")."""
    kern = maat[0].lower() + maat[1:] if maat[:1].isupper() and not maat[:2].isupper() else maat
    if delen:
        kern += f" ({', '.join(d[0].lower() + d[1:] if not d[:2].isupper() else d for d in delen)})"
    return kern, (eenheid or "").casefold() in {"aantal", "aantallen"}


# Een cel die alleen een schooljaar is: "2019/20", "2025/'26", "2021/2022", "2021", met een markering erachter
# ("2025/26*", "2025/26 (voorlopig)"). Een los jaar zonder schuine streep telt in een datacel alleen in de eerste kolom
# of onder een kop met een tijddimensie: een telling als 2021 in een waardekolom is geen jaar.
_JAARCEL = re.compile(r"(20\d{2})(/'?\d{2,4})?\s*\**\s*(?:\([^)]*\))?")
_TIJDKOP = re.compile(r"jaar|period|peil", re.IGNORECASE)


def _celjaar(cel: str, los_mag: bool) -> int | None:
    m = _JAARCEL.fullmatch(cel.strip())
    return int(m.group(1)) if m and (m.group(2) or los_mag) else None


def tabeljaren(tekst: str) -> set[int]:
    """De schooljaren die de tabellen in de antwoordtekst noemen, als kop of als label van een rij (#1630).

    Een tabelcel heeft vaak geen vastgestelde herkomst (agent/citaties.py: dan geen maat en geen selectie), maar haar
    jaar staat er wel: in de kop ("| Geslacht | 2023/24 | 2024/25 |") of als label van de rij ("| 2019/20 | 30.100 |")."""
    jaren: set[int] = set()
    for tabel in tabellen(tekst.split("\n")):
        jaren |= {j for cel in tabel.kop if (j := _celjaar(cel, los_mag=True))}
        tijdkolommen = {k for k, kop in enumerate(tabel.kop) if _TIJDKOP.search(kop)}
        for rij in tabel.rijen:
            jaren |= {j for k, cel in enumerate(rij) if (j := _celjaar(cel, los_mag=k == 0 or k in tijdkolommen))}
    return jaren


def kandidaten_uit_context(cites: list[dict], meta_van, tekst: str = "") -> list[str]:
    """Vervolgvragen uit de vraag zelf (#615): de eerste geciteerde maat met een leesbare titel en een bron met
    schooljaren. Eerst het nieuwste schooljaar dat het antwoord niet noemt, dan de ontwikkeling over de jaren.

    `meta_van(data_key)` geeft de KeyMeta van de bron (store.meta op de laadkey); de kolomtitels daarin maken
    van MboStudenten_1 "Mbo studenten". Zonder titel uit de bron (DUO, RIO) of zonder schooljaren: geen
    contextvragen, dan komen alle knoppen uit de dataset zoals voorheen. Genoemd zijn de jaren uit alle citaties
    van die maat en bron, niet alleen uit de eerste (#1081), ook zonder vastgestelde herkomst, en de jaren die een
    tabel in de antwoordtekst `tekst` noemt (`tabeljaren`, #1630): een tabelcel zonder vastgestelde herkomst heeft
    geen maat of selectie, maar wat er staat, staat er. De eerste maat zelf komt alleen uit een vastgestelde citatie.
    """
    eerste: tuple[dict, tuple[int, ...], str] | None = None
    for c in cites:
        if not (c.get("vastgesteld") and c.get("maat") and c.get("data_key")):
            continue
        meta = meta_van(c["data_key"])
        jaren = tuple(meta.schooljaren or ()) if meta else ()
        # Alleen een titel uit de bron (CBS DataProperties) is een onderwerp; een kolomnaam als AANTAL niet.
        maat = (meta.kolomtitels or {}).get(c["maat"]) if meta else None
        if len(jaren) >= 2 and maat:
            eerste = (c, jaren, maat)
            break
    if not eerste:
        return []
    c, jaren, maat = eerste
    zelfde = (c["maat"], c["data_key"])
    genoemd = tabeljaren(tekst) if tekst else set()
    for ander in cites:
        if (ander.get("maat"), ander.get("data_key")) == zelfde:
            genoemd |= _selectiedelen(ander.get("selectie") or "")[0]
    onderwerp, aantal = _onderwerp(maat, _selectiedelen(c.get("selectie") or "")[1], c.get("eenheid"))
    vragen: list[str] = []
    if nieuw := [j for j in jaren if j not in genoemd]:
        jaar = periode.label(max(nieuw))
        vragen.append(f"Hoeveel {onderwerp} waren er in {jaar}?" if aantal else f"Hoe hoog was {onderwerp} in {jaar}?")
    if len(jaren) >= 3 and len(genoemd & set(jaren)) < 3:
        span = f"{periode.label(jaren[0])} tot en met {periode.label(jaren[-1])}"
        vragen.append(
            f"Hoe ontwikkelde het aantal {onderwerp} zich van {span}?"
            if aantal
            else f"Hoe ontwikkelde {onderwerp} zich van {span}?"
        )
    return vragen[:UIT_VRAAGCONTEXT]


def uit_vraagcontext(steps: list[tuple[str, str]], tekst: str) -> list[str]:
    """De contextvragen bij een antwoordtekst: uit zijn citaties en de store (#615)."""
    if not tekst:
        return []
    return kandidaten_uit_context(citaties(tekst, steps), lambda key: store.meta(laadkey(key)), tekst)


# --- binnen de afbakening van het antwoord (#1351) ---

# Een vraag die twee termijnen naast elkaar zet, mag een andere noemen.
_VERGELIJKT = re.compile(r"\b(?:vergeleken\s+met|ten\s+opzichte\s+van|versus|vs\b\.?)", re.IGNORECASE)
# Over de instellingen heen: bij één instelling in het antwoord geen vervolgstap.
_OVER_INSTELLINGEN = re.compile(
    r"\bper\s+instelling\b|\bwelke\s+(?:instelling(?:en)?|hogescholen|universiteiten|roc(?:['’]?s)?)\b"
    r"|\balle\s+instellingen\b",
    re.IGNORECASE,
)
# De plek van de vestigingen van die ene instelling: een triviale snede.
_GEOGRAFIE = re.compile(r"\b(?:provincie\w*|gemeente\w*|regio(?:['’]?s)?|plaats(?:en)?)\b", re.IGNORECASE)


def buiten_afbakening(vraag: str, afbakening: Gespreksafbakening | None) -> bool:
    """Verlaat de vraag de afbakening van het antwoord: ander onderwijs, een andere termijn of fase, of bij één
    instelling een vraag over de instellingen heen of naar de plek van haar vestigingen? Zonder afbakening: nee."""
    if afbakening is None:
        return False
    niveaus = gespreksafbakening.niveaus(vraag)
    if afbakening.sectoren and niveaus and not niveaus <= afbakening.sectoren:
        return True
    termijnen = gespreksafbakening.termijnen(vraag)
    if afbakening.termijnen and termijnen and not termijnen <= afbakening.termijnen and not _VERGELIJKT.search(vraag):
        return True
    fasen = gespreksafbakening.fasen(vraag)
    if afbakening.fasen and fasen and not fasen <= afbakening.fasen:
        return True
    return len(afbakening.instellingen) == 1 and bool(_OVER_INSTELLINGEN.search(vraag) or _GEOGRAFIE.search(vraag))


# Een vraag die zelf zegt dat ze verbreedt: bij één instelling mag ze haar dan weglaten (#1351, AC1).
_VERBREEDT = re.compile(r"\blandelijk\w*|\balle\s+instellingen\b|\bin\s+nederland\b", re.IGNORECASE)
# Een lidwoord vooraan of een rechtsvorm hoort niet bij de naam zoals een vraag haar noemt ("Stichting …", "… B.V.").
_LIDWOORD_RECHTSVORM = re.compile(
    r"^(?:de|het|stichting|vereniging)\s+|\s+(?:b\.?v\.?|n\.?v\.?)$|,\s*(?:b\.?v\.?|n\.?v\.?)$", re.IGNORECASE
)


def _namen_van(naam: str) -> set[str]:
    """De vormen waarin een vraag de instelling noemt: haar naam, die zonder lidwoord of rechtsvorm (als er genoeg van
    overblijft) en haar aliassen uit het register (`data.instellingen.ALIASSEN`)."""
    kaal = naam
    while (zonder := _LIDWOORD_RECHTSVORM.sub("", kaal).strip()) != kaal:
        kaal = zonder
    return {naam, *([kaal] if len(kaal) >= 4 else []), *ALIASSEN.get(naam, [])}


def _noemt(vraag: str, naam: str) -> bool:
    """Een vorm van 4+ tekens telt ongeacht hoofdletters als los woord; een korte afkorting ("HU") alleen letterlijk."""
    return any(
        re.search(rf"(?<!\w){re.escape(v)}(?!\w)", vraag, 0 if len(v) < 4 else re.IGNORECASE) for v in _namen_van(naam)
    )


def houd_instelling_vast(vraag: str, afbakening: Gespreksafbakening | None) -> str | None:
    """Bij een antwoord over één instelling: de vervolgvraag zoals ze getoond wordt (#1351, AC1).

    Noemt de vraag de instelling al, of zegt ze dat ze verbreedt ("landelijk", "alle instellingen", "in Nederland"),
    dan blijft ze zoals ze is. Noemt ze een andere instelling, dan valt ze af (None): "bij Albeda" erachter zou er twee
    naast elkaar zetten. Anders komt de instelling erin, vóór het vraagteken ("… bij Albeda?"). Zonder afbakening, zonder
    instelling of bij meer instellingen: ongewijzigd."""
    if afbakening is None or len(afbakening.instellingen) != 1:
        return vraag
    naam = afbakening.instellingen[0]
    if _noemt(vraag, naam) or _VERBREEDT.search(vraag):
        return vraag
    if _noemt_een_andere(vraag, naam):
        return None
    return _voor_het_slot(vraag, f" bij {naam}")


def _noemt_een_andere(vraag: str, naam: str) -> bool:
    """Noemt de vraag een andere instelling dan `naam`?"""
    eigen = {v.casefold() for v in _namen_van(naam)}
    return any(n.casefold() not in eigen for n in instelling.genoemde_namen(vraag))


def _voor_het_slot(vraag: str, toevoeging: str) -> str:
    """De vraag met `toevoeging` vóór het vraagteken (of de punt): "… mbo-instromers" + ", landelijk" + "?"."""
    kern = vraag.rstrip()
    slot = kern[-1] if kern and kern[-1] in "?.!" else ""
    return f"{kern[: len(kern) - len(slot)].rstrip()}{toevoeging}{slot}"


def _profielnaam(opgave: str) -> str:
    """De naam van de profielinstelling zoals het register haar noemt, als de opgave een alias is ("HU"); anders de
    opgave zelf. Zonder register: alleen de vaste aliassen (`data.instellingen.ALIASSEN`)."""
    gezocht = " ".join(opgave.split()).casefold()
    for naam, aliassen in ALIASSEN.items():
        if gezocht in {naam.casefold(), *(a.casefold() for a in aliassen)}:
            return naam
    return " ".join(opgave.split())


def houd_profiel_vast(vraag: str, afbakening: Gespreksafbakening | None, profiel: str | None) -> str | None:
    """Bij een profielinstelling en een antwoord zonder instelling: de vervolgvraag zoals ze getoond wordt (#1720).

    Het antwoord rustte op landelijke data, dus `houd_instelling_vast` had geen instelling om vast te houden, en een knop
    als "Wat is de meest voorkomende vooropleiding bij mbo-instromers?" liet in het midden of hij over de eigen instelling
    ging. Noemt de vraag de profielinstelling of zegt ze dat ze verbreedt, dan blijft ze zoals ze is; noemt ze een andere
    instelling, dan valt ze af (None); anders zegt ze dat ze landelijk is (", landelijk?"), zoals het antwoord waar ze
    onder staat. Zonder profiel, of met een instelling in de afbakening (dan geldt `houd_instelling_vast`): ongewijzigd."""
    if not profiel or not profiel.strip() or (afbakening is not None and afbakening.instellingen):
        return vraag
    naam = _profielnaam(profiel)
    if _noemt(vraag, naam) or _VERBREEDT.search(vraag):
        return vraag
    if _noemt_een_andere(vraag, naam):
        return None
    return _voor_het_slot(vraag, ", landelijk")


# Het onderwerp van een waarom-vraag: een telling ("het aantal eerstejaars") of een maat ("het rendement").
_TELWOORD = re.compile(
    r"\b(eerstejaars(?:studenten)?|instromers|ingeschrevenen|inschrijvingen|studenten|gediplomeerden|afgestudeerden|"
    r"diploma's|uitvallers|vsv'ers)\b",
    re.IGNORECASE,
)
_MAATWOORD = re.compile(r"\b(instroom|uitval|doorstroom|rendement|diplomarendement|studiesucces)\b", re.IGNORECASE)
_HET = frozenset({"rendement", "diplomarendement", "studiesucces"})
_SECTORTEKST = {
    frozenset({"hbo"}): "het hbo",
    frozenset({"wo"}): "het wo",
    frozenset({"mbo"}): "het mbo",
    frozenset({"hbo", "wo"}): "het hoger onderwijs",
}


def _richting(afbakening: Gespreksafbakening) -> str | None:
    """De studierichting van het antwoord zoals de vraag haar noemt ("in de techniek"), anders uit de selectie."""
    for m in _DOMEIN.finditer(afbakening.vraag):
        if m.group(0).lower() != "onderwijs":  # "hoger onderwijs" is geen richting
            voor = re.search(r"\bin\s+(?:de\s+|het\s+)?$", afbakening.vraag[: m.start()], re.IGNORECASE)
            return f"{voor.group(0) if voor else 'in '}{m.group(0).lower()}"
    for waarde in afbakening.waarden:
        if (m := _DOMEIN.fullmatch(waarde.strip())) and m.group(0).lower() != "onderwijs":
            return f"in {m.group(0).lower()}"
    return None


def _verklaaronderwerp(afbakening: Gespreksafbakening) -> str | None:
    """ "het aantal eerstejaars in de techniek": de maat van de vraag met haar studierichting; None zonder maat."""
    if m := _TELWOORD.search(afbakening.vraag):
        onderwerp = f"het aantal {m.group(1).lower()}"
    elif m := _MAATWOORD.search(afbakening.vraag):
        woord = m.group(1).lower()
        onderwerp = f"{'het' if woord in _HET else 'de'} {woord}"
    else:
        return None
    richting = _richting(afbakening)
    return f"{onderwerp} {richting}" if richting else onderwerp


# Het antwoord zette de instelling al naast landelijk (#1441): een tabelkop met een kolom "Landelijk" (ook "Landelijk
# gemiddelde/totaal") of de zin "naast het landelijke (beeld)" / "het landelijke beeld". Smal gehouden: een losse
# vermelding van "landelijk" in de lopende tekst telt niet.
_LANDELIJK_NAAST = re.compile(
    r"^\s*\|(?:[^|\n]*\|)*\s*landelijk(?:e)?(?:\s+(?:gemiddelde|totaal|beeld))?\s*\|"
    r"|\bnaast\s+het\s+landelijke?\b|\bhet\s+landelijke\s+beeld\b",
    re.IGNORECASE | re.MULTILINE,
)


def toont_landelijke_vergelijking(tekst: str) -> bool:
    """Of de antwoordtekst de instelling al naast landelijk zette (#1441)."""
    return bool(tekst) and bool(_LANDELIJK_NAAST.search(tekst))


def verklarende_vraag(afbakening: Gespreksafbakening, tekst: str = "") -> str | None:
    """Een verklarende vervolgstap bij een waarom-vraag, uit de afbakening (#1351); None als ze er niet genoeg voor
    vastlegt.

    Bij één instelling een vergelijking met het landelijke verloop in haar onderwijs, over dezelfde jaren; landelijk
    een uitsplitsing: naar vooropleiding als het antwoord al één studierichting is, anders per studierichting. De vraag
    noemt het onderwerp en de afbakening, zodat ze op zichzelf staat. Bij één instelling vervalt de stap (None) als de
    antwoordtekst `tekst` de instelling al naast landelijk zette (#1441); de gewone kandidaten komen dan vooraan."""
    if not (onderwerp := _verklaaronderwerp(afbakening)):
        return None
    sector = _SECTORTEKST.get(afbakening.sectoren, "")
    if len(afbakening.instellingen) == 1:
        if toont_landelijke_vergelijking(tekst):
            return None
        jaren = afbakening.perioden
        span = f" van {periode.label(jaren[0])} tot en met {periode.label(jaren[-1])}" if len(jaren) >= 2 else ""
        waar = f"landelijk in {sector}" if sector else "landelijk"
        vraag = f"Hoe ontwikkelde {onderwerp} zich {waar}{span}, vergeleken met {afbakening.instellingen[0]}?"
    elif afbakening.instellingen:
        return None
    else:
        snede = "naar vooropleiding" if _richting(afbakening) else "per studierichting"
        vraag = f"Hoe verschilt {onderwerp}{f' in {sector}' if sector else ''} {snede}?"
    vraag = vraag[0].upper() + vraag[1:]
    return vraag if _leesbaar(vraag) else None


def kies(
    steps: list[tuple[str, str]],
    gevraagd: str,
    getoond: list[str],
    n: int = MAX_VERVOLGVRAGEN,
    tekst: str = "",
    afbakening: Gespreksafbakening | None = None,
    profielinstelling: str | None = None,
) -> list[str]:
    """Tot `n` vervolgvragen: eerst (tot twee) uit de vraagcontext van `tekst` (#615), dan uit de
    voorbeeldvragen van de datasets van de beurt, om en om per dataset.

    Niet de vraag die de gebruiker net stelde en niets wat dit gesprek al eerder aanbood (`getoond`);
    hoofdletters en spaties tellen daarbij niet. Zonder geladen dataset: geen vragen. Met de `afbakening` van het
    antwoord (#1351) valt een kandidaat die haar verlaat af (`buiten_afbakening`), noemt bij één instelling elke
    gewone kandidaat die instelling of zegt ze dat ze verbreedt (`houd_instelling_vast`), en krijgt een waarom-vraag
    eerst een verklarende stap (`verklarende_vraag`). Met een `profielinstelling` en een antwoord zonder instelling zegt
    elke knop die de profielinstelling niet noemt, dat hij landelijk is (`houd_profiel_vast`, #1720).
    """
    bekend = {_vorm(gevraagd), *map(_vorm, getoond)}
    per_dataset = [_beantwoordbaar(dataset_id) for dataset_id in datasets_van(steps)]
    if not per_dataset:
        return []
    verklarend: list[str] = []
    if afbakening and (vraagt_verklaring(afbakening.vraag) or vraagt_verklaring(gevraagd)):
        verklarend = [v] if (v := verklarende_vraag(afbakening, tekst)) else []
    kandidaten = chain(uit_vraagcontext(steps, tekst), chain.from_iterable(zip_longest(*per_dataset)))
    # Een gewone kandidaat noemt bij één instelling die instelling (#1351, AC1); wat al getoond is in de oude vorm, komt
    # ook met de instelling erin niet terug. De verklarende stap noemt de instelling al en blijft zoals ze is.
    binnen = (
        houd_instelling_vast(v, afbakening)
        for v in kandidaten
        if v and not buiten_afbakening(v, afbakening) and _vorm(v) not in bekend
    )
    gekozen: list[str] = []
    for kandidaat in chain(verklarend, binnen):
        if len(gekozen) == n:
            break
        # Ook de verklarende stap: bij een landelijk antwoord noemt ze de profielinstelling niet (#1720).
        vraag = houd_profiel_vast(kandidaat, afbakening, profielinstelling) if kandidaat else None
        if vraag and _vorm(vraag) not in bekend:
            gekozen.append(vraag)
            bekend.add(_vorm(vraag))
    return gekozen
