"""Het dashboard Rendement (/api/dashboard/rendement) en `load_cohortrendement` voor de chattool get_rendement_mbo:
diploma's na drie jaar per eerstejaars (mbo, #898) en het jaardocument van DUO (#1537)."""

from __future__ import annotations

import pandas as pd

import tools.mbo_indicatoren as mbo_indicatoren
from core import actualiteit, brongebruik

from . import benchmark, duo_bronnen, lading, sectoren

_ONDERDEEL_JAARDOCUMENT = lading.Onderdeel("Jaarresultaat, diplomaresultaat en nieuwe vsv'ers (DUO)", "DUO")


# ─── Diploma's na drie jaar per eerstejaars (mbo, #898) ──────────────────────
# Geen cohortrendement: DUO volgt geen studenten. De tegel deelt de mbo-diploma's van een instelling in diplomajaar
# cohort + 3 door haar eerstejaars van het cohort, voor de instelling en elke peer met dezelfde regel (`_rendement`).
# Bij mbo is dat een bruikbare ruwe verhouding (Curio 2021: 4.037 / 4.459 in de fixtures). Bij hbo en wo niet: de
# diploma's van p04hogdipl tellen ook masters, associate degrees en eerdere cohorten, de eerstejaars van p02ho1ejrs
# geen hbo-masters en niemand die eerder in het ho stond; de verhouding kwam tot 2,45 en elk cohort viel af. Daar
# vervalt de tegel tot er een echte cohortbron is; het dashboard zegt waarom en waar het wel kan.

_RENDEMENT_TERMIJN = 3  # jaren tussen het cohort (het jaar van de eerstejaars) en het diplomajaar in de teller

# Waarom een cohort geen verhouding heeft. Zonder jaartal, zodat het dashboard de cohorten per reden kan noemen.
_GEEN_EERSTEJAARS = "geen eerstejaars bekend"
_GEEN_DIPLOMAS = f"geen diploma's bekend {_RENDEMENT_TERMIJN} jaar later"
_TE_VEEL_DIPLOMAS = "meer diploma's dan eerstejaars, dus geen cohortmaat"

# Wat de tegel telt, zoals het definitieblok (#736) en "Niet meegeteld" (#743) in het rapport. Alleen wat de
# teldefinities van DUO en de domeinregel mbo-instroom-mbo zeggen; tests/test_dashboard_rendement.py leest het na.
_RENDEMENT_MBO = {
    "naam": f"Diploma's na {_RENDEMENT_TERMIJN} jaar per eerstejaars",
    "termijn": _RENDEMENT_TERMIJN,
    "definitie": (
        "Per cohort (het jaar van de eerstejaars, peildatum 1 oktober) de mbo-diploma's die de instelling "
        f"{_RENDEMENT_TERMIJN} jaar later uitreikte, gedeeld door de eerstejaars van dat cohort. Eerstejaars zijn "
        "studenten die nieuw in het mbo zijn (DUO, instromende-mbo-studenten); diploma's de hoofddiploma's van "
        "dat diplomajaar (DUO, gediplomeerde-mbo-studenten). DUO volgt geen studenten: het zijn niet de diploma's "
        "van dit cohort, dus dit is een ruwe verhouding en geen cohortrendement. De instelling en het "
        "regiogemiddelde rekenen met dezelfde regel. Teller en noemer zijn ondergrenzen: DUO laat cellen met 1 tot en "
        "met 4 studenten leeg. De diploma's staan ook per geslacht, in kleinere cellen, dus daar valt meestal meer weg "
        "en is de verhouding eerder te laag dan te hoog."
    ),
    "niet_meegeteld": (
        "in de eerstejaars wie een jaar eerder al in het mbo stond ingeschreven, ook wie binnen het mbo van "
        "opleiding wisselt, en een tweede inschrijving van dezelfde student; in de diploma's een tweede diploma "
        "van dezelfde student; cellen met 1 tot en met 4 studenten, die DUO leeg laat"
    ),
    "wel_meegeteld": (
        "in de diploma's ook die van studenten uit een ander cohort, van wie eerder al in het mbo zat en van "
        "elk niveau, entree inbegrepen"
    ),
}

_GEEN_RENDEMENT_HO = (
    "Voor hbo en wo staat hier geen rendement. DUO publiceert voor het hoger onderwijs geen cohorten: alleen "
    "eerstejaars per jaar en diploma's per diplomajaar, en die zijn niet op elkaar te delen. De diploma's tellen "
    "ook masters, associate degrees en studenten uit eerdere cohorten; de eerstejaars geen hbo-masters en niemand "
    "die eerder in het hoger onderwijs stond. Het rendement per cohort staat landelijk in de CBS-cohorttabellen: "
    "vraag het in de chat of zet het in een rapport."
)


