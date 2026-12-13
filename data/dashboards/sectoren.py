"""De kerncijfers per sector: ho uit de p-bestanden, mbo per instelling over al haar instellingscodes (#923), met
leerwegen, hoofdgroepen, eerstejaars en gediplomeerden."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from . import aggregatie, duo_bronnen, lading

_INSTROOM_MBO = "INSTROOM MBO"
_BOL_VOLTIJD = "BOL voltijd"
_BOL_DEELTIJD = "BOL deeltijd"
_ONDERDEEL_HOOFDGROEPEN = lading.Onderdeel("Ingeschrevenen per hoofdgroep", "DUO")
ONDERDEEL_EERSTEJAARS = lading.Onderdeel("Eerstejaars", "DUO")
ONDERDEEL_GEDIPLOMEERDEN = lading.Onderdeel("Gediplomeerden", "DUO")
# De leerwegkolommen van mbo-studenten-per-instelling met hun naam in het dashboard. Samen zijn ze het totaal
# ingeschrevenen; een verdeling die er één weglaat, telt niet op tot dat totaal (Extraneus, #899).
MBO_LEERWEGEN = {"BBL": "BBL", _BOL_VOLTIJD: "BOLVT", _BOL_DEELTIJD: "BOLDT", "Extraneus": "EX"}
MBO_LEERWEG_COLS = list(MBO_LEERWEGEN.values())
# TOTAAL MBO in instromende-mbo-studenten telt de ingeschrevenen, nieuw of niet: geen instroom en geen diploma's
# (domeinregel mbo-instroom-totaal-mbo, #899).
_MBO_INGESCHREVEN_KOLOM = "TOTAAL MBO"
HOOFDGROEP = "HOOFDGROEP NAAM"
ONDERWIJSTYPEN = {"ho": ("hbo", "wo"), "mbo": ("mbo",)}


# ─── Een mbo-instelling over al haar codes (#923) ────────────────────────────
# mbo-studenten-per-instelling kent een instelling met meer codes (Curio: 21CY en 25LX); de instroom- en
# diplomabestanden tellen per code. Elke mbo-telling per instelling loopt daarom over de naam die
# mbo-studenten-per-instelling bij de code geeft, zoals de ingeschrevenen: eigen reeks, peers en rendement.

INSTELLING = "INSTELLING"


def mbo_code_naam(df_mbo: pd.DataFrame) -> dict[str, str]:
    """{instellingscode: instellingsnaam} uit mbo-studenten-per-instelling."""
    rijen = df_mbo.drop_duplicates("INSTELLINGSCODE")
    return dict(zip(rijen["INSTELLINGSCODE"].astype(str), rijen["INSTELLINGSNAAM"].astype(str), strict=True))


def mbo_per_instelling(df: pd.DataFrame, code_naam: dict[str, str]) -> pd.DataFrame:
    """df met de kolom INSTELLING: de naam bij de code. Een code buiten mbo-studenten-per-instelling hoort bij niemand."""
    return df.assign(**{INSTELLING: df["INSTELLINGSCODE"].astype(str).map(code_naam)})


def mbo_namen(codes: Iterable[str], code_naam: dict[str, str], eigen: str) -> frozenset[str]:
    """De instellingen bij `codes` op naam. De regiocontext noemt één code per instelling (die van het register); de
    naam brengt de andere codes mee. De eigen instelling valt eruit, ook onder een tweede code."""
    return frozenset(code_naam[c] for c in codes if c in code_naam) - {eigen}


def mbo_instroom(df: pd.DataFrame | None, code_naam: dict[str, str]) -> pd.DataFrame:
    """De eerstejaars mbo (INSTROOM MBO = J) uit instromende-mbo-studenten, met hun instelling."""
    if df is None or df.empty:
        df = pd.DataFrame(columns=["INSTELLINGSCODE", "JAAR", "AANTAL", _INSTROOM_MBO])
    return mbo_per_instelling(df[df[_INSTROOM_MBO] == "J"], code_naam)


def mbo_eerstejaars(instroom: pd.DataFrame, naam: str) -> tuple[dict[int, int], dict[int, int]]:
    """({jaar: eerstejaars}, {jaar: lege cellen}) van één instelling, over al haar codes."""
    return aggregatie.reeks(instroom[instroom[INSTELLING] == naam], "JAAR", "AANTAL")


def _mbo_leerwegen(rij: pd.Series) -> dict[str, int]:
    """De ingeschrevenen van één jaar per leerweg, Extraneus inbegrepen: samen het totaal ingeschrevenen (#899)."""
    return {naam: int(rij[kolom]) for naam, kolom in MBO_LEERWEGEN.items() if pd.notna(rij[kolom])}


def _mbo_sectoren(rij: pd.Series) -> dict[str, int]:
    """De leerwegen van het laatste jaar als verdeling, aflopend, zonder lege leerweg. Eén regel voor regio- en
    instellingsdashboard: eerder liet het regiodashboard Extraneus weg en telde het totaal hem wel mee (#899)."""
    return {k: v for k, v in sorted(_mbo_leerwegen(rij).items(), key=lambda x: -x[1]) if v > 0}


def mbo_ingeschrevenen_per_hoofdgroep(instelling: str) -> tuple[dict[str, int], dict[str, int]]:
    """({hoofdgroep: ingeschrevenen}, {hoofdgroep: lege cellen}) in _INSTROMENDE_MBO_HOOFDGROEP_JAAR, het laatste jaar
    van instromende-mbo-studenten.

    TOTAAL MBO telt wie in het mbo ingeschreven staat, nieuw of niet: geen eerstejaars en geen gediplomeerden
    (domeinregel mbo-instroom-totaal-mbo, #899). Het is een ander DUO-bestand dan mbo-studenten-per-instelling: de
    som per hoofdgroep wijkt af van het totaal ingeschrevenen daaruit.
    """
    try:
        df = duo_bronnen.load_instromende_mbo_hoofdgroep()
        rows = df[df["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
        if rows.empty:
            return {}, {}
        counts = aggregatie.som(rows, HOOFDGROEP, _MBO_INGESCHREVEN_KOLOM).dropna().sort_values(ascending=False)
        som = {str(k): int(v) for k, v in counts.items() if v > 0}
        return som, aggregatie.alleen_leeg(aggregatie.lege_cellen(rows, HOOFDGROEP, _MBO_INGESCHREVEN_KOLOM))
    except Exception as e:
        lading.niet_beschikbaar(e, "mbo-hoofdgroepen: niet beschikbaar", onderdeel=_ONDERDEEL_HOOFDGROEPEN)
        return {}, {}


def mbo_dipl_lang(df_dipl: pd.DataFrame) -> pd.DataFrame:
    """Het brede bestand gediplomeerde-mbo-studenten (DIPMAN2021, DIPVROUW2021, …) als rijen met JAAR en AANTAL."""
    dip_cols = [c for c in df_dipl.columns if c.startswith("DIP")]
    sleutels = [c for c in df_dipl.columns if c not in dip_cols]
    lang = df_dipl.melt(id_vars=sleutels, value_vars=dip_cols, var_name="_KOLOM", value_name="AANTAL")
    lang["JAAR"] = lang["_KOLOM"].str[-4:].astype(int)
    return lang.drop(columns="_KOLOM")


def geslacht(df: pd.DataFrame) -> dict[str, int]:
    """Ingeschrevenen per geslacht: altijd VROUW en MAN, en elke andere waarde die het bestand heeft (ONBEKEND)."""
    per = df.groupby("GESLACHT")["AANTAL_INGESCHREVENEN"].sum()
    return {g: int(per.get(g, 0)) for g in dict.fromkeys(["VROUW", "MAN", *map(str, per.index)])}


def ho_kern(hu_inges: pd.DataFrame, hu_ej: pd.DataFrame, hu_dipl: pd.DataFrame) -> dict:
    """De reeksen van één ho-instelling op het regiodashboard (#899, #902), ook voor de vergelijkingsgroep (#1267).

    Zonder geslacht: dat staat alleen in het geslacht-bestand, niet in de rijen van de bestandskeuze (#1238); het
    regiodashboard voegt het zelf toe."""
    result: dict = {}
    result["ingeschrevenen"], leeg = aggregatie.reeks(hu_inges, "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    aggregatie.met_onderdrukt(result, "ingeschrevenen", leeg)
    laatste_jaar = max(result["ingeschrevenen"], default=int(hu_inges["STUDIEJAAR"].max()))
    result["laatste_jaar"] = laatste_jaar
    laatste = hu_inges[hu_inges["STUDIEJAAR"] == laatste_jaar]
    sectoren = aggregatie.som(laatste, "ONDERDEEL", "AANTAL_INGESCHREVENEN").dropna().sort_values(ascending=False)
    result["sectoren"] = {str(k): int(v) for k, v in sectoren.items()}
    aggregatie.met_onderdrukt(
        result,
        "sectoren",
        aggregatie.alleen_leeg(aggregatie.lege_cellen(laatste, "ONDERDEEL", "AANTAL_INGESCHREVENEN")),
    )
    for sleutel, df, jaar_col, kolom in (
        ("eerstejaars", hu_ej, "STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
        ("gediplomeerden", hu_dipl, "DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
    ):
        reeks, leeg = aggregatie.reeks(df, jaar_col, kolom)
        if reeks:
            result[sleutel] = reeks
            aggregatie.met_onderdrukt(result, sleutel, leeg)
    return result


def eigen_leeg(result: dict) -> dict[int, int]:
    """De lege cellen van de eigen ingeschrevenen per jaar, voor het regiototaal."""
    return result.get("onderdrukt", {}).get("ingeschrevenen", {})


def mbo_load_gediplomeerden(inst_col: str, instelling: str) -> tuple[pd.DataFrame | None, aggregatie.Reeks]:
    try:
        df = duo_bronnen.load_mbo_gediplomeerden()
        return df, mbo_dipl_reeks(df, inst_col, instelling)
    except Exception as e:
        lading.niet_beschikbaar(e, "regio-mbo: gediplomeerden niet beschikbaar", onderdeel=ONDERDEEL_GEDIPLOMEERDEN)
        return None, ({}, {})


def mbo_load_eerstejaars(code_naam: dict[str, str], eigen: str) -> tuple[pd.DataFrame, aggregatie.Reeks]:
    """(de eerstejaars van alle instellingen, de reeks van de eigen instelling); leeg als de bron niet laadde."""
    try:
        instroom = mbo_instroom(duo_bronnen.load_instromende_mbo_historisch(), code_naam)
    except Exception as e:
        lading.niet_beschikbaar(e, "regio-mbo: eerstejaars niet beschikbaar", onderdeel=ONDERDEEL_EERSTEJAARS)
        instroom = mbo_instroom(None, code_naam)
    return instroom, mbo_eerstejaars(instroom, eigen)


def mbo_kern(rows: pd.DataFrame) -> dict:
    """De ingeschrevenen van één mbo-instelling per jaar en per leerweg, op het regiodashboard (#899, #902)."""
    result: dict = {}
    result["ingeschrevenen"], leeg = aggregatie.reeks(rows, "JAAR", MBO_LEERWEG_COLS)
    aggregatie.met_onderdrukt(result, "ingeschrevenen", leeg)
    per_jaar = rows.groupby("JAAR")[MBO_LEERWEG_COLS].sum(min_count=1).sort_index()
    laatste_jaar = max(result["ingeschrevenen"], default=int(per_jaar.index.max()))
    result["laatste_jaar"] = laatste_jaar
    result["leerwegen"] = {int(jaar): _mbo_leerwegen(row) for jaar, row in per_jaar.iterrows()}
    result["sectoren"] = _mbo_sectoren(per_jaar.loc[laatste_jaar])
    return result


def mbo_dipl_reeks(df_dipl: pd.DataFrame, filter_col: str, filter_val: str) -> aggregatie.Reeks:
    """({diplomajaar: gediplomeerden}, {jaar: lege cellen}) voor de rijen met filter_col == filter_val."""
    rows = df_dipl[df_dipl[filter_col].str.lower() == filter_val.lower()]
    if rows.empty:
        return {}, {}
    return aggregatie.reeks(mbo_dipl_lang(rows), "JAAR", "AANTAL")
