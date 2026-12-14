"""Herkomst van de eerstejaars van een mbo- of ho-opleiding (leerlingen- en studentenstromen van DUO).

De bron en de parser staan in `onderwijsbronnen.duo.herkomst`: per jaar en bestemming (mbo of ho) één CSV, met per
bestemming (instelling, gemeente, opleiding) de herkomst (onderwijssoort, instelling, gemeente) en het aantal. Hier
staat het beleid: welke bestemming (het bestand), welke instelling en opleiding, welke herkomstgroep, en de sommen die
de code maakt zodat het model niets optelt.

- **Welk bestand.** `bestemming` (mbo of ho; hbo en wo zijn ho) of anders de sector van de instelling uit het register
  kiest het bestand. Eén jaar per aanroep, standaard het nieuwste (voorlopig).
- **Niet onderscheiden.** Een instelling die DUO niet noemt (XXXX) blijft "niet onderscheiden", met het aantal dat DUO
  geeft; de aantallen per instelling naast zulke rijen heten een ondergrens, net als het totaal van een instelling
  wanneer DUO bij dezelfde opleiding ook bestemmingen niet onderscheidt.
- **Vo.** Het pakket geeft een herkomst uit het vo zonder school; hier telt ze alleen mee per onderwijssoort en groep,
  met een noot. Er is dus geen vo-poort nodig: een vo-schoolnaam bestaat in deze data niet (AC3 van #1677).

Licentie: op de open onderwijsdata van DUO rust een CC0-verklaring (`tools.beschikbaarheid.herkomst`).
"""

from __future__ import annotations

import json
import re
from typing import Any

from onderwijsbronnen.duo import herkomst as hk

from core import actualiteit, brongebruik
from core.config import TOOL_RESULT_MAX_CHARS
from data import instellingen

from . import beschikbaarheid, fouten
from .buiten_de_bron import ALLEEN_AANBIEDEN

BRONNAAM = "DUO"
BRONTITEL = hk.TITEL
# Het ID in het bron:id-contract en in de catalogus (`duo:herkomst-studenten`, een record buiten CKAN).
CATALOGUS_ID = "herkomst-studenten"
DATASET = f"duo:{CATALOGUS_ID}"
LICENTIE = beschikbaarheid.DUO_LICENTIE
# Zoveel herkomstinstellingen en opleidingen hooguit; de sommen gaan over de hele selectie.
MAX_INSTELLINGEN = 40
MAX_OPLEIDINGEN = 15

_BESTEMMING = {"mbo": hk.MBO, "ho": hk.HO, "hbo": hk.HO, "wo": hk.HO}
_SECTOR = {"mbo": hk.MBO, "hbo": hk.HO, "wo": hk.HO}
_GROEP = {"mbo": hk.MBO, "ho": hk.HO, "hbo": hk.HO, "wo": hk.HO, "vo": hk.VO, "overig": hk.OVERIG}

TELLING = {
    hk.MBO: (
        "Eerstejaars mbo: studenten die op 1 oktober van het jaar voor het eerst een hoofdinschrijving in het mbo hebben, "
        "naar hun herkomst (onderwijs of diploma een jaar eerder). Personen, geen inschrijvingen; alleen eerstejaars."
    ),
    hk.HO: (
        "Eerstejaars ho: studenten die op 1 oktober van het jaar voor het eerst een hoofdinschrijving in het ho hebben, in "
        "een bachelor of associate degree, naar hun herkomst (onderwijs of diploma een jaar eerder). Personen, geen "
        "inschrijvingen; alleen eerstejaars."
    ),
}

# De metadata van de bron (M1): bron-URL en bestandsnamen, licentie, peildatum en verversing, scope, onderdrukking en
# de definitie van elke grootheid. De data zelf noemt het bestand dat ze las (`bron.bestanden` in de uitkomst).
METADATA: dict[str, Any] = {
    "bron": f"{BRONNAAM}, {BRONTITEL}",
    "url": hk.INDEX,
    "bestandsnamen": dict(hk.BESTANDSNAMEN),
    "licentie": LICENTIE,
    "peildatum": "1 oktober van elk jaar (2021-2025)",
    "publicatiedatum": f"26-03-2026 (de jaren 2024 en 2025; 2021-2023 op 27-06-2025); voorlopig: {hk.BEKEND_VOORLOPIG[0]}",
    "verversing": hk.VERVERSING,
    "jaren": list(hk.BEKENDE_JAREN),
    "scope": "mbo, hbo en wo (de bestemming); herkomst uit het vo alleen per onderwijssoort, zonder school",
    "onderdrukking": hk.ONDERDRUKKINGSREGEL,
    "vo": hk.VO_REGEL,
    "definities": dict(hk.DEFINITIES),
}

