"""Het dashboard Arbeidsmarkt (/api/dashboard/arbeidsmarktmatch): aanbod (gediplomeerden per sector) naast vraag
(CBS-vacatures) en het ROA-perspectief."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from .. import arbeidsmarkt, sbi_koppeling, vacatures_cbs
from . import aggregatie, benchmark, duo_bronnen, lading, roa, sectoren, vacatures

_SECTOR_GEMIDDELD_JAREN = 3  # de aanbodzijde van het dashboard Arbeidsmarkt: gediplomeerden, gemiddeld over 3 jaar


def _gemiddeld_per_sector(
    df: pd.DataFrame, jaar_col: str, sector_col: str, waarde_col: str
) -> tuple[dict[str, int], list[int], dict[str, int]]:
    """Gediplomeerden per sector, gemiddeld over de laatste _SECTOR_GEMIDDELD_JAREN jaren; sectoren zonder weg.

    De noemer is het aantal jaren in `jaren`: een jaar zonder rijen voor een sector telt als 0 (#1073). Eerder deelde
    het gemiddelde alleen door de jaren waarin de sector rijen had, zodat een sector die er twee van de drie jaar was
    (HU, TAAL_EN_CULTUUR: 52 en 76) op 64 per jaar kwam in plaats van 43. Met de jaren waarover gemiddeld is: de
    arbeidsmarktmatch noemt ze bij de score (#900). Als derde de lege (onderdrukte) cellen per sector in die jaren,
    alleen sectoren met minstens één (#1342): de som telt zo'n cel niet mee, dus het gemiddelde is daar een ondergrens."""
    jaren = sorted(df[jaar_col].dropna().unique())[-_SECTOR_GEMIDDELD_JAREN:]
    recent = df[df[jaar_col].isin(jaren)]
    per_jaar = recent.groupby([sector_col, jaar_col])[waarde_col].sum().unstack(jaar_col)
    gem = per_jaar.reindex(columns=jaren).fillna(0).mean(axis=1)
    per_sector = {str(k): int(round(v)) for k, v in gem.items() if v > 0}  # noqa: RUF046 — round(numpy.float64)
    leeg = {
        str(k): n for k, n in aggregatie.alleen_leeg(aggregatie.lege_cellen(recent, sector_col, waarde_col)).items()
    }
    return per_sector, [int(j) for j in jaren], leeg


# ─── Arbeidsmarktmatch ────────────────────────────────────────────────────────


def _arbeidsmarktmatch_ho(instelling: str) -> dict | None:
    try:
        df_inges, df_dipl = duo_bronnen.load_ho_ingeschrevenen(), duo_bronnen.load_ho_gediplomeerden()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "arbeidsmarktmatch-ho: niet beschikbaar", instelling)
        return None

    inst_col = "INSTELLINGSNAAM_ACTUEEL"
    hu = df_inges[df_inges[inst_col].str.lower() == instelling.lower()]
    if hu.empty:
        return None

    ctx = benchmark.build_regio_context(instelling, "ho")
    self_code = str(hu["INSTELLINGSCODE_ACTUEEL"].iloc[0])
    provincie, herkomst = benchmark.provincie_en_herkomst(ctx, self_code, hu["PROVINCIENAAM"])

    gps: dict[str, int] = {}
    diplomajaren: list[int] = []
    leeg: dict[str, int] = {}
    hu_dipl = df_dipl[df_dipl[inst_col].str.lower() == instelling.lower()]
    if not hu_dipl.empty and "ONDERDEEL" in hu_dipl.columns:
        gps, diplomajaren, leeg = _gemiddeld_per_sector(hu_dipl, "DIPLOMAJAAR", "ONDERDEEL", "AANTAL_GEDIPLOMEERDEN")

    # Hbo of wo, uit het register zoals bij de landelijke ranking (#928): de kolom van de koppeltabel (#1225).
    soort = next((i["type"] for i in lading.get_all_instellingen() if i["naam"].lower() == instelling.lower()), None)
    uit = {
        "type": "ho",
        "niveau": sbi_koppeling.niveau_van("ho", soort),
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": lading.get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio"),
        "laatste_jaar": int(hu["STUDIEJAAR"].max()),
        "gediplomeerden_per_sector": gps,
        "diplomajaren": diplomajaren,
    }
    aggregatie.met_onderdrukt(uit, "gediplomeerden_per_sector", leeg)
    return uit


def _arbeidsmarktmatch_mbo(instelling: str) -> dict | None:
    try:
        df_mbo = duo_bronnen.load_mbo_studenten()
    except Exception as e:
        lading.hoofdbron_niet_beschikbaar(e, "arbeidsmarktmatch-mbo: niet beschikbaar", instelling)
        return None

    rows = df_mbo[df_mbo["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
    if rows.empty:
        return None

    ctx = benchmark.build_regio_context(instelling, "mbo")
    self_code = str(rows["INSTELLINGSCODE"].iloc[0])
    provincie, herkomst = benchmark.provincie_en_herkomst(ctx, self_code, rows["PROVINCIE INSTELLING"])

    # De aanbodzijde: gediplomeerden per hoofdgroep, gemiddeld over 3 jaar zoals bij het ho. Eerder stond hier TOTAAL
    # MBO uit instromende-mbo-studenten: ingeschrevenen, geen gediplomeerden (#899).
    gps: dict[str, int] = {}
    diplomajaren: list[int] = []
    leeg: dict[str, int] = {}
    try:
        df_dipl = duo_bronnen.load_mbo_gediplomeerden()
        dipl = df_dipl[df_dipl["INSTELLINGSNAAM"].str.lower() == instelling.lower()]
        if not dipl.empty:
            gps, diplomajaren, leeg = _gemiddeld_per_sector(
                sectoren.mbo_dipl_lang(dipl), "JAAR", sectoren.HOOFDGROEP, "AANTAL"
            )
    except Exception as e:
        lading.niet_beschikbaar(
            e,
            "arbeidsmarktmatch-mbo: gediplomeerden per hoofdgroep niet beschikbaar",
            onderdeel=sectoren.ONDERDEEL_GEDIPLOMEERDEN,
        )

    uit = {
        "type": "mbo",
        "niveau": "mbo",
        "provincie": provincie or "Onbekend",
        "provincie_herkomst": herkomst,
        "arbeidsmarktregio": lading.get_adres_lookup().get(self_code, {}).get("arbeidsmarktregio"),
        "laatste_jaar": int(rows["JAAR"].max()),
        "gediplomeerden_per_sector": gps,
        "diplomajaren": diplomajaren,
    }
    # De lege diplomacellen per hoofdgroep (#1342): het aanbod van zo'n hoofdgroep is een ondergrens.
    aggregatie.met_onderdrukt(uit, "gediplomeerden_per_sector", leeg)
    return uit


@lading.dashboardlading
def load_dashboard_arbeidsmarktmatch(instelling: str) -> dict:
    instelling = lading.resolve_alias(instelling)
    result: dict = {"instelling": instelling, "gevonden": False}

    detect = lading.poging(_arbeidsmarktmatch_ho, instelling) or _arbeidsmarktmatch_mbo(instelling)
    if not detect:
        return result

    diplomajaren = detect.pop("diplomajaren", [])
    result["gevonden"] = True
    result.update(detect)
    onderwijs_type = detect["type"]
    provincie = detect["provincie"]
    sectoren_tuple = tuple(sorted(detect["gediplomeerden_per_sector"].keys()))

    # De vacatures van CBS 83599NED per bedrijfstak, gemiddeld over de laatste vier kwartalen, en via de koppeltabel per
    # sector (#1225); een bedrijfstak bij meer sectoren telt naar rato, zodat de som het totaal blijft.
    niveau = detect.get("niveau") or sbi_koppeling.niveau_van(onderwijs_type)
    stand = vacatures.vacatures_stand(provincie) if provincie else None
    gemiddeld = {s.code: s.gemiddelde.vacatures for s in stand.secties} if stand else {}
    per_sector = sbi_koppeling.vacatures_per_sector(gemiddeld, niveau)
    secties = sbi_koppeling.secties_per_sector(niveau)
    result["sector_sbi_mapping"] = {s: secties.get(s, []) for s in sectoren_tuple}
    gekoppeld = {c for lijst in result["sector_sbi_mapping"].values() for c in lijst}
    result["vacatures_per_bedrijfstak"] = {
        s.label: s.gemiddelde.vacatures
        for s in sorted(stand.secties if stand else (), key=lambda s: -(s.gemiddelde.vacatures or 0))
        if s.code in gekoppeld and s.gemiddelde.vacatures is not None
    }
    result["vacatures_per_sector"] = {s: per_sector[s] for s in sectoren_tuple if s in per_sector}

    # roa_per_niveau
    roa_raw = roa.roa_schoolverlaters(onderwijs_type)
    result["roa_per_niveau"] = {
        niveau: {
            "werkloosheid": data.get("werkloosheid"),
            "vast_dienstverband": data.get("vast dienstverband"),
            "buiten_vakrichting": data.get("buiten de vakrichting"),
        }
        for niveau, data in roa_raw.items()
    }

    result["roa_per_sector"] = roa.roa_per_sector(onderwijs_type, detect.get("arbeidsmarktregio"), provincie)
    result["gedeelde_bedrijfstakken"] = _gedeelde_bedrijfstakken(sectoren_tuple, niveau, stand)
    result["aanbod_vraag_duiding"] = _aanbod_vraag_duiding(stand, diplomajaren)
    return result


def _aanbod_vraag_duiding(stand: vacatures_cbs.Provinciestand | None, diplomajaren: list[int]) -> dict:
    """Waar de grafiek "Gediplomeerden en vacatures per sector" op rust (#900, #1225, #1541): feiten, geen oordeel.

    - `vacatures`: de bron van de vacatures (CBS 83599NED, titel, link, licentie) en de kwartalen van het gemiddelde,
      met of CBS één ervan voorlopig noemt; zonder CBS-lading alleen de bron.
    - `peildatum_ouderdom_maanden` en `verouderd`: hoe oud het laatste kwartaal van het gemiddelde is, met de grens van
      `arbeidsmarkt.ouderdom` (#1219); None en False zonder CBS.
    - `diplomajaren`: de jaren waarover de gediplomeerden gemiddeld zijn (DUO).
    - `koppeltabel`: herkomst en datum van de koppeling van bedrijfstakken aan sectoren (data/sbi_onderwijssector.csv).

    Tot #1541 heette dit `match_duiding` en droeg het ook de drempel van een eigen label per sector (schaarste,
    evenwicht, overaanbod); het dashboard toont nu het oordeel van ROA per opleidingssector (`roa_per_sector`).
    """
    perioden = stand.gemiddeld_over if stand else ()
    return {
        "vacatures": {
            "bron": "CBS",
            "dataset": vacatures_cbs.DATASET,
            "titel": vacatures_cbs.TITEL,
            "url": vacatures_cbs.STATLINE_URL,
            "licentie": vacatures_cbs.LICENTIE,
            "periode": vacatures_cbs.periodetekst(perioden) or None,
            "perioden": [p.titel for p in perioden],
            "kwartalen": vacatures_cbs.GEMIDDELD_OVER,
            "voorlopig": any(p.voorlopig for p in perioden),
        },
        **arbeidsmarkt.ouderdom(vacatures_cbs.kwartaal_einde(perioden[-1].code) if perioden else None),
        "diplomajaren": diplomajaren,
        "koppeltabel": {"herkomst": sbi_koppeling.HERKOMST, "bijgewerkt": sbi_koppeling.BIJGEWERKT},
    }


def _gedeelde_bedrijfstakken(
    sectoren: Iterable[str], niveau: str, stand: vacatures_cbs.Provinciestand | None
) -> dict[str, list[dict]]:
    """Per sector van de instelling de bedrijfstakken die hij met andere sectoren deelt (#455, #1541): `sectie` en
    `bedrijfstak` ("G Handel", de naam van CBS als die laadde), `aantal_sectoren` (de sectie telt voor 1 / dat aantal
    mee in `vacatures_per_sector`) en `gedeeld_met` (de andere sectoren van de koppeltabel op dit niveau). Alleen
    sectoren met een gedeelde bedrijfstak staan erin; de waardentabel van de grafiek noemt zo het deel."""
    namen = {s.code: s.label for s in stand.secties} if stand else {}
    uit: dict[str, list[dict]] = {}
    for rij in sbi_koppeling.koppeltabel():
        delers = rij.sectoren[niveau]
        if len(delers) < 2:
            continue
        for sector in sectoren:
            if sector in delers:
                uit.setdefault(sector, []).append(
                    {
                        "sectie": rij.sectie,
                        "bedrijfstak": namen.get(rij.sectie) or f"{rij.sectie} {rij.naam}",
                        "aantal_sectoren": len(delers),
                        "gedeeld_met": [s for s in delers if s != sector],
                    }
                )
    return uit
