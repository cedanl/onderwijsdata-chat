"""Het landelijke dashboard (/api/dashboard/nationaal): het marktaandeel van een instelling naast haar type."""

from __future__ import annotations

import pandas as pd

from . import aggregatie, benchmark, duo_bronnen, lading, sectoren

_SOORT = "SOORT"  # het type van de instelling op een rij (hbo, wo of mbo), voor de landelijke ranking per type (#928)


# ─── Nationaal Marktaandeel ───────────────────────────────────────────────────


# Landelijke cijfers (#903). Het landelijke dashboard rangschikt instellingen en rekent aandelen per sector, dus het
# telt het DUO-bestand per instelling op. De chat geeft een landelijk aantal uit een vaste CBS-maat (tools/maten.py,
# #805): een andere telling. Het dashboard neemt die maat niet over (CBS kent geen instellingen en niet dezelfde
# sectoren), maar zegt welke som het is en welke maat de chat gebruikt; tests/test_dashboard_cijfers.py legt de namen
# vast tegen tools/maten.py.
_LANDELIJK = {
    "ho": {
        "dataset": "p01hoinges",
        "chat_maat": "deelnemers_ho_landelijk",
        "chat_dataset": "85423NED",
        "naam": "de DUO-aantallen ingeschrevenen per instelling",
        "chat_naam": "de CBS-cijfers over het hoger onderwijs",
    },
    "mbo": {
        "dataset": "mbo-studenten-per-instelling",
        "chat_maat": "mbo_studenten_landelijk",
        "chat_dataset": "85354NED",
        "naam": "de DUO-aantallen mbo-studenten per instelling",
        "chat_naam": "de CBS-cijfers over mbo-studenten",
    },
}


def _landelijk_definitie(sector: str, soort: str) -> dict[str, str]:
    """Wat "landelijk" in dit dashboard telt, en waarom de chat een ander getal kan geven. De som loopt over de
    instellingen van `soort`, het type van de eigen instelling (#950). De teksten noemen de bronnen in gewone
    woorden, zonder dataset-ID (#1134); `dataset` en `chat_dataset` blijven als velden voor wie ze zoekt."""
    bron = _LANDELIJK[sector]
    return {
        "maat": "duo_som_per_instelling",
        **bron,
        "definitie": (
            f"de som van {bron['naam']} over alle {benchmark.SOORTNAAM[soort][1]}; onderdrukte cellen tellen niet mee, "
            "dus een totaal kan een ondergrens zijn"
        ),
        "verschil_met_chat": (
            f"De chat geeft het landelijke aantal uit {bron['chat_naam']}. "
            "Dat is een andere telling, dus het getal in de chat kan van deze som afwijken."
        ),
    }


def _nationaal_cijfers(
    df: pd.DataFrame, eigen: pd.DataFrame, kol: dict[str, str], laatste_jaar: int, soort: str
) -> dict:
    """Landelijke sectortotalen, eigen sectoren, ranking en positie per sector: één berekening voor ho en mbo.

    `kol` noemt de kolommen: instelling, sector, jaar, waarde en soort (hbo, wo of mbo). Sectortotalen, ranking en
    posities lopen alleen over de instellingen van `soort`, het type van de eigen instelling: een universiteit staat
    naast universiteiten (#928), en haar marktaandeel is haar aandeel in alle wo-studenten van de sector (#950).
    `populatie` noemt dat type en het aantal in de ranking, `positie_populatie` per sector het aantal instellingen van
    dat type met ingeschrevenen in die sector.

    Een som over lege cellen is een ondergrens en staat in `onderdrukt`; een positie waarin een onderdrukte cel
    meetelt, staat er ook in, want die kan verschuiven (#902). Een sector waarin de instelling in het laatste jaar geen
    waarde heeft, krijgt geen positie en staat in `positie_weggelaten`.
    """
    inst_col, sector_col, jaar_col, waarde_col = kol["instelling"], kol["sector"], kol["jaar"], kol["waarde"]
    uit: dict = {}
    van_soort = df[df[kol["soort"]] == soort]
    for sleutel, bron in (("sectoren_landelijk", van_soort), ("eigen_sectoren", eigen)):
        uit[sleutel], leeg = aggregatie.genest(bron, sector_col, jaar_col, waarde_col)
        aggregatie.met_onderdrukt(uit, sleutel, leeg)

    laatste = van_soort[van_soort[jaar_col] == laatste_jaar]
    per_inst = aggregatie.som(laatste, inst_col, waarde_col).dropna().sort_values(ascending=False, kind="stable")
    leeg_inst = aggregatie.lege_cellen(laatste, inst_col, waarde_col)
    uit["alle_instellingen"] = [
        {"naam": str(naam), "ingeschrevenen": int(aant), "type": soort}
        | ({"onderdrukt": int(leeg_inst[naam])} if leeg_inst.get(naam) else {})
        for naam, aant in per_inst.items()
    ]
    uit["populatie"] = {"soort": soort, "n": len(uit["alle_instellingen"])}

    eigen_naam = eigen[inst_col].iloc[0]
    positie: dict[str, int] = {}
    van: dict[str, int] = {}  # per sector: hoeveel instellingen van dat type er ingeschrevenen hebben
    onzeker: dict[str, int] = {}
    weggelaten: list[str] = []
    for sector in eigen[sector_col].drop_duplicates():  # ook een sector met alleen lege cellen
        in_sector = laatste[laatste[sector_col] == sector]
        sommen = aggregatie.som(in_sector, inst_col, waarde_col).dropna()
        eigen_waarde = sommen.get(eigen_naam)
        if eigen_waarde is None or eigen_waarde <= 0:
            weggelaten.append(str(sector))
            continue
        positie[sector] = 1 + int((sommen > eigen_waarde).sum())
        van[sector] = int((sommen > 0).sum())
        if n := int(aggregatie.lege_cellen(in_sector, inst_col, waarde_col).sum()):
            onzeker[sector] = n
    uit["eigen_positie"] = positie
    uit["positie_populatie"] = van
    uit["positie_weggelaten"] = weggelaten
    aggregatie.met_onderdrukt(uit, "eigen_positie", onzeker)
    return uit