def _pseudo_cohorten(instroom: dict[int, int], dipl: dict[int, int]) -> list[dict]:
    """Per instroomjaar de gediplomeerden 3, 4 en 5 jaar later; None als dat diplomajaar er (nog) niet is, geen 0 (#902)."""
    return [
        {
            "instroom_jaar": int(jaar),
            "instroom": instroom[jaar],
            "gediplomeerden_t3": dipl.get(jaar + 3),
            "gediplomeerden_t4": dipl.get(jaar + 4),
            "gediplomeerden_t5": dipl.get(jaar + 5),
        }
        for jaar in sorted(instroom)
    ]


def _rendement(
    cohorten: list[int], instroom: dict[int, int], dipl: dict[int, int]
) -> tuple[dict[int, float], dict[int, str]]:
    """({cohort: diploma's in cohort + termijn / eerstejaars}, {cohort: waarom er geen verhouding is}).

    De ene regel voor de instelling en elke peer (#898). `cohorten` zijn de cohorten waarvan DUO het diplomajaar al
    publiceert; elk daarvan krijgt een verhouding of een reden, zodat er niets stil uitvalt. Een verhouding boven 1 is
    geen cohortmaat en staat bij de redenen, voor de instelling en de peers gelijk.
    """
    rendement: dict[int, float] = {}
    weggelaten: dict[int, str] = {}
    for cohort in cohorten:
        eerstejaars = instroom.get(cohort)
        diplomas = dipl.get(cohort + _RENDEMENT_TERMIJN)
        if not eerstejaars:
            weggelaten[cohort] = _GEEN_EERSTEJAARS
        elif not diplomas:
            weggelaten[cohort] = _GEEN_DIPLOMAS
        elif diplomas > eerstejaars:
            weggelaten[cohort] = _TE_VEEL_DIPLOMAS
        else:
            rendement[cohort] = round(diplomas / eerstejaars, 4)
    return rendement, weggelaten


def _benchmark_rendement(peers: dict[str, dict[int, float]]) -> tuple[dict[int, float], dict[int, int]]:
    """({cohort: gemiddelde van de peers}, {cohort: aantal peers in dat gemiddelde})."""
    per_cohort: dict[int, list[float]] = {}
    for rendement in peers.values():
        for cohort, waarde in rendement.items():
            per_cohort.setdefault(cohort, []).append(waarde)
    gemiddelde = {c: round(sum(w) / len(w), 4) for c, w in sorted(per_cohort.items())}
    return gemiddelde, {c: len(w) for c, w in sorted(per_cohort.items())}


def _laad_rendement(instelling: str) -> dict:
    instelling = lading.resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}
    return lading.poging(_rendement_ho, instelling) or _rendement_mbo(instelling) or result


@lading.dashboardlading
def load_cohortrendement(instelling: str) -> dict:
    """De rendementlading zonder het jaardocument: voor de chattool get_rendement_mbo, die alleen de cohortmaat geeft."""
    return _laad_rendement(instelling)


@lading.dashboardlading
def load_dashboard_rendement(instelling: str) -> dict:
    """De rendementlading van Mijn instelling: bij het mbo ook het jaardocument van DUO (#1537)."""
    result = _laad_rendement(instelling)
    if result.get("type") == "mbo" and (jaardocument := _jaardocument(result["instelling"])):
        result["jaardocument"] = jaardocument
    return result


