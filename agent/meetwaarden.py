"""Welke getallen een toolresultaat als meetwaarde levert (#415).

De getalcontrole (grounding) vraagt alleen of een getal ergens in de tooluitvoer staat:
een opleidingscode 36201, een rijtelling of een stuk van een data_key telt daar mee.
Voor een citatie is dat te zwak; die moet zeggen uit welke cel een getal komt. Hier
staan alleen getypeerde meetwaarden: getallen in een meetkolom van een rij, de uitkomst
van een KPI en het resultaat van een analyse. Codes, identificaties en metadata vallen af.
"""

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

from onderwijsbronnen.duo.financien import KENGETALLEN

from data import vacatures_ontstaan
from data.arbeidsmarkt import ROA_EENHEDEN
from tools import (
    TOOL_RUN_ANALYSIS,
    cbs_meta,
    collegegeld,
    financien,
    herkomst_studenten,
    kwaliteitsafspraken,
    mbo_indicatoren,
    mbo_locaties,
    studiekeuze,
    wo_personeel,
)
from tools.analysis import SCRIPTCONSTANTEN
from tools.arbeidsmarkt import ROA_ID, ROA_ONDERDELEN, ROA_SCHOOLVERLATERS_OUD, UWV_ID, roa_blokken, roa_onderdeelnaam
from tools.kolomlabel import kolomlabel

from . import kpi_bron

# Een kolom die iets aanwijst in plaats van meet: OPLEIDINGSCODE, BRIN_NUMMER, CBS' ID.
_IDENTIFICATIE = re.compile(r"code|nummer|brin|(?:^|[_\s])(?:id|nr|key)(?:$|[_\s])", re.IGNORECASE)
# Een jaartal in een periodekolom (STUDIEJAAR 2023) zegt welke rij het is, niet hoeveel.
_PERIODE = re.compile(r"jaar|periode", re.IGNORECASE)
_JAREN = range(1900, 2101)
_LABEL = "_label"
_RIJEN = ("rijen", "preview")
# Zoveel cellen van de rij beschrijven de selectie; meer maakt de uitleg onleesbaar.
_MAX_CELLEN = 6


@dataclass(frozen=True)
class Meetwaarde:
    """Eén getypeerde waarde: onder welke cijfers een tekst haar schrijft, en waar ze staat."""

    cijfers: frozenset[str]
    maat: str
    selectie: tuple[str, ...] = ()  # de andere cellen van haar rij, in woorden
    data_key: str | None = None
    eenheid: str | None = None
    # De bron in woorden: zonder data_key (een UWV- of ROA-resultaat van vóór #577), of een voorgeschreven bronregel
    # (WOPI) en een vaste waarde van een andere bron dan de tabel (de signaleringswaarden van de Inspectie, #956), of
    # een bron zonder tabel in de store (de wettekst van het collegegeld, #970).
    bron: str | None = None
    rij: int | None = None  # positie in de rijen van de tabel achter data_key (CH-07)
    # De waarde zonder teken, voor een getal met decimale komma in de tekst (0,69; 2,0 %; `schrijft`): alleen van een
    # bron met een eigen resultaatvorm (financien, WOPI; #956; ook SKDB, het collegegeld en de mbo-indicatoren). Een getal met komma krijgt
    # alleen zo een citatie, en een geheel getal onder 1.000 alleen als het deze waarde exact is (SKDB-capaciteit 71,
    # #963); het collegegeld heeft geen bedrag onder 1.000, maar volgt dezelfde regel.
    decimaal: Decimal | None = None


def _getal(waarde) -> frozenset[str] | None:
    """De gehele cijfers van een getal zoals een tekst ze schrijft: afgekapt of afgerond, zonder teken."""
    if isinstance(waarde, bool) or not isinstance(waarde, int | float):
        return None
    try:
        if not math.isfinite(waarde):
            return None
    except OverflowError:  # een int van 309+ cijfers past niet in een float: geen meetwaarde, geen crash
        return None
    n = abs(waarde)
    return frozenset({str(math.trunc(n)), str(round(n))})


def _meetkolom(kolom: str, waarde) -> bool:
    if _getal(waarde) is None or _IDENTIFICATIE.search(kolom):
        return False
    return not (_PERIODE.search(kolom) and waarde in _JAREN)


def _selectie(rij: dict, maat: str) -> tuple[str, ...]:
    """De cellen naast de meetwaarde die zeggen welke rij het is; een label wint van zijn code."""
    gelabeld = {k.upper() for k in rij}
    cellen = [
        f"{kolomlabel(kolom.removesuffix(_LABEL))}: {waarde}"
        for kolom, waarde in rij.items()
        if kolom != maat
        and waarde is not None
        and kolom.upper() != "ID"
        and f"{kolom}{_LABEL}".upper() not in gelabeld
        and not _meetkolom(kolom, waarde)
    ]
    return tuple(cellen[:_MAX_CELLEN])