NIET_BESCHIKBAAR = (
    "De herkomst van de eerstejaars van DUO is in deze omgeving nog niet beschikbaar: de licentie is nog niet "
    "bevestigd. Noem geen cijfers en schat er geen."
)
_NOOT = (
    "Noem in het antwoord de bron (DUO, herkomst mbo- en ho-studenten), het jaar met peildatum 1 oktober en dat het "
    "eerstejaars zijn (personen, eerste hoofdinschrijving in de sector), naar hun herkomst een jaar eerder. Neem de "
    "getallen letterlijk over en reken niets zelf: de sommen staan in `totaal`, `per_herkomstgroep`, "
    "`per_herkomstsoort` en `herkomstinstellingen`."
)
_NOOT_VOORLOPIG = "Het jaar {jaar} is voorlopig (DUO noemt het zo): zeg dat bij elk getal uit dat jaar."
_NOOT_NIET_ONDERSCHEIDEN = (
    "Een instelling 'niet onderscheiden' heeft DUO beveiligd (stromenregel): noem haar zo, gok nooit welke instelling "
    "het is, en noem een aantal met `ondergrens` een ondergrens ('minstens')."
)
_NOOT_VO = (
    "Herkomst uit het vo staat alleen als som per onderwijssoort, zonder vo-school: vo-scholen bij naam vallen buiten "
    "de scope (mbo, hbo, wo). Noem geen vo-school en zeg dat ze zijn weggelaten als de gebruiker ernaar vraagt."
)
_NOOT_BESTEMMING = (
    "DUO onderscheidt bij deze opleiding(en) ook {n} bestemmingsrij(en) niet (instelling XXXX): een deel daarvan kan bij "
    "deze instelling horen, dus het totaal is een ondergrens."
)
_NOOT_WEGGELATEN = (
    "Niet alle herkomstinstellingen passen: hier staan de grootste (`weggelaten_instellingen`); de sommen gaan wel over "
    "alle. Noem geen cijfer van een instelling die hier niet staat."
)
_NOOT_OPLEIDINGEN = "De selectie telt {n} opleidingen samen (`opleidingen`): noem ze, of vraag de gebruiker welke."