def _nationaal_ho(instelling: str, result: dict) -> dict | None:
    try:
        df_inges = duo_bronnen.load_ho_ingeschrevenen()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "nationaal-ho: ranking niet beschikbaar", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    hu = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    # Het type van een instelling komt uit het register, zoals bij de regiovergelijking (#926, #928). Niet uit de
    # resource: een hogeschool met een paar wo-studenten (HvA, Hanze, BUas) staat ook in de wo-resource.
    soorten = {i["naam"].lower(): i["type"] for i in lading.get_all_instellingen()}
    soort = soorten.get(instelling.lower())
    if hu.empty or soort not in sectoren.ONDERWIJSTYPEN["ho"]:
        return None

    result["gevonden"] = True
    result["type"] = "ho"
    laatste_jaar = int(hu["STUDIEJAAR"].max())
    result["laatste_jaar"] = laatste_jaar
    result["landelijk"] = _landelijk_definitie("ho", soort)

    kol = {
        "instelling": inst_col,
        "sector": "ONDERDEEL",
        "jaar": "STUDIEJAAR",
        "waarde": "AANTAL_INGESCHREVENEN",
        "soort": _SOORT,
    }
    df = df_inges.assign(**{_SOORT: df_inges[inst_col].str.lower().map(soorten)})
    result.update(_nationaal_cijfers(df, hu, kol, laatste_jaar, soort))
    return result


def _mbo_per_leerweg(df: pd.DataFrame) -> pd.DataFrame:
    """mbo-studenten-per-instelling met de leerwegen als rijen (LEERWEG, AANTAL), zoals de ONDERDEEL-rijen van het ho.
    De leerweg heet zoals op Mijn instelling (BOL voltijd, Extraneus), niet naar de kolom (BOLVT, EX; #951)."""
    naam = {kolom: leerweg for leerweg, kolom in sectoren.MBO_LEERWEGEN.items()}
    lang = df.melt(
        id_vars=["JAAR", "INSTELLINGSNAAM"],
        value_vars=sectoren.MBO_LEERWEG_COLS,
        var_name="LEERWEG",
        value_name="AANTAL",
    )
    return lang.assign(LEERWEG=lang["LEERWEG"].map(naam), **{_SOORT: "mbo"})


def _nationaal_mbo(instelling: str, result: dict) -> dict | None:
    try:
        df_mbo = duo_bronnen.load_mbo_studenten()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "nationaal-mbo: ranking niet beschikbaar", instelling)
        return None

    inst_col_mbo = "INSTELLINGSNAAM"
    rows = df_mbo[df_mbo[inst_col_mbo].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    result["gevonden"] = True
    result["type"] = "mbo"
    laatste_jaar = int(df_mbo["JAAR"].max())
    result["laatste_jaar"] = laatste_jaar
    result["landelijk"] = _landelijk_definitie("mbo", "mbo")

    kol = {"instelling": inst_col_mbo, "sector": "LEERWEG", "jaar": "JAAR", "waarde": "AANTAL", "soort": _SOORT}
    result.update(_nationaal_cijfers(_mbo_per_leerweg(df_mbo), _mbo_per_leerweg(rows), kol, laatste_jaar, "mbo"))
    return result


@lading.dashboardlading
def load_dashboard_nationaal(instelling: str) -> dict:
    instelling = lading.resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}
    return lading.poging(_nationaal_ho, instelling, result) or _nationaal_mbo(instelling, result) or result