def _uit_rijen(rijen, data_key: str | None) -> Iterator[Meetwaarde]:
    for positie, rij in enumerate(rijen if isinstance(rijen, list) else ()):
        if not isinstance(rij, dict):
            continue
        for kolom, waarde in rij.items():
            if _meetkolom(kolom, waarde) and (cijfers := _getal(waarde)):
                yield Meetwaarde(cijfers, kolom, _selectie(rij, kolom), data_key, rij=positie)


def _uit_kpi(kpi: kpi_bron.Kpi) -> Iterator[Meetwaarde]:
    """Een KPI is één meetwaarde: het getal zelf, en de cijfers zoals de tool het schreef (#420)."""
    bron = kpi.bron or {}
    cijfers = _getal(kpi.raw)
    if cijfers is None:
        return
    geschreven = re.sub(r"[^\d,]", "", kpi.waarde).split(",")[0]
    selectie = [f"Berekening: {bron.get('metric')} van {kolomlabel(str(bron.get('kolom')))}"]
    if kpi.periode is not None:
        selectie.append(f"Periode: {kpi.periode.get('van')} – {kpi.periode.get('tot')}")
    yield Meetwaarde(
        cijfers | ({geschreven} if geschreven else set()),
        str(kpi.label or bron.get("kolom")),
        tuple(selectie),
        bron.get("data_key") if isinstance(bron.get("data_key"), str) else None,
        "%" if bron.get("metric") == "pct_change" else None,
    )


def _uit_analyse(resultaat, data_key: str | None) -> Iterator[Meetwaarde]:
    """Wat een analyse teruggaf: een los getal, een dict met uitkomsten of rijen."""
    if (cijfers := _getal(resultaat)) is not None:
        yield Meetwaarde(cijfers, "resultaat", (), data_key)
    # De rijen van een analyse zijn niet die van de tabel achter data_key: geen positie.
    elif isinstance(resultaat, list):
        yield from (replace(w, rij=None) for w in _uit_rijen(resultaat, data_key))
    elif isinstance(resultaat, dict):
        yield from (replace(w, rij=None) for w in _uit_rijen([resultaat], data_key))


# Het sectorgetal telt clusters die deze app aan de sector toewees, naar rato (#449, #460): geen UWV-cijfer.
_UWV_GEWOGEN = "Vacatures in de sector, lokaal gewogen"


def _blok(parsed: dict, naam: str) -> dict:
    blok = parsed.get(naam)
    return blok if isinstance(blok, dict) else {}


def _arbeidsmarktbron(parsed: dict, tekst: str) -> tuple[str | None, str | None]:
    """(data_key, bron): met een data_key wijst de citatie naar de tabel in de store, die de bron en de
    peildatum of versie zelf kent (#577); een ouder resultaat zonder key houdt de bron in woorden."""
    data_key = parsed.get("data_key") if isinstance(parsed.get("data_key"), str) else None
    return data_key, None if data_key else tekst


def _uit_uwv(parsed: dict) -> Iterator[Meetwaarde]:
    """UWV-vacatures (CH-39): het totaal, de sector en elk beroepencluster, op plaats en peildatum.

    Met een sector staan de clusters in `uwv_broncijfer` en het sectorgetal in `gewogen_aandeel`
    (#460); dat getal is onze weging over onze clustertoewijzing, en de maat zegt dat."""
    data_key, bron = _arbeidsmarktbron(
        parsed, f"{parsed.get('bron')}, {parsed.get('peildatum')}"
    )  # de toolbron noemt UWV al
    plaats = tuple(
        f"{label}: {parsed[k]}" for k, label in (("provincie", "Provincie"), ("gemeente", "Gemeente")) if parsed.get(k)
    )
    naam_sector = _blok(parsed, "lokale_classificatie").get("sector")
    sector = (f"Sector: {naam_sector}",) if naam_sector else ()
    gewogen = _blok(parsed, "gewogen_aandeel").get("vacatures_sector")
    for waarde, maat, selectie in (
        (parsed.get("totaal_vacatures"), "Vacatures", plaats),
        (gewogen, _UWV_GEWOGEN, plaats + sector),
    ):
        if (cijfers := _getal(waarde)) is not None:
            yield Meetwaarde(cijfers, maat, selectie, data_key, bron=bron)
    clusters = (_blok(parsed, "uwv_broncijfer") or parsed).get("clusters")
    for naam, aantal in clusters.items() if isinstance(clusters, dict) else ():
        if (cijfers := _getal(aantal)) is not None:
            yield Meetwaarde(cijfers, "Vacatures", (*plaats, *sector, f"Beroepencluster: {naam}"), data_key, bron=bron)