@actualiteit.Lading
def _bron(bestemming: str, jaar: int | None) -> hk.Herkomst:
    """Eén jaar van één bestemming (7-9 MB CSV), een dag bewaard. Meldt het bestand bij het brongebruik."""
    data = hk.laad(bestemming, jaar)
    brongebruik.meld(
        {
            "bron": BRONNAAM,
            "dataset": CATALOGUS_ID,
            "editie": f"{bestemming} {data.jaar}",
            "peildatum": data.bestand.peildatum,
            "versie": data.bestand.publicatiedatum,
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return data


# Woorden in een zoekterm die niets over de opleiding zelf zeggen ("hbo-bachelor Verpleegkunde").
_LOS = frozenset(
    {"b", "ad", "bachelor", "associate", "degree", "hbo", "wo", "mbo", "opleiding", "tot", "de", "het", "van"}
)


def _woorden(tekst: str) -> list[str]:
    return re.findall(r"[a-z0-9à-ÿ]+", tekst.casefold())


def _woord_past(woord: str, naam: list[str]) -> bool:
    if len(woord) <= 4:
        return woord in naam
    stam = woord[: max(4, len(woord) - 2)]
    return any(n.startswith(stam) for n in naam)


def past_bij(opleiding: str, zoek: str) -> bool:
    """Past de naam van een opleiding bij de zoekterm? Elk woord van de zoekterm (zonder 'hbo', 'bachelor' en dergelijke)
    moet het begin zijn van een woord in de naam, op de laatste twee letters na ('verpleegkunde' past bij
    'Verpleegkundige'); een woord van hooguit vier letters moet er helemaal staan."""
    woorden = [w for w in _woorden(zoek) if w not in _LOS]
    naam = _woorden(opleiding)
    return bool(woorden) and all(_woord_past(w, naam) for w in woorden)


def _instelling(r: hk.Instelling) -> str:
    return r.label or r.code or "onbekend"


def _som(rijen: list[hk.Rij]) -> dict:
    return {"aantal": sum(r.aantal for r in rijen), "rijen": sum(r.bronrijen for r in rijen)}


def _bronblok(data: hk.Herkomst) -> dict:
    b = data.bestand
    uit: dict = {
        "naam": f"{BRONNAAM}, {BRONTITEL}",
        "url": hk.INDEX,
        "editie": f"{b.jaar} (voorlopig)" if b.voorlopig else str(b.jaar),
        "peildatum": b.peildatum,
        "versie": b.publicatiedatum,
        "licentie": LICENTIE,
        "bestanden": [
            {
                "jaar": b.jaar,
                "bestand": b.naam,
                "peildatum": hk.datum(b.peildatum),
                "publicatiedatum": hk.datum(b.publicatiedatum),
            }
        ],
    }
    if b.voorlopig:
        uit["voorlopig"] = [b.jaar]
    return uit


def _opleidingen(rijen: list[hk.Rij]) -> list[dict]:
    """De opleidingen in de selectie (code, naam, soort of niveau, en de gemeenten van de bestemming), op aantal."""
    per: dict[str, dict] = {}
    for r in rijen:
        blok = per.setdefault(
            r.opleidingscode,
            {"opleidingscode": r.opleidingscode, "opleiding": r.opleiding, "soort": r.soort, "gemeenten": [], "_n": 0},
        )
        if r.niveau:
            blok["niveau"] = r.niveau
        if (g := r.bestemming.gemeente or _instelling(r.bestemming)) not in blok["gemeenten"]:
            blok["gemeenten"].append(g)
        blok["_n"] += r.aantal
    gesorteerd = sorted(per.values(), key=lambda b: -b["_n"])
    for b in gesorteerd:
        b["gemeenten"] = sorted(b["gemeenten"])
        b["eerstejaars"] = b.pop("_n")
    return gesorteerd


def _herkomstinstellingen(rijen: list[hk.Rij]) -> list[dict]:
    """Per herkomstinstelling (de som over haar gemeenten en onderwijssoorten), met één regel 'niet onderscheiden' per
    groep; een instelling in een groep met niet-onderscheiden rijen heeft een ondergrens."""
    verborgen_groepen = {r.groep for r in rijen if r.herkomstinstelling.niet_onderscheiden}
    per: dict[tuple, dict] = {}
    for r in rijen:
        h = r.herkomstinstelling
        if h.code is None and not h.niet_onderscheiden:
            continue
        sleutel = ("XXXX", r.groep) if h.niet_onderscheiden else (h.code, "")
        blok = per.setdefault(
            sleutel,
            {
                "instellingscode": h.code,
                "instelling": _instelling(h),
                "herkomstgroep": hk.HERKOMSTGROEP_NAMEN[r.groep],
                "aantal": 0,
                "onderwijssoorten": [],
                "gemeenten": {},
            },
        )
        blok["aantal"] += r.aantal
        if r.herkomst not in blok["onderwijssoorten"]:
            blok["onderwijssoorten"].append(r.herkomst)
        if h.gemeente:
            blok["gemeenten"][h.gemeente] = blok["gemeenten"].get(h.gemeente, 0) + r.aantal
        if h.niet_onderscheiden:
            blok["markering"] = hk.NIET_ONDERSCHEIDEN.reden
        elif r.groep in verborgen_groepen:
            blok["ondergrens"] = True
    uit = sorted(per.values(), key=lambda b: (b["instellingscode"] is None, -b["aantal"], b["instelling"]))
    for b in uit:
        if not b["gemeenten"]:
            del b["gemeenten"]
        if b["instellingscode"] is None:
            del b["instellingscode"]
    return uit


def uitkomst(
    data: hk.Herkomst,
    *,
    codes: list[str] | None = None,
    instelling: str | None = None,
    opleiding: str | None = None,
    soort: str | None = None,
    groep: str | None = None,
) -> dict | None:
    """De selectie als dict, of None als geen rij erin valt. `codes` zijn de BRIN's van de bestemmingsinstelling,
    `opleiding` een opleidingscode of (een deel van) de naam, `soort` hbo of wo, `groep` de herkomstgroep."""
    rijen = data.rijen_van(codes or None)
    if soort:
        rijen = [r for r in rijen if r.soort == soort]
    if opleiding:
        zoek = opleiding.strip()
        rijen = [r for r in rijen if r.opleidingscode == zoek or past_bij(r.opleiding, zoek)]
    if not rijen:
        return None
    opleidingen = _opleidingen(rijen)
    gekozen = [r for r in rijen if groep is None or r.groep == groep]

    per_groep = {
        hk.HERKOMSTGROEP_NAMEN[g]: _som([r for r in rijen if r.groep == g])
        for g in (hk.MBO, hk.HO, hk.VO, hk.OVERIG)
        if any(r.groep == g for r in rijen)
    }
    per_soort: dict[str, dict] = {}
    for r in sorted(gekozen, key=lambda r: r.herkomst):
        blok = per_soort.setdefault(
            r.herkomst, {"herkomstgroep": hk.HERKOMSTGROEP_NAMEN[r.groep], "aantal": 0, "rijen": 0}
        )
        blok["aantal"] += r.aantal
        blok["rijen"] += r.bronrijen
        if r.vo:
            blok["zonder_school"] = True
    per_soort = dict(sorted(per_soort.items(), key=lambda kv: -kv[1]["aantal"]))

    totaal = _som(rijen) | {"herkomst": "alle"}
    noten = [_NOOT]
    beperkingen = [TELLING[data.bestemming]]
    if data.bestand.voorlopig:
        noten.append(_NOOT_VOORLOPIG.format(jaar=data.jaar))
        beperkingen.append(f"Het jaar {data.jaar} is voorlopig.")
    if codes and (verborgen := data.niet_onderscheiden_bestemming({r.opleidingscode for r in rijen})):
        n = sum(r.bronrijen for r in verborgen)  # rijen van DUO, ook de samengevoegde vo-rijen
        totaal |= {"ondergrens": True, "niet_onderscheiden_bestemmingen": n}
        noten.append(_NOOT_BESTEMMING.format(n=n))
        beperkingen.append("Bij deze opleiding(en) noemt DUO ook bestemmingen niet: het totaal is een ondergrens.")
    instellingenlijst = _herkomstinstellingen(gekozen)
    if any(b.get("markering") for b in instellingenlijst):
        noten.append(_NOOT_NIET_ONDERSCHEIDEN)
        beperkingen.append("Een deel van de herkomstinstellingen is niet onderscheiden (beveiligd door DUO).")
    vo_rijen = [r for r in rijen if r.vo]
    if vo_rijen:
        noten.append(_NOOT_VO)
        beperkingen.append("Herkomst uit het vo alleen per onderwijssoort; vo-scholen zijn weggelaten.")
    if len(opleidingen) > 1:
        noten.append(_NOOT_OPLEIDINGEN.format(n=len(opleidingen)))
    weggelaten = max(0, len(instellingenlijst) - MAX_INSTELLINGEN)
    if weggelaten:
        noten.append(_NOOT_WEGGELATEN)

    selectie = {
        k: v
        for k, v in {
            "bestemming": data.bestemming,
            "instelling": instelling,
            "opleiding": opleiding,
            "soort": soort,
            "jaar": data.jaar,
            "herkomst": hk.HERKOMSTGROEP_NAMEN[groep] if groep else None,
        }.items()
        if v
    }
    # Wat het model altijd moet zien staat vóór de lijsten: agent/loop.py kapt een te lang resultaat aan het eind af.
    uit: dict = {
        "dataset": DATASET,
        "noot": " ".join(noten),
        "telling": TELLING[data.bestemming],
        "selectie": selectie,
        "bron": _bronblok(data),
        "beperkingen": beperkingen,
        "onderdrukking": hk.ONDERDRUKKINGSREGEL,
    }
    if vo_rijen:
        uit["vo_scholen_weggelaten"] = {"rijen_van_duo": sum(r.bronrijen for r in vo_rijen), "regel": hk.VO_REGEL}
    uit["totaal"] = totaal
    uit["per_herkomstgroep"] = per_groep
    uit["per_herkomstsoort"] = per_soort
    uit["opleidingen"] = opleidingen[:MAX_OPLEIDINGEN]
    if len(opleidingen) > MAX_OPLEIDINGEN:
        uit["weggelaten_opleidingen"] = len(opleidingen) - MAX_OPLEIDINGEN
    uit["herkomstinstellingen"] = instellingenlijst[:MAX_INSTELLINGEN]
    if weggelaten:
        uit["weggelaten_instellingen"] = weggelaten
    return uit


def telregels(parsed: dict) -> list[str]:
    """De vaste regels voor het Telling-blok onder het antwoord (agent/telling.py): uit code; het resultaat zegt alleen
    welke bestemming en welke beperkingen gelden."""
    selectie = parsed.get("selectie")
    selectie = selectie if isinstance(selectie, dict) else {}
    regels = [TELLING.get(str(selectie.get("bestemming")), TELLING[hk.HO])]
    bron = parsed.get("bron")
    bron = bron if isinstance(bron, dict) else {}
    if isinstance(bron.get("voorlopig"), list):
        regels.append(f"Het jaar {', '.join(map(str, bron['voorlopig']))} is voorlopig.")
    instellingenlijst = parsed.get("herkomstinstellingen") or []
    if any(isinstance(b, dict) and b.get("markering") for b in instellingenlijst):
        regels.append(
            "Een deel van de herkomstinstellingen is door DUO niet onderscheiden (stromenregel); een aantal per "
            "instelling ernaast is een ondergrens."
        )
    if isinstance(parsed.get("totaal"), dict) and parsed["totaal"].get("ondergrens"):
        regels.append("DUO noemt bij deze opleiding ook bestemmingen niet: het totaal is een ondergrens.")
    if parsed.get("vo_scholen_weggelaten"):
        regels.append("Herkomst uit het vo telt alleen per onderwijssoort; vo-scholen staan er niet bij naam.")
    return regels


def _binnen_de_grens(uit: dict) -> str:
    """Het toolresultaat binnen TOOL_RESULT_MAX_CHARS: past het niet, dan vallen herkomstinstellingen van achteren weg
    (de sommen blijven), met `weggelaten_instellingen` erbij."""
    tekst = _tekst(uit)
    while len(tekst) > TOOL_RESULT_MAX_CHARS and len(uit["herkomstinstellingen"]) > 1:
        uit["herkomstinstellingen"].pop()
        uit["weggelaten_instellingen"] = uit.get("weggelaten_instellingen", 0) + 1
        if _NOOT_WEGGELATEN not in uit["noot"]:
            uit["noot"] += f" {_NOOT_WEGGELATEN}"
        tekst = _tekst(uit)
    return tekst


def _tekst(uit: dict) -> str:
    return json.dumps(uit, ensure_ascii=False, separators=(",", ":"))


def _weiger(tekst: str) -> str:
    return fouten.melding(fouten.Fout.BRON_WEIGERT, tekst)


def _keuze(waarde, toegestaan: dict[str, str], naam: str) -> tuple[str | None, str | None]:
    """(waarde, fout): de genormaliseerde keuze uit `toegestaan`, of een weigering."""
    tekst = str(waarde or "").strip().casefold()
    if not tekst:
        return None, None
    if tekst not in toegestaan:
        return None, _weiger(f"Onbekende {naam} {waarde!r}; kies uit {', '.join(toegestaan)} of laat het weg.")
    return tekst, None


def get_studenten_herkomst(
    instelling: str | None = None,
    opleiding: str | None = None,
    bestemming: str | None = None,
    jaar: int | str | None = None,
    herkomst: str | None = None,
) -> str:
    """Herkomst van de eerstejaars van een mbo- of ho-opleiding of -instelling in één jaar (peildatum 1 oktober), met
    de sommen uit code."""
    if not beschikbaarheid.herkomst():
        return NIET_BESCHIKBAAR
    instelling, opleiding = (str(w or "").strip() or None for w in (instelling, opleiding))
    gevraagd, fout = _keuze(bestemming, _BESTEMMING, "bestemming")
    if fout:
        return fout
    groepnaam, fout = _keuze(herkomst, _GROEP, "herkomst")
    if fout:
        return fout
    if not instelling and not opleiding:
        return _weiger(
            "Geef een instelling (de bestemming) of een opleiding: zonder een van beide zijn het alle eerstejaars van "
            "Nederland."
        )
    bestand = _BESTEMMING.get(gevraagd or "")
    soort = gevraagd if gevraagd in ("hbo", "wo") else None
    codes = None
    naam = None
    if instelling:
        profiel = instellingen.instellingsprofiel(instelling)
        if profiel is None:
            return _weiger(
                f"Onbekende instelling {instelling!r}: het register kent deze naam of alias niet. Geen gok; controleer de "
                "naam, bijvoorbeeld met get_rio_instelling."
            )
        sector = _SECTOR.get(str(profiel.get("sector")))
        if sector is None:
            return _weiger(
                f"{profiel['naam']} is een {profiel.get('sector')}-instelling. Deze bron van DUO gaat over de herkomst "
                f"van eerstejaars in het mbo, hbo en wo; noem geen cijfers uit deze bron. {ALLEEN_AANBIEDEN}"
            )
        if bestand and bestand != sector:
            return _weiger(
                f"{profiel['naam']} is een {profiel.get('sector')}-instelling, geen {gevraagd}-instelling: kies "
                f"bestemming {sector} of laat haar weg."
            )
        bestand = sector
        codes = list(dict.fromkeys(profiel.get("instellingscodes") or [profiel["instellingscode"]]))
        naam = profiel["naam"]
    if bestand is None:
        return _weiger(
            "Geef de bestemming: mbo (eerstejaars in het mbo) of ho (eerstejaars in een hbo- of wo-bachelor of associate "
            "degree); zonder instelling weet de tool niet welk bestand."
        )
    jaartal = None
    if jaar not in (None, ""):
        try:
            jaartal = int(str(jaar).strip())
        except ValueError:
            return _weiger(f"Onbekend jaar {jaar!r}; de bron heeft peildatum 1 oktober van {_jaren()}.")
    try:
        data = _bron(bestand, jaartal)
    except KeyError:
        return _weiger(f"Geen herkomstbestand voor jaar {jaar!r}; de bron heeft peildatum 1 oktober van {_jaren()}.")
    except hk.HerkomstOnbereikbaar as e:
        oorzaak = e.__cause__ if isinstance(e.__cause__, Exception) else e
        return fouten.bronfout(BRONNAAM, oorzaak, f" {BRONTITEL}.")
    except hk.HerkomstAfwijkend as e:
        return fouten.melding(
            fouten.Fout.BRON_FOUT,
            f"{BRONNAAM}: een herkomstbestand wijkt af van de bekende opbouw ({e}). Geen cijfers; noem geen schatting.",
        )
    groep = _GROEP.get(groepnaam or "")
    uit = uitkomst(data, codes=codes, instelling=naam, opleiding=opleiding, soort=soort, groep=groep)
    if uit is None:
        wat = ", ".join(w for w in (naam, opleiding, soort) if w)
        aanbod = ""
        if codes and opleiding and (eigen := _opleidingen(data.rijen_van(codes))):
            namen = "; ".join(f"{o['opleiding']} ({o['opleidingscode']})" for o in eigen[:MAX_OPLEIDINGEN])
            aanbod = f" Opleidingen met eerstejaars bij deze instelling in {data.jaar}: {namen}."
        return (
            f"Geen eerstejaars in deze selectie ({wat}) in {BRONTITEL} van DUO, {data.bestemming}, peildatum 1 oktober "
            f"{data.jaar}. Noem geen cijfers.{aanbod} {ALLEEN_AANBIEDEN}"
        )
    return _binnen_de_grens(uit)


def _jaren() -> str:
    jaren = hk.BEKENDE_JAREN
    return f"{jaren[0]} tot en met {jaren[-1]}"
