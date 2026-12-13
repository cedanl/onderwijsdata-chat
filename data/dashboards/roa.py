"""De ROA-cijfers van de dashboards: schoolverlaters, prognose en het perspectief per sector."""

from __future__ import annotations

from .. import arbeidsmarkt
from . import lading

_ONDERDEEL_ROA_SCHOOLVERLATERS = lading.Onderdeel("Arbeidsmarktpositie schoolverlaters (ROA)", "ROA")
_ONDERDEEL_ROA_PROGNOSE = lading.Onderdeel("Arbeidsmarktprognose (ROA)", "ROA")
_ONDERDEEL_ROA_PER_SECTOR = lading.Onderdeel("Arbeidsmarktperspectief per sector (ROA)", "ROA")


# Zonder eigen cache: de ROA-tabel zelf staat in arbeidsmarkt._roa (met TTL), dit filtert er alleen uit. Met
# functools.cache bleef de `{}` na één storing voorgoed staan (#901).
def roa_prognose(onderwijs_type: str) -> dict:
    """ROA arbeidsmarktprognoses tot 2030 per opleidingsniveau, landelijk: per onderwerp de typering ("matig") of, als
    ROA geen typering geeft, het aantal. De baanopeningen en de instroom van schoolverlaters zijn aantallen; tot #951
    las het dashboard alleen typeringen en stonden die twee overal als "—"."""
    try:
        waarden = arbeidsmarkt.roa_prognose(arbeidsmarkt.ROA_NIVEAUS[onderwijs_type])
    except Exception as e:
        lading.niet_beschikbaar(
            e, "roa: prognose %s niet beschikbaar", onderwijs_type, onderdeel=_ONDERDEEL_ROA_PROGNOSE
        )
        return {}
    uit = {
        n: {
            o: w["typering"] if "typering" in w else w["aantal"]
            for o, w in ow.items()
            if "typering" in w or "aantal" in w
        }
        for n, ow in waarden.items()
    }
    return {n: ow for n, ow in uit.items() if ow}


def roa_schoolverlaters(onderwijs_type: str) -> dict:
    """ROA-schoolverlatersinformatie (het SIS-jaar van het geladen bestand) per opleidingsniveau, in hele procenten,
    landelijk. Een bestand zonder SIS-thema is een fout (RoaThemaOnbekend) en staat in niet_beschikbaar (#1091)."""
    try:
        waarden = arbeidsmarkt.roa_schoolverlaters(arbeidsmarkt.ROA_NIVEAUS[onderwijs_type])
    except Exception as e:
        lading.niet_beschikbaar(
            e, "roa: schoolverlaters %s niet beschikbaar", onderwijs_type, onderdeel=_ONDERDEEL_ROA_SCHOOLVERLATERS
        )
        return {}
    uit = {n: {o: round(w["perc"]) for o, w in ow.items() if "perc" in w} for n, ow in waarden.items()}
    return {n: ow for n, ow in uit.items() if ow}


_ROA_ITA = arbeidsmarkt.ROA_PROGNOSE_INDICATOREN[0]  # "ITA toekomstige arbeidsmarktsituatie in 2030"
# DUO schrijft de Friese provincie als Fryslân, ROA als Friesland.
_ROA_PROVINCIENAMEN = {"fryslân": "Friesland", "fryslan": "Friesland"}


def _ita_typeringen(categorieen: dict[str, str], regio: str) -> dict[str, str]:
    """De ITA-typering 2030 van ROA per categorie in één regio; een categorie zonder typering staat er niet in."""
    waarden = arbeidsmarkt.roa_prognose(categorieen, regio)
    return {naam: t for naam, ow in waarden.items() if (t := ow.get(_ROA_ITA, {}).get("typering"))}


def roa_per_sector(onderwijs_type: str, arbeidsmarktregio: str | None, provincie: str | None) -> dict | None:
    """Het oordeel van ROA per opleidingssector (#1541): de ITA-typering 2030 ("goed", "matig") van elke sector en
    subsector op de niveaus van de instelling (mbo: Mbo2-4; ho: bachelor en master), in de regio en landelijk.

    Het dashboard leidt zelf geen oordeel af. De regio is de arbeidsmarktregio van de instelling; heeft ROA daar geen
    typering per sector, dan de provincie, en anders alleen Nederland. `terugval` zegt welke ("provincie",
    "landelijk"; None zonder terugval). Een rij zonder typering in de regio staat er niet: zo vallen de niveaus weg
    waarvoor ROA geen cijfers per sector en regio geeft. None als ROA niet laadde (dan in `niet_beschikbaar`).
    """
    try:
        indeling = {n: arbeidsmarkt.roa_sectorindeling(n) for n in arbeidsmarkt.ROA_NIVEAUS[onderwijs_type]}
        categorieen: dict[str, str] = {}
        for secties in indeling.values():
            for sector, subsectoren in secties:
                categorieen[sector] = "sector"
                categorieen.update(dict.fromkeys(subsectoren, "subsector"))
        landelijk = _ita_typeringen(categorieen, arbeidsmarkt.ROA_LANDELIJK)
        regio, regionaal, terugval = arbeidsmarkt.ROA_LANDELIJK, landelijk, "landelijk"
        prov = _ROA_PROVINCIENAMEN.get((provincie or "").lower(), provincie)
        kandidaten = (
            (arbeidsmarktregio, None),
            (f"provincie {prov}" if prov and prov != "Onbekend" else None, "provincie"),
        )
        for naam, soort in kandidaten:
            gevonden = arbeidsmarkt.roa_regio(naam) if naam else None
            if (
                gevonden
                and gevonden != arbeidsmarkt.ROA_LANDELIJK
                and (typeringen := _ita_typeringen(categorieen, gevonden))
            ):
                regio, regionaal, terugval = gevonden, typeringen, soort
                break
        editie = arbeidsmarkt.roa_editie()
    except Exception as e:
        lading.niet_beschikbaar(e, "roa: prognose per sector niet beschikbaar", onderdeel=_ONDERDEEL_ROA_PER_SECTOR)
        return None
    rijen = [
        {
            "niveau": niveau,
            "laag": laag,
            "naam": naam,
            "sector": sector if laag == "subsector" else None,
            "typering_regio": regionaal[naam],
            "typering_nederland": landelijk.get(naam),
        }
        for niveau, secties in indeling.items()
        for sector, subsectoren in secties
        for naam, laag in ((sector, "sector"), *((s, "subsector") for s in subsectoren))
        if naam in regionaal
    ]
    return {
        "bron": "ROA",
        "editie": editie,
        "regio": regio,
        "regiotype": arbeidsmarkt.roa_regiotype(regio),
        "arbeidsmarktregio": arbeidsmarktregio,
        "terugval": terugval,
        "rijen": rijen,
    }