def _uit_roa(parsed: dict) -> Iterator[Meetwaarde]:
    """ROA per onderdeel, opleiding en indicator (CH-39); de regio per onderdeel uit `herkomst`,
    zodat een landelijke terugval landelijk heet. Bij een ho-onderdeel ook de gekoppelde categorieën en de
    opleidingstypen (#745), elk met hun eigen herkomst."""
    data_key, bron = _arbeidsmarktbron(parsed, f"{parsed.get('bron')} ({parsed.get('versie')})")  # "ROA, AIS tot 2030"
    sis = parsed.get("sis") if isinstance(parsed.get("sis"), str) else None
    for blok in roa_blokken(parsed):
        gegeven = blok.get("herkomst")
        herkomst: dict = gegeven if isinstance(gegeven, dict) else {}
        for onderdeel in ROA_ONDERDELEN:
            sleutel, naam = onderdeel, roa_onderdeelnaam(onderdeel, sis)
            if onderdeel == "schoolverlaters" and onderdeel not in blok and ROA_SCHOOLVERLATERS_OUD in blok:
                # Een resultaat van vóór #1091 (editie 2025): de sleutel noemde het SIS-jaar zelf.
                sleutel, naam = ROA_SCHOOLVERLATERS_OUD, "Schoolverlaters (SIS 2024)"
            regio = herkomst.get(sleutel) or blok.get("regio")
            opleidingen = blok.get(sleutel)
            for opleiding, indicatoren in opleidingen.items() if isinstance(opleidingen, dict) else ():
                for indicator, waarden in indicatoren.items() if isinstance(indicatoren, dict) else ():
                    for soort, waarde in waarden.items() if isinstance(waarden, dict) else ():
                        if (cijfers := _getal(waarde)) is not None:
                            selectie = (f"Opleiding: {opleiding}", f"Regio: {regio}", naam)
                            # "%" bij perc; bij de prognose ook "% van de werkgelegenheid tot 2030" (#1613).
                            eenheid = ROA_EENHEDEN.get(soort)
                            yield Meetwaarde(cijfers, indicator, selectie, data_key, eenheid, bron)


_AFRONDINGEN = (ROUND_HALF_UP, ROUND_HALF_EVEN)


def schrijft(waarde: Meetwaarde, geschreven: Decimal) -> bool:
    """Schrijft een tekst deze waarde als `geschreven` (zonder teken): dezelfde waarde op de decimalen van de tekst,
    half naar boven of half naar even afgerond. 0,50 is 0,5 maar niet 0,57; 3,2 is 3,17 en 3,24."""
    if waarde.decimaal is None:
        return False
    exponent = geschreven.as_tuple().exponent
    if not isinstance(exponent, int):  # oneindig of NaN: geen getal uit een tekst
        return False
    stap = Decimal(1).scaleb(exponent)
    return any(waarde.decimaal.quantize(stap, wijze) == geschreven for wijze in _AFRONDINGEN)


def _afgerond(waarde, maat: str, selectie: tuple[str, ...], data_key, eenheid=None, bron=None) -> Iterator[Meetwaarde]:
    """Eén waarde zoals een tool met een eigen resultaatvorm haar afgerond geeft, met haar decimale waarde (#956)."""
    if (cijfers := _getal(waarde)) is not None:
        decimaal = abs(Decimal(repr(waarde)))
        yield Meetwaarde(cijfers, maat, selectie, data_key, eenheid, bron, decimaal=decimaal)


def _sleutel(parsed: dict) -> str | None:
    return parsed.get("data_key") if isinstance(parsed.get("data_key"), str) else None


# De kengetallen onder hun naam in de uitkomst van get_bestuursfinancien (rentabiliteit in procent), met de naam zoals
# een zin hem noemt: "liquiditeit", niet "Liquiditeit (current ratio)".
_KENGETALLEN = {
    ("rentabiliteit_procent" if k.sleutel == "rentabiliteit" else k.sleutel): k.naam.split(" (")[0] for k in KENGETALLEN
}