def _jaardocument(instelling: str) -> dict | None:
    """Jaarresultaat, diplomaresultaat en nieuwe vsv'ers uit DUO's indicatoren per instelling (#1537), uit dezelfde
    functie als de chattool get_mbo_indicatoren: dezelfde getallen, definities, vergelijkingsgroep en bron.

    De vergelijkingsgroep is de landelijke groep van DUO (alle roc's of alle beroepscolleges), niet de regionale groep
    van het dashboard. De noot van de tool is een aanwijzing aan het taalmodel en gaat niet mee. Staat de instelling niet
    in het bestand, dan None zonder gat; laadt het bestand niet, dan None en een gat in `niet_beschikbaar` (#901), en
    de rest van de rendementlading blijft staan.
    """
    try:
        profiel = lading.instellingsprofiel(instelling)
        if profiel is None or profiel.get("sector") != "mbo":
            return None
        uit = mbo_indicatoren.indicatoren_van(profiel)
    except Exception as e:
        oorzaak = e.__cause__ if isinstance(e.__cause__, Exception) else e
        lading.niet_beschikbaar(
            oorzaak, "rendement-mbo: jaardocument niet beschikbaar", onderdeel=_ONDERDEEL_JAARDOCUMENT
        )
        return None
    if uit is None:
        return None
    bron = uit["bron"]
    brongebruik.meld(
        {
            "bron": mbo_indicatoren.BRONNAAM,
            "dataset": mbo_indicatoren.DATASET,
            "titel": mbo_indicatoren.BRONTITEL,
            "url": bron["url"],
            "editie": bron["editie"],
            "peildatum": bron["peildatum"],
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return {k: v for k, v in uit.items() if k not in ("noot", "dataset")}


def _rendement_ho(instelling: str) -> dict | None:
    """Een hbo- of wo-instelling krijgt geen rendement, alleen de reden (#898). Of ze in het ho staat, zegt
    p01hoinges; dat bestand draagt hier geen getal en staat dus niet in het bronblok."""
    try:
        with brongebruik.verzamel():
            df_inges = duo_bronnen.load_ho_ingeschrevenen()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "rendement-ho: niet beschikbaar", instelling)
        return None
    if not df_inges["INSTELLINGSNAAM_ACTUEEL"].str.lower().eq(instelling.lower()).any():
        return None
    return {"instelling": instelling, "gevonden": True, "type": "ho", "geen_rendement": _GEEN_RENDEMENT_HO}


def _mbo_cohorten(instroom: pd.DataFrame, df_dipl_mbo: pd.DataFrame) -> list[int]:
    """De cohorten met een gepubliceerd diplomajaar: elk jaar van de eerstejaars tot het laatste diplomajaar min de
    termijn."""
    if instroom.empty:
        return []
    laatste_diplomajaar = max(int(c[-4:]) for c in df_dipl_mbo.columns if c.startswith("DIP"))
    jaren = sorted({int(j) for j in instroom["JAAR"].dropna()})
    return [j for j in jaren if j + _RENDEMENT_TERMIJN <= laatste_diplomajaar]


def _rendement_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = duo_bronnen.load_mbo_studenten()
        df_dipl_mbo = duo_bronnen.load_mbo_gediplomeerden()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "rendement-mbo: niet beschikbaar", instelling)
        return None

    rows = df_mbo[df_mbo["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    code_naam = sectoren.mbo_code_naam(df_mbo)
    eigen = str(rows["INSTELLINGSNAAM"].iloc[0])
    try:
        instroom = sectoren.mbo_instroom(duo_bronnen.load_instromende_mbo_historisch(), code_naam)
    except Exception as e:
        lading.niet_beschikbaar(
            e, "rendement-mbo: eerstejaars niet beschikbaar", onderdeel=sectoren.ONDERDEEL_EERSTEJAARS
        )
        instroom = sectoren.mbo_instroom(None, code_naam)
    dipl = sectoren.mbo_per_instelling(df_dipl_mbo, code_naam)
    cohorten = _mbo_cohorten(instroom, df_dipl_mbo)

    def per_instelling(naam: str) -> tuple[dict[int, int], dict[int, int]]:
        """({cohort: eerstejaars}, {diplomajaar: diploma's}) van één instelling, over al haar codes (#923)."""
        return sectoren.mbo_eerstejaars(instroom, naam)[0], sectoren.mbo_dipl_reeks(dipl, sectoren.INSTELLING, naam)[0]

    eigen_instroom, eigen_dipl = per_instelling(eigen)
    rendement, weggelaten = _rendement(cohorten, eigen_instroom, eigen_dipl)
    result: dict = {
        "instelling": instelling,
        "gevonden": True,
        "type": "mbo",
        "laatste_jaar": int(rows["JAAR"].max()),
        "definitie": dict(_RENDEMENT_MBO),
        "pseudo_cohorten": _pseudo_cohorten(eigen_instroom, eigen_dipl),
        "rendement_per_jaar": rendement,
        "weggelaten": weggelaten,
    }

    ctx = benchmark.build_regio_context(instelling, "mbo")
    peers: dict[str, dict[int, float]] = {}
    peers_weggelaten: dict[str, dict[int, str]] = {}
    peernamen = sorted(benchmark.mbo_peernamen(ctx, code_naam, eigen)) if ctx else []
    for naam in peernamen:
        peer, peer_weg = _rendement(cohorten, *per_instelling(naam))
        if peer:
            peers[naam] = peer
        if peer_weg:
            peers_weggelaten[naam] = peer_weg
    # Het label telt de peers in het gemiddelde, niet de gevonden peers: een peer zonder één verhouding (BBO de Schalm,
    # geen eerstejaars) staat in peers_weggelaten (#951). `benchmark_populatie` is de groep voor de legenda.
    kop = benchmark.benchmark_kop(ctx, len(peers)) if ctx else {}
    result["benchmark_label"] = kop.get("label")
    result["benchmark_populatie"] = kop.get("populatie")
    result["benchmark_rendement"], result["benchmark_n_per_jaar"] = _benchmark_rendement(peers)
    result["peers_rendement"] = peers
    result["peers_weggelaten"] = peers_weggelaten
    return result
