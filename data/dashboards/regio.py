"""Het dashboard Mijn instelling (/api/dashboard/regio): kerncijfers, benchmark, kaart en arbeidsmarkt van één
instelling."""

from __future__ import annotations

import pandas as pd

from . import aggregatie, benchmark, duo_bronnen, kaart, lading, roa, sectoren, vacatures


def _load_dashboard_regio_ho(instelling: str) -> dict | None:
    try:
        df_inges, df_ej, df_dipl = duo_bronnen.load_ho_full()
        df_geslacht = duo_bronnen.load_ho_geslacht()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "regio-ho: data laden mislukt", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    code_col = "INSTELLINGSCODE_ACTUEEL"

    hu_inges = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    if hu_inges.empty:
        return None

    ctx = benchmark.build_regio_context(instelling, "ho")
    _self_code_ho = str(hu_inges[code_col].iloc[0])
    provincie, herkomst = benchmark.provincie_en_herkomst(ctx, _self_code_ho, hu_inges["PROVINCIENAAM"])
    _self_amr = lading.get_adres_lookup().get(_self_code_ho, {}).get("arbeidsmarktregio")

    result: dict = {"type": "ho"}
    result["provincie"] = provincie or "Onbekend"
    result["provincie_herkomst"] = herkomst
    result["arbeidsmarktregio"] = _self_amr

    hu_ej = df_ej[df_ej[inst_col].str.lower() == instelling.lower()]
    hu_dipl = df_dipl[df_dipl[inst_col].str.lower() == instelling.lower()]
    hu_geslacht = df_geslacht[df_geslacht[inst_col].str.lower() == instelling.lower()]
    result.update(sectoren.ho_kern(hu_inges, hu_ej, hu_dipl))
    result["bestandskeuze"] = duo_bronnen.ho_bestandskeuze(
        {"ingeschrevenen": hu_inges, "eerstejaars": hu_ej, "gediplomeerden": hu_dipl}
    )
    laatste_geslacht = hu_geslacht[hu_geslacht["STUDIEJAAR"] == result["laatste_jaar"]]

    # De verdeling naar geslacht staat alleen in het geslacht-bestand; het totaal komt uit de bestandskeuze (#1238).
    result["geslacht"] = sectoren.geslacht(laatste_geslacht)
    result["geslacht_trend"] = {int(jaar): sectoren.geslacht(grp) for jaar, grp in hu_geslacht.groupby("STUDIEJAAR")}
    result["geslacht_per_sector"] = {
        str(onderdeel): sectoren.geslacht(grp) for onderdeel, grp in laatste_geslacht.groupby("ONDERDEEL")
    }
    # Sector trend: per onderdeel per studiejaar (stacked area frontend). Een jaar zonder waarde blijft een gat.
    result["sectoren_trend"], leeg = aggregatie.genest(hu_inges, "ONDERDEEL", "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    aggregatie.met_onderdrukt(result, "sectoren_trend", leeg)

    if ctx:
        result["benchmark"] = benchmark.ho_regio_benchmark(
            ctx, df_inges, df_ej, df_dipl, code_col, inst_col, result["ingeschrevenen"], sectoren.eigen_leeg(result)
        )
        result["kaart_figure_json"] = kaart.build_kaart_figure(ctx, instelling)

    result["arbeidsmarkt_roa"] = roa.roa_schoolverlaters("ho")
    result["arbeidsmarkt_prognose"] = roa.roa_prognose("ho")
    result["vacatureaanbod"] = vacatures.vacatureaanbod(provincie) if provincie else {}
    return result


def _load_dashboard_regio_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = duo_bronnen.load_mbo_studenten()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "regio-mbo: data laden mislukt", instelling)
        return None

    inst_col = "INSTELLINGSNAAM"
    code_col = "INSTELLINGSCODE"
    rows = df_mbo[df_mbo[inst_col].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    ctx = benchmark.build_regio_context(instelling, "mbo")
    self_code = str(rows[code_col].iloc[0])
    provincie, herkomst = benchmark.provincie_en_herkomst(ctx, self_code, rows["PROVINCIE INSTELLING"])
    self_amr = lading.get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio")

    result: dict = {
        "type": "mbo",
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": self_amr,
    }

    result.update(sectoren.mbo_kern(rows))

    per_hoofdgroep, leeg = sectoren.mbo_ingeschrevenen_per_hoofdgroep(instelling)
    if per_hoofdgroep:
        result["ingeschrevenen_per_hoofdgroep"] = per_hoofdgroep
        result["ingeschrevenen_per_hoofdgroep_jaar"] = (
            duo_bronnen.INSTROMENDE_MBO_HOOFDGROEP_JAAR
        )  # niet in het bestand (#934)
        aggregatie.met_onderdrukt(result, "ingeschrevenen_per_hoofdgroep", leeg)

    df_dipl_mbo, (dipl, leeg_dipl) = sectoren.mbo_load_gediplomeerden(inst_col, instelling)
    if dipl:
        result["gediplomeerden"] = dipl
        aggregatie.met_onderdrukt(result, "gediplomeerden", leeg_dipl)

    code_naam = sectoren.mbo_code_naam(df_mbo)
    eigen = str(rows[inst_col].iloc[0])
    instroom, (eerstejaars, leeg_ej) = sectoren.mbo_load_eerstejaars(code_naam, eigen)
    if eerstejaars:
        result["eerstejaars"] = eerstejaars
        aggregatie.met_onderdrukt(result, "eerstejaars", leeg_ej)

    if ctx:
        result["benchmark"] = benchmark.mbo_regio_benchmark(
            ctx, df_mbo, instroom, df_dipl_mbo, code_naam, eigen, result["ingeschrevenen"], sectoren.eigen_leeg(result)
        )
        result["kaart_figure_json"] = kaart.build_kaart_figure(ctx, instelling)

    result["arbeidsmarkt_roa"] = roa.roa_schoolverlaters("mbo")
    result["arbeidsmarkt_prognose"] = roa.roa_prognose("mbo")
    result["vacatureaanbod"] = vacatures.vacatureaanbod(provincie) if provincie else {}
    return result


def _beschikbare_instellingen(instelling: str, df_ho: pd.DataFrame, df_mbo: pd.DataFrame) -> list[str]:
    """De suggesties bij een onbekende instelling: de ho- en mbo-namen uit de bestanden die op de naam lijken."""
    return lading.tikfout_suggesties(
        instelling, (*df_ho["INSTELLINGSNAAM_ACTUEEL"].dropna(), *df_mbo["INSTELLINGSNAAM"].dropna())
    )


@lading.dashboardlading
def load_dashboard_regio(instelling: str) -> dict:
    instelling = lading.resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}

    ho = lading.poging(_load_dashboard_regio_ho, instelling)
    if ho:
        result["gevonden"] = True
        result.update(ho)
        return result

    mbo = _load_dashboard_regio_mbo(instelling)
    if mbo:
        result["gevonden"] = True
        result.update(mbo)
        return result

    try:
        df_ho = duo_bronnen.load_ho_ingeschrevenen()
        result["beschikbare_instellingen"] = _beschikbare_instellingen(
            instelling, df_ho, duo_bronnen.load_mbo_studenten()
        )
        if not result["beschikbare_instellingen"]:
            result["geen_suggesties"] = lading.GEEN_SUGGESTIES
    except Exception as e:
        lading.niet_beschikbaar(e, "load_dashboard_regio: beschikbare instellingen niet laden")

    return result