def _uit_jaar(jaar: dict, eenheid: dict, sector: str, data_key, inspectie: str) -> Iterator[Meetwaarde]:
    """De getallen van één verslagjaar van één eenheid: per kengetal bestuur, sectorcijfer en verschil; rijksbijdragen
    en de signaleringswaarden van de Inspectie (met die bron, niet die van DUO).

    De maat is het kengetal; wat het getal ervan is (het sectorcijfer, het verschil, de signaleringswaarde) staat als
    cel in de selectie, zodat een zin die "sector" of "signaleringswaarde" zegt de juiste kandidaat aanwijst (CH-08)."""
    verslagjaar = f"Verslagjaar: {jaar.get('verslagjaar')}"
    bestuur = (f"Bestuur: {eenheid.get('naam')}", verslagjaar, f"Variant: {jaar.get('variant')}")
    rollen = {
        "bestuur": bestuur,
        "sector": (f"Sectorcijfer: {sector}", verslagjaar),
        "verschil": (*bestuur, f"Verschil met de sector: {sector}"),
    }
    for sleutel, naam in _KENGETALLEN.items():
        waarden = _blok(jaar, sleutel)
        procent = "%" if sleutel == "rentabiliteit_procent" else None
        for rol, selectie in rollen.items():
            yield from _afgerond(waarden.get(rol), naam, selectie, data_key, procent)
    yield from _afgerond(jaar.get("rijksbijdragen_eur"), "Rijksbijdragen", bestuur, data_key, "€")
    yield from _afgerond(jaar.get("rijksbijdragen_mln_eur"), "Rijksbijdragen", bestuur, data_key, "€ mln")
    yield from _afgerond(jaar.get("werkplaatsfunctie_eur"), "Rijksbijdrage werkplaatsfunctie", bestuur, data_key, "€")
    grenzen = {"liquiditeit": jaar.get("liquiditeit_signaleringswaarde")}
    for signaal in jaar.get("signaleringen") or ():
        if isinstance(signaal, dict) and signaal.get("kengetal") in _KENGETALLEN:
            grenzen.setdefault(signaal["kengetal"], signaal.get("signaleringswaarde"))
    for kengetal, grens in grenzen.items():
        selectie = (*bestuur, "Grens: signaleringswaarde")
        yield from _afgerond(grens, _KENGETALLEN[kengetal], selectie, data_key, bron=inspectie)


def _uit_financien(parsed: dict) -> Iterator[Meetwaarde]:
    """get_bestuursfinancien (#935, #956): per eenheid en verslagjaar de kengetallen van het bestuur, het sectorcijfer
    en het verschil, de rijksbijdragen en de signaleringswaarden; en het aantal eenheden in het sectorcijfer."""
    data_key = _sleutel(parsed)
    sectorcijfer = _blok(parsed, "sectorcijfer")
    sector = str(sectorcijfer.get("sector"))
    waarden = _blok(parsed, "signaleringswaarden")
    inspectie = f"{waarden.get('bron')} ({waarden.get('jaar')})"
    for eenheid in parsed.get("eenheden") or ():
        reeks = eenheid.get("reeks") if isinstance(eenheid, dict) else None
        for jaar in reeks if isinstance(reeks, list) else ():
            if isinstance(jaar, dict):
                yield from _uit_jaar(jaar, eenheid, sector, data_key, inspectie)
    for jaar, aantal in _blok(sectorcijfer, "eenheden_per_jaar").items():
        per_kengetal = aantal.items() if isinstance(aantal, dict) else [(None, aantal)]
        for kengetal, n in per_kengetal:
            selectie = (
                f"Sectorcijfer: {sector}",
                f"Verslagjaar: {jaar}",
                *([f"Kengetal: {kengetal}"] if kengetal else []),
            )
            yield from _afgerond(n, "Eenheden", selectie, data_key)


# De kolommen van get_wo_personeel die geen functie, aanstelling of leeftijdsklasse zijn, in woorden.
_WOPI_MATEN = {
    "totaal": "Personeel",
    "wetenschappelijk_personeel": "Wetenschappelijk personeel",
    "obp": "Ondersteunend en beheerspersoneel (OBP)",
    "vrouwen": "Vrouwen",
    "aandeel_vrouwen_procent": "Aandeel vrouwen",
    "aandeel_tijdelijk_procent": "Aandeel tijdelijk",
}
_WOPI_GROEP = {"vast_tijdelijk": "Aanstelling", "leeftijd": "Leeftijd"}


def _wopi_maat(kolom: str, uitsplitsing: str) -> str:
    if maat := _WOPI_MATEN.get(kolom) or wo_personeel.FUNCTIES.get(kolom):
        return maat
    return f"{_WOPI_GROEP[uitsplitsing]} {kolom}" if uitsplitsing in _WOPI_GROEP else kolom


def _uit_wopi(parsed: dict) -> Iterator[Meetwaarde]:
    """get_wo_personeel (#936, #956): elk getal van elk jaar, in fte of personen; een aandeel in procent. De citatie
    noemt de voorgeschreven bronregel, met de GEZO-variant."""
    data_key = _sleutel(parsed)
    instelling = parsed.get("instelling")
    naam = instelling.get("naam") if isinstance(instelling, dict) else "landelijk"
    regel = _blok(parsed, "bron").get("regel")
    gezo = wo_personeel.GEZO_KORT.get(str(parsed.get("gezo")), str(parsed.get("gezo")))
    for rij in parsed.get("cijfers") or ():
        if not isinstance(rij, dict):
            continue
        selectie = (f"Instelling: {naam}", f"Peildatum: {rij.get('peildatum')}", f"Variant: {gezo}")
        for kolom, waarde in rij.items():
            if kolom in ("jaar", "peildatum"):
                continue
            eenheid = "%" if kolom.endswith("_procent") else parsed.get("eenheid")
            maat = _wopi_maat(kolom, str(parsed.get("uitsplitsing")))
            yield from _afgerond(waarde, maat, selectie, data_key, eenheid, regel if isinstance(regel, str) else None)


# De velden van een rij van get_studiekeuze die zeggen waar de rij over gaat (#957), in woorden; een code is geen maat.
_SKDB_SELECTIE = {
    "instelling": "Instelling",
    "opleiding": "Opleiding",
    "studie": "Studie",
    "bachelor": "Bachelor",
    "master": "Master",
    "mbo_opleiding": "Mbo-opleiding",
    "hbo_studie": "Hbo-studie",
    "vorm": "Vorm",
    "plaats": "Plaats",
    "voertaal": "Voertaal",
    "studiejaar": "Studiejaar",
}
_SKDB_GEEN_MAAT = {
    "croho",
    "studiecode",
    "master_studiecode",
    "master_croho",
    "rang",
    "numerus_fixus_studiejaar",
    "keren_meedoen",
}


def _skdb_eenheid(kolom: str) -> str | None:
    if kolom.endswith("_pct"):
        return "%"
    return "€" if kolom.startswith("salaris") else None


def _uit_skdb(parsed: dict) -> Iterator[Meetwaarde]:
    """get_studiekeuze (#957): elk getal van elke getoonde rij, met instelling, opleiding en vorm als selectie en de
    voorgeschreven bronregel van LCSK."""
    data_key = _sleutel(parsed)
    regel = _blok(parsed, "bron").get("regel")
    for rij in parsed.get("rijen") or ():
        if not isinstance(rij, dict):
            continue
        selectie = tuple(
            f"{label}: {rij[veld]}" for veld, label in _SKDB_SELECTIE.items() if rij.get(veld) not in (None, "")
        )
        for kolom, waarde in rij.items():
            if kolom in _SKDB_SELECTIE or kolom in _SKDB_GEEN_MAAT:
                continue
            yield from _afgerond(
                waarde,
                kolomlabel(kolom),
                selectie,
                data_key,
                _skdb_eenheid(kolom),
                regel if isinstance(regel, str) else None,
            )


def _uit_collegegeld(parsed: dict) -> Iterator[Meetwaarde]:
    """get_collegegeld (#729, #970): het volledige bedrag (voltijd) en het minimum en maximum van het gedeeltelijke
    (deeltijd en duaal) van één studiejaar, in euro, met de wettekst en haar versie als bron; er is geen tabel in de
    store. Deeltijd en duaal staan als twee cellen, zodat een zin die er één noemt de rij aanwijst; het maximum is in
    de wet gelijk aan het volledige bedrag, en dan beslist de zin (voltijd of deeltijd)."""
    bron = _blok(parsed, "bron")
    regel = f"{bron.get('naam')}, versie van {bron.get('versie')}"
    jaar = f"Studiejaar: {parsed.get('studiejaar')}"
    voltijd = _blok(parsed, "voltijd").get("bedrag_euro")
    yield from _afgerond(voltijd, "Volledig wettelijk collegegeld", (jaar, "Vorm: voltijd"), None, "€", regel)
    gedeeltelijk = _blok(parsed, "deeltijd_en_duaal")
    for veld, grens in (("minimum_euro", "minimum"), ("maximum_euro", "maximum")):
        selectie = (jaar, "Vorm: deeltijd", "Vorm: duaal", f"Bedrag: {grens}")
        yield from _afgerond(gedeeltelijk.get(veld), "Gedeeltelijk wettelijk collegegeld", selectie, None, "€", regel)


def _uit_mbo_indicatoren(parsed: dict) -> Iterator[Meetwaarde]:
    """get_mbo_indicatoren (#727, #982): per indicator en schooljaar de waarde van de instelling, die van de
    vergelijkingsgroep en hun verschil, in procent op één decimaal. De groep heet zoals een tekst haar noemt ("alle
    roc's", "de beroepscolleges"); het verschil heeft de cel "Verschil", zodat een kop "Verschil (procentpunt)" het
    aanwijst."""
    naam = _blok(parsed, "instelling").get("naam")
    groep = str(_blok(parsed, "vergelijkingsgroep").get("omschrijving")).split(" (")[0]
    bron = _blok(parsed, "bron")
    regel = f"{bron.get('naam')}, editie {bron.get('editie')}"
    for sleutel, maat in mbo_indicatoren.MATEN.items():
        for jaar in parsed.get(sleutel) or ():
            if not isinstance(jaar, dict):
                continue
            instelling, schooljaar = f"Instelling: {naam}", f"Schooljaar: {jaar.get('schooljaar')}"
            for veld, selectie, eenheid in (
                ("instelling", (instelling, schooljaar), "%"),
                ("vergelijkingsgroep", (f"Vergelijkingsgroep: {groep}", schooljaar), "%"),
                ("verschil_procentpunt", (instelling, schooljaar, "Verschil"), "procentpunt"),
            ):
                yield from _afgerond(jaar.get(veld), maat, selectie, None, eenheid, regel)


def _uit_kwaliteitsafspraken(parsed: dict) -> Iterator[Meetwaarde]:
    """get_kwaliteitsafspraken_mbo: per indicator, rij, maat en periode het getal, met de instelling, de periode en de
    indeling van de rij als selectie; een percentage in "%". Een markering ("<5", "verborgen") is geen getal en heeft
    geen meetwaarde; `verschil_procentpunt` heeft de cel "Verschil"."""
    naam = _blok(parsed, "instelling").get("naam")
    bron = _blok(parsed, "bron")
    regel = f"{bron.get('naam')}, {bron.get('editie')}"
    for blok in _blok(parsed, "indicatoren").values():
        if not isinstance(blok, dict):
            continue
        maten = blok.get("maten") if isinstance(blok.get("maten"), dict) else {}
        for rij in blok.get("rijen") or ():
            if not isinstance(rij, dict):
                continue
            indeling = rij.get("indeling") if isinstance(rij.get("indeling"), dict) else {}
            delen = (f"Instelling: {naam}", *(f"{k}: {v}" for k, v in indeling.items()))
            for maat, omschrijving in maten.items():
                per_periode = rij.get(maat)
                if not isinstance(per_periode, dict):
                    continue
                eenheid = "%" if maat.endswith("_procent") else None
                for periode, waarde in per_periode.items():
                    selectie = (*delen, f"Jaar: {periode}")
                    yield from _afgerond(waarde, f"{blok.get('naam')}: {omschrijving}", selectie, None, eenheid, regel)
            if isinstance(verschil := rij.get("verschil_procentpunt"), dict):
                selectie = (*delen, f"Jaar: {verschil.get('naar')}", "Verschil")
                yield from _afgerond(
                    verschil.get("waarde"), str(blok.get("naam")), selectie, None, "procentpunt", regel
                )


def _uit_mbo_locaties(parsed: dict) -> Iterator[Meetwaarde]:
    """get_mbo_studenten_locatie: per locatie en jaar het aantal hoofdinschrijvingen, en de sommen per jaar, instelling
    en gemeente die de tool maakte, met het gebied, de instelling, de locatie en het jaar als selectie. Een onderdrukt
    aantal ("<5") is geen getal en heeft geen meetwaarde."""
    bron = _blok(parsed, "bron")
    regel = f"{bron.get('naam')}, peildatum {bron.get('peildatum')}"
    maat = "Hoofdinschrijvingen mbo"
    gebied = tuple(
        f"{label}: {waarde}"
        for veld, label in (("plaats", "Plaats"), ("gemeente", "Gemeente"), ("arbeidsmarktregio", "Arbeidsmarktregio"))
        if (waarde := _blok(parsed, "selectie").get(veld))
    )
    for jaar, som in _blok(parsed, "totaal_per_jaar").items():
        if isinstance(som, dict):
            yield from _afgerond(som.get("aantal"), maat, (*gebied, "Totaal", f"Jaar: {jaar}"), None, None, regel)
    for blok in _blok(parsed, "per_instelling").values():
        if isinstance(blok, dict) and isinstance(blok.get("per_jaar"), dict):
            for jaar, som in blok["per_jaar"].items():
                selectie = (*gebied, f"Instelling: {blok.get('instelling')}", f"Jaar: {jaar}")
                if isinstance(som, dict):
                    yield from _afgerond(som.get("aantal"), maat, selectie, None, None, regel)
    for gemeente, per_jaar in _blok(parsed, "per_gemeente").items():
        for jaar, som in per_jaar.items() if isinstance(per_jaar, dict) else ():
            if isinstance(som, dict):
                selectie = (f"Gemeente: {gemeente}", f"Jaar: {jaar}")
                yield from _afgerond(som.get("aantal"), maat, selectie, None, None, regel)
    for locatie in parsed.get("locaties") or ():
        if not isinstance(locatie, dict) or not isinstance(locatie.get("aantallen"), dict):
            continue
        delen = (
            f"Instelling: {locatie.get('instelling')}",
            f"Onderwijslocatie: {locatie.get('onderwijslocatie')}",
            f"Plaats: {locatie.get('plaats')}",
            *((f"Onderwijsaanbieder: {a}",) if (a := locatie.get("naam_onderwijsaanbieder")) else ()),
        )
        for jaar, waarde in locatie["aantallen"].items():
            yield from _afgerond(waarde, maat, (*delen, f"Jaar: {jaar}"), None, None, regel)


def _uit_herkomst(parsed: dict) -> Iterator[Meetwaarde]:
    """get_studenten_herkomst: het totaal, de sommen per herkomstgroep en per onderwijssoort, en per herkomstinstelling
    (ook per gemeente) het aantal eerstejaars, met bestemming, opleiding en jaar als selectie. Een instelling 'niet
    onderscheiden' heeft haar aantal ook als meetwaarde, onder die naam."""
    bron = _blok(parsed, "bron")
    regel = f"{bron.get('naam')}, peildatum {bron.get('peildatum')}"
    maat = "Eerstejaars naar herkomst"
    gekozen = _blok(parsed, "selectie")
    basis = tuple(
        f"{label}: {waarde}"
        for veld, label in (("instelling", "Instelling"), ("opleiding", "Opleiding"), ("jaar", "Jaar"))
        if (waarde := gekozen.get(veld))
    )
    yield from _afgerond(_blok(parsed, "totaal").get("aantal"), maat, (*basis, "Totaal"), None, None, regel)
    for groep, som in _blok(parsed, "per_herkomstgroep").items():
        if isinstance(som, dict):
            yield from _afgerond(som.get("aantal"), maat, (*basis, f"Herkomstgroep: {groep}"), None, None, regel)
    for soort, som in _blok(parsed, "per_herkomstsoort").items():
        if isinstance(som, dict):
            yield from _afgerond(som.get("aantal"), maat, (*basis, f"Herkomst: {soort}"), None, None, regel)
    for blok in parsed.get("herkomstinstellingen") or ():
        if not isinstance(blok, dict):
            continue
        selectie = (*basis, f"Herkomstinstelling: {blok.get('instelling')}")
        yield from _afgerond(blok.get("aantal"), maat, selectie, None, None, regel)
        gemeenten = blok.get("gemeenten") if isinstance(blok.get("gemeenten"), dict) else {}
        for gemeente, aantal in gemeenten.items():
            yield from _afgerond(aantal, maat, (*selectie, f"Gemeente: {gemeente}"), None, None, regel)
    for blok in parsed.get("opleidingen") or ():
        if isinstance(blok, dict):
            selectie = (*basis, f"Opleiding: {blok.get('opleiding')}", "Totaal")
            yield from _afgerond(blok.get("eerstejaars"), maat, selectie, None, None, regel)


def _uit_ontstane_vacatures(parsed: dict) -> Iterator[Meetwaarde]:
    """get_ontstane_vacatures (#1227): per beroep en jaar het aantal ontstane vacatures, met beroep en jaar als
    selectie. De rij is die in de tabel achter data_key: per beroep elk jaar, in de volgorde van het resultaat. Een
    jaar zonder cijfer (null, geen gegevens) heeft geen meetwaarde, maar telt wel als rij."""
    data_key = _sleutel(parsed)
    rij = 0
    for reeks in parsed.get("reeksen") or ():
        per_jaar = reeks.get("per_jaar") if isinstance(reeks, dict) else None
        if not isinstance(per_jaar, dict):
            continue
        for jaar, aantal in per_jaar.items():
            if (cijfers := _getal(aantal)) is not None:
                selectie = (f"Beroep: {reeks.get('beroep')}", f"Jaar: {jaar}")
                yield Meetwaarde(cijfers, "Ontstane vacatures", selectie, data_key, rij=rij)
            rij += 1


# Per dataset de vertaler van een tool met een eigen resultaatvorm: arbeidsmarkt (CH-39), financien en WOPI (#956), de
# Studiekeuzedatabase (#957), het wettelijk collegegeld (#970), de mbo-indicatoren (#982), de kwaliteitsafspraken mbo,
# de mbo-studenten per onderwijslocatie en de herkomst van eerstejaars mbo en ho.
_EIGEN_VORM = {
    UWV_ID: _uit_uwv,
    ROA_ID: _uit_roa,
    financien.DATASET: _uit_financien,
    wo_personeel.DATASET: _uit_wopi,
    studiekeuze.DATASET: _uit_skdb,
    collegegeld.DATASET: _uit_collegegeld,
    mbo_indicatoren.DATASET: _uit_mbo_indicatoren,
    kwaliteitsafspraken.DATASET: _uit_kwaliteitsafspraken,
    mbo_locaties.DATASET: _uit_mbo_locaties,
    herkomst_studenten.DATASET: _uit_herkomst,
    vacatures_ontstaan.DATASET: _uit_ontstane_vacatures,
}


def _uit(parsed, analyse: bool) -> Iterator[Meetwaarde]:
    if isinstance(parsed, dict) and (vertaler := _EIGEN_VORM.get(parsed.get("dataset"))):
        yield from vertaler(parsed)
        return
    if not isinstance(parsed, dict):
        if analyse:
            yield from _uit_analyse(parsed, None)
        return
    if "bron" in parsed and parsed["bron"] is None:  # las geen data (#201)
        return
    data_key = parsed.get("data_key") if isinstance(parsed.get("data_key"), str) else None
    if isinstance(parsed.get("bron"), dict) and "raw" in parsed:
        if (kpi := kpi_bron.kpi(parsed)) is not None:
            yield from _uit_kpi(kpi)
        return
    for naam in _RIJEN:
        yield from _uit_rijen(parsed.get(naam), data_key)
    if "resultaat" in parsed:
        gelezen = [k for k in parsed.get("gelezen") or () if isinstance(k, str)]
        yield from _uit_analyse(parsed["resultaat"], data_key or next(iter(gelezen), None))
    elif analyse and not data_key and not any(naam in parsed for naam in _RIJEN):
        yield from _uit_analyse(parsed, None)


def _onafhankelijk(parsed) -> set[frozenset[str]]:
    """De getallen van een analyse die niet van de data afhangen (CH-27): geen meetwaarde."""
    waarden = parsed.get(SCRIPTCONSTANTEN) if isinstance(parsed, dict) else None
    return {c for w in waarden if (c := _getal(w)) is not None} if isinstance(waarden, list) else set()


def meetwaarden(result: str, tool: str | None = None) -> list[Meetwaarde]:
    """De getypeerde meetwaarden van één toolresultaat; leeg bij een fout, metadata of een bronloze uitkomst."""
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return []
    eigen = _onafhankelijk(parsed)
    return [w for w in _uit(parsed, tool == TOOL_RUN_ANALYSIS) if w.cijfers not in eigen]


def _codecijfers(waarde) -> str | None:
    """Een code zoals een tekst haar schrijft: 50800, ook als JSON-tekst of als 50800.0 van pandas."""
    if isinstance(waarde, str):
        return waarde if waarde.isascii() and waarde.isdigit() else None
    if isinstance(waarde, float) and waarde.is_integer():
        waarde = int(waarde)
    return str(abs(waarde)) if isinstance(waarde, int) and not isinstance(waarde, bool) else None


def _sleutelwaarden(parsed) -> Iterator[tuple[str, object]]:
    """(sleutel, waarde) op elke diepte; een lijst geeft elk element onder haar eigen sleutel.

    RIO zet een bestuurscode in bevoegd_gezag.code en kandidaten[].code, niet in een rij.
    Met een stapel, niet recursief: een diep genest analyseresultaat haalt de stacklimiet niet."""
    stapel: list[tuple[str | None, object]] = [(None, parsed)]
    while stapel:
        sleutel, waarde = stapel.pop()
        if isinstance(waarde, dict):
            stapel.extend(waarde.items())
        elif isinstance(waarde, list):
            stapel.extend((sleutel, w) for w in waarde)
        elif sleutel is not None:
            yield sleutel, waarde


def _schemacellen(parsed: dict) -> Iterator[tuple[str, object]]:
    """(kolom, waarde) uit het kolomschema van een laadstap: de waardenlijst en de voorbeelden."""
    kolommen = parsed.get("kolommen")
    for k in kolommen if isinstance(kolommen, list) else ():
        if isinstance(k, dict) and isinstance(kolom := k.get("kolom"), str):
            for soort in ("waarden", "voorbeelden"):
                waarden = k.get(soort)
                yield from ((kolom, w) for w in (waarden if isinstance(waarden, list) else ()))


def identificaties(result: str) -> set[str]:
    """De cijfers onder een identificatiesleutel, waar ook in één toolresultaat: OPLEIDINGSCODE 50800 is een code.

    CBS' kolom ID telt niet mee: dat is een rijnummer, geen code die een tekst noemt."""
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return set()
    if not isinstance(parsed, dict):
        return set()
    return {
        cijfers
        for kolom, waarde in (*_sleutelwaarden(parsed), *_schemacellen(parsed))
        if kolom.upper() != "ID" and _IDENTIFICATIE.search(kolom) and (cijfers := _codecijfers(waarde))
    }


def eenheden(result: str) -> dict[str, str]:
    """Kolom → eenheid uit het schema van een laadstap (CBS geeft die per meetkolom).

    Het resultaat van get_maat heeft geen schema; over een CBS-tabel komt de eenheid van zijn waardekolom dan uit het
    contract (`cbs_meta.eenheden`, #1082), zodat een aantal ook daar "aantal" heet.
    """
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    uit = {
        k["kolom"]: k["eenheid"]
        for k in parsed.get("kolommen") or ()
        if isinstance(k, dict) and isinstance(k.get("kolom"), str) and isinstance(k.get("eenheid"), str)
    }
    return uit or _maateenheid(parsed)


def _maateenheid(parsed: dict) -> dict[str, str]:
    """De eenheid van de waardekolom van een get_maat-resultaat over een CBS-tabel; leeg bij een andere bron."""
    recept, kolom = parsed.get("recept"), parsed.get("waardekolom")
    if not (isinstance(recept, dict) and recept.get("bron") == "cbs" and isinstance(kolom, str)):
        return {}
    dataset = recept.get("dataset")
    eenheid = cbs_meta.eenheden(dataset).get(kolom) if isinstance(dataset, str) else None
    return {kolom: eenheid} if eenheid else {}
