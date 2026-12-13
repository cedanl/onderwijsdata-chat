"""Arbeidsmarkt na mbo/hbo/wo in de chat: UWV-vacatures en ROA-schoolverlatersinformatie (#441).

UWV Open Match is sinds #1226 een archief (besluit #1221): elk resultaat van get_uwv_vacatures begint met `archief`,
de peildatum en de melding dat UWV de reeks niet meer maakt. De actuele vacatures staan in tools/vacatures.py (CBS).

UWV is per provincie of gemeente, ROA landelijk of per arbeidsmarktregio of provincie; geen van
beide is per instelling. De data komt uit `data/arbeidsmarkt.py` (gedeeld met de dashboards,
CH-23) en elke aanroep loopt langs dezelfde scopepoort als CBS, DUO en RIO (`scope_blokkade`, CH-37). Elk getal komt uit de
bron, met de peildatum of versie uit de data zelf: tot CH-37 gaf get_roa_benchmark vaste,
in de code geschreven waarden ("~80%") als ROA-cijfers door.

Een arbeidsmarktresultaat is een dataset (#577): de tabel achter het resultaat staat in de store
onder een `data_key`, met de laadaanroep en de peildatum of versie in haar KeyMeta. Zo lopen
het rapport (`build_dataset_context`), het recept na een herstart (#472), de bronnenlijst,
de citaties, de snippet en de CSV-export vanzelf mee; tot #577 bestonden UWV en ROA voor het
rapport niet en schreef het model dat er geen vacaturegegevens waren.

Een vraag over ho-opleidingen geeft een DUO-onderdeel mee (#745). De vaste koppeltabel (`data/roa_koppeling.py`) zet
dat om naar een ROA-subsector of -sector, met cijfers voor de regio, en de opleidingstypen eronder, die ROA alleen
landelijk heeft. Wat niet te koppelen is en wat de bronnen niet kunnen (hbo/wo, type per regio, UWV per niveau),
meldt de tool zelf.
"""

import json
import re
from functools import partial

import pandas as pd

from data import arbeidsmarkt, roa_koppeling

from . import fouten, store
from .catalog import catalogus_titel, scope_blokkade
from .schemas import TOOL_GET_ROA_BENCHMARK, TOOL_GET_UWV_VACATURES

UWV_ID = "uwv-open-match-data"
ROA_ID = "ais2030"
# De vaste dataset en bron achter elke arbeidsmarkttool: de aanroep noemt geen dataset-ID (#577).
DATASET = {TOOL_GET_UWV_VACATURES: UWV_ID, TOOL_GET_ROA_BENCHMARK: ROA_ID}
_BRON = {TOOL_GET_UWV_VACATURES: "uwv", TOOL_GET_ROA_BENCHMARK: "roa"}
# De onderdelen van een ROA-resultaat, met hun naam voor de tabel en de citaties. Het SIS-jaar hoort bij de editie
# en komt uit het geladen bestand (`sis` in het resultaat, #1091): de sleutel heette `schoolverlaters_sis_2024`.
ROA_ONDERDELEN = {"schoolverlaters": "Schoolverlaters", "prognose_tot_2030": "Prognose tot 2030"}
ROA_SCHOOLVERLATERS_OUD = "schoolverlaters_sis_2024"  # de sleutel in een resultaat van vóór #1091


def roa_onderdeelnaam(sleutel: str, sis: str | None) -> str:
    """De naam van een onderdeel; bij de schoolverlaters met het SIS-jaar van het bestand erbij
    ("Schoolverlaters (SIS 2025)")."""
    naam = ROA_ONDERDELEN[sleutel]
    return f"{naam} ({sis})" if sleutel == "schoolverlaters" and sis else naam


def roa_onderdeel_in_zin(sleutel: str, sis: str | None) -> str:
    """De naam van een onderdeel midden in een zin: "schoolverlaters (SIS 2025)", "prognose tot 2030" (#1100). Zo
    staat onder het antwoord en in de bronregel geen sleutel als `schoolverlaters_sis_2024`."""
    naam = roa_onderdeelnaam(sleutel, sis)
    return naam[:1].lower() + naam[1:]


_ROA_KOLOMMEN = [
    "ONDERDEEL",
    "REGIO",
    "OPLEIDING",
    "INDICATOR",
    "PERCENTAGE",
    "AANTAL",
    "TYPERING",
    "PERC_WERKGELEGENHEID_TOT_2030",
    "PERC_WERKGELEGENHEID_PER_JAAR",
]
# Zoveel beroepenclusters in het resultaat; het totaal staat er altijd bij.
_MAX_CLUSTERS = 15
# De niveaukolommen zijn bij vacatures leeg; zonder deze regel las het model chauffeursbanen als hbo-vraag (#449).
_OPLEIDINGSNIVEAU = (
    "onbekend: UWV legt bij vacatures geen opleidingsniveau vast. Een sector telt ook banen op een ander "
    "niveau mee (bijv. chauffeurs bij TECHNIEK); het is geen vraag naar mbo-, hbo- of wo-gediplomeerden."
)
_TELLING_SECTOR = (
    "Een cluster dat {sector} deelt met andere sectoren van dezelfde indeling (hbo/wo of mbo) telt naar rato "
    "mee, bij twee sectoren voor de helft, naar beneden afgerond. Zo tellen de sectoren samen nooit op tot meer "
    "dan het totaal; de clustergetallen zelf zijn ongewogen. Lokale weging, geen UWV-cijfer."
)
_TELLING_ONGEDEELD = (
    "De som van de clusters die de lokale classificatie aan {sector} toewijst; geen van die clusters hoort ook "
    "bij een andere sector van dezelfde indeling. Lokale telling, geen UWV-cijfer."
)
# #460: zonder aparte lagen schreef het model de sectortoewijzing en de weging aan UWV toe.
_BRONCIJFER = (
    "Ongewogen aantallen vacatures, zoals UWV ze publiceert: totaal_vacatures over alle beroepenclusters en "
    "het aantal per cluster."
)
_TOEWIJZING = (
    "Welke beroepenclusters bij een onderwijssector horen, is een indeling van deze app, gemaakt met een "
    "taalmodel; niet van UWV."
)


# Wie het getal maakte, in vaste woorden (#1293): het sectorgetal is een weging van de app, de rest een optelling van
# de clusters van UWV. De antwoordcontrole (agent/kernzinnen.py) en de bronregel (agent/bronvermelding.py) lezen dit veld.
TOESCHRIJVING_WEGING = "eigen weging van de app op UWV Open Match, peildatum {peildatum}"
TOESCHRIJVING_ONGEWOGEN = (
    "optelling van de app van de UWV-beroepenclusters (UWV Open Match, archief), peildatum {peildatum}"
)


def toeschrijving(peildatum: str | None, gewogen: bool) -> str:
    """Het veld `toeschrijving` van een UWV-resultaat: met sector de eigen weging, zonder de ongewogen optelling."""
    archief = arbeidsmarkt.uwv_archief(peildatum)
    tekst = TOESCHRIJVING_WEGING if gewogen else TOESCHRIJVING_ONGEWOGEN
    return tekst.format(peildatum=archief["peildatum"])


def _json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def _slug(tekst: str) -> str:
    """Een naam als deel van een data_key: "Noord-Holland" en "noord-holland" zijn dezelfde selectie."""
    return re.sub(r"[^a-z0-9]+", "-", tekst.lower()).strip("-")


def peilmoment(tool: str) -> str | None:
    """Wanneer de momentopname achter een arbeidsmarkttool is genomen, in de woorden van de bron (#577):
    de peildatum van UWV met haar ouderdom ("peildatum 16 mei 2023, ruim 3 jaar oud", #1219), de editie, het SIS-jaar
    en de versie van ROA (#1091). None voor een andere tool."""
    if tool == TOOL_GET_UWV_VACATURES:
        return arbeidsmarkt.uwv_peiltekst(arbeidsmarkt.uwv_peildatum())
    if tool == TOOL_GET_ROA_BENCHMARK:
        return arbeidsmarkt.roa_peilmoment()
    return None


def _bewaar(key: str, tabel: pd.DataFrame, tool: str, args: dict, peilmoment: str | None) -> None:
    """De tabel achter een resultaat in de store, met haar laadaanroep en peilmoment (#577)."""
    meta = store.KeyMeta(bron=_BRON[tool], dataset=DATASET[tool], laad=(tool, args), peilmoment=peilmoment)
    store.put(key, tabel, meta)


def _uwv_tabel(stand: arbeidsmarkt.UwvStand) -> pd.DataFrame:
    """Alle beroepenclusters van de plaats, aflopend, met de plaats als kolom: de rijen zeggen zelf waar ze over gaan."""
    plaats = {"PROVINCIE": stand.provincie, **({"GEMEENTE": stand.gemeente} if stand.gemeente else {})}
    return pd.DataFrame([{**plaats, "BEROEPENCLUSTER": c, "VACATURES": n} for c, n in stand.clusters.items()])


def _roa_tabel(onderdelen: dict, sis: str | None) -> pd.DataFrame:
    """Elk ROA-cijfer als rij: onderdeel, de regio van dat onderdeel (een landelijke terugval heet landelijk),
    opleiding, indicator en de waarde als percentage, aantal of typering, en bij de prognose het percentage van de
    werkgelegenheid tot 2030 en per jaar (#1613)."""
    herkomst = onderdelen.get("herkomst") or {}
    rijen = [
        {
            "ONDERDEEL": roa_onderdeelnaam(sleutel, sis),
            "REGIO": herkomst.get(sleutel) or onderdelen["regio"],
            "OPLEIDING": opleiding,
            "INDICATOR": indicator,
            "PERCENTAGE": waarden.get("perc"),
            "AANTAL": waarden.get("aantal"),
            "TYPERING": waarden.get("typering"),
            "PERC_WERKGELEGENHEID_TOT_2030": waarden.get("perc_werkgelegenheid_tot_2030"),
            "PERC_WERKGELEGENHEID_PER_JAAR": waarden.get("perc_werkgelegenheid_per_jaar"),
        }
        for sleutel in ROA_ONDERDELEN
        for opleiding, indicatoren in (onderdelen.get(sleutel) or {}).items()
        for indicator, waarden in indicatoren.items()
    ]
    return pd.DataFrame(rijen, columns=_ROA_KOLOMMEN)


def _grootste_clusters(clusters: dict[str, int], soort: str = "beroepenclusters") -> dict:
    """De grootste clusters (de invoer is aflopend), met een melding als er meer zijn."""
    uit: dict = {"clusters": dict(list(clusters.items())[:_MAX_CLUSTERS])}
    if len(clusters) > _MAX_CLUSTERS:
        uit["clusters_getoond"] = f"de {_MAX_CLUSTERS} grootste van {len(clusters)} {soort}"
    return uit


def _sectordeel(clusters: dict[str, int], totaal: int, sector: str) -> dict:
    """De sector in drie lagen (#460): de UWV-aantallen, onze clustertoewijzing en onze weging."""
    deel = arbeidsmarkt.sector_vacatures(clusters, sector)
    # Het aantal clusters is onze selectie voor de sector, geen UWV-telling.
    getoond = _grootste_clusters(deel.clusters, f"beroepenclusters die de lokale classificatie aan {sector} toewijst")
    telling = _TELLING_SECTOR if deel.gedeeld else _TELLING_ONGEDEELD
    gewogen: dict = {"vacatures_sector": deel.totaal, "telling_sector": telling.format(sector=sector)}
    if gedeeld := {c: deel.gedeeld[c] for c in getoond["clusters"] if c in deel.gedeeld}:
        gewogen["gedeelde_clusters"] = gedeeld
    classificatie = {"sector": sector, "clusters": list(getoond["clusters"]), "toewijzing": _TOEWIJZING}
    return {
        "uwv_broncijfer": {"toelichting": _BRONCIJFER, "totaal_vacatures": totaal} | getoond,
        "lokale_classificatie": classificatie | arbeidsmarkt.SECTOR_MANIFEST,
        "gewogen_aandeel": gewogen,
    }


def _geen_vacatures(provincie: str, gemeente: str | None) -> str:
    if gemeente and (gemeenten := arbeidsmarkt.gemeenten(provincie)):
        return f"Geen UWV-vacatures voor gemeente '{gemeente}' in {provincie}. Gemeenten: {gemeenten}."
    return f"Geen UWV-vacatures voor provincie '{provincie}'. Provincies: {arbeidsmarkt.provincies()}."


def _archiefmelding(melding: str) -> str:
    """Een melding zonder cijfers begint ook met het archief (#1226): peildatum en dat UWV de reeks niet meer maakt."""
    archief = arbeidsmarkt.uwv_archief(arbeidsmarkt.uwv_peildatum())
    return f"Archief (UWV Open Match, peildatum {archief['peildatum']}): {archief['melding']} {melding}"


def get_uwv_vacatures(provincie: str, sector: str | None = None, gemeente: str | None = None) -> str:
    """UWV Open Match als archief (#1226): elk resultaat begint met `archief`, de peildatum en de melding uit code."""
    if blokkade := scope_blokkade(UWV_ID):
        return blokkade
    try:
        if sector and sector not in arbeidsmarkt.SECTOR_CLUSTER_MAP:
            return _archiefmelding(
                f"Sector '{sector}' is onbekend. Kies een van: {sorted(arbeidsmarkt.SECTOR_CLUSTER_MAP)}."
            )
        stand = arbeidsmarkt.uwv_stand(provincie, gemeente)
        if stand is None:
            return _archiefmelding(_geen_vacatures(provincie, gemeente))
    except Exception as e:
        return fouten.bronfout("UWV", e)

    # Sector is een zicht op dezelfde tabel, geen andere selectie: één key per plaats, in de spelling van de bron.
    args = {"provincie": stand.provincie, **({"gemeente": stand.gemeente} if stand.gemeente else {})}
    key = ":".join(["uwv", _slug(stand.provincie), *([_slug(stand.gemeente)] if stand.gemeente else [])])
    _bewaar(key, _uwv_tabel(stand), TOOL_GET_UWV_VACATURES, args, arbeidsmarkt.uwv_peiltekst(stand.peildatum))
    # De ouderdom uit code, niet uit het model (#1219); bij een verouderde stand ook waarom en waar het actuele staat.
    toelichting = arbeidsmarkt.uwv_actualiteit(stand.peildatum)
    result = {
        # Vooraan: UWV maakt deze reeks niet meer (#1226); het model leest dit vóór de cijfers.
        "archief": arbeidsmarkt.uwv_archief(stand.peildatum),
        # Vast veld (#1293): wie het getal maakte. Met een sector is het hoofdgetal een weging van de app, geen UWV-cijfer.
        "toeschrijving": toeschrijving(stand.peildatum, gewogen=bool(sector)),
        "bron": catalogus_titel(UWV_ID),
        "dataset": UWV_ID,
        "data_key": key,
        "peildatum": stand.peildatum,
        **arbeidsmarkt.ouderdom(stand.peildatum),
        **({"ouderdom_toelichting": toelichting} if toelichting else {}),
        "momentopname": "Vacatures op de peildatum; geen actuele stand en geen reeks.",
        "provincie": stand.provincie,
        **({"gemeente": stand.gemeente} if stand.gemeente else {}),
        "totaal_vacatures": stand.totaal,
        "opleidingsniveau": _OPLEIDINGSNIVEAU,
    }
    result |= _sectordeel(stand.clusters, stand.totaal, sector) if sector else _grootste_clusters(stand.clusters)
    return _json(result)


def _roa_onderdelen(categorieen: dict[str, str], regio: str) -> dict:
    """Schoolverlaters en prognose voor de regio; een onderdeel zonder regionale cijfers is landelijk.

    `categorieen` noemt per ROA-naam de laag (niveau, sector, subsector of type). Regionaal heeft ROA alleen de
    prognose (#450), en die niet per opleidingstype (#745). Welke regio elk onderdeel draagt staat in `herkomst`,
    zodat een landelijk cijfer niet als regionaal wordt gelezen.
    """
    ophalen = {
        "schoolverlaters": arbeidsmarkt.roa_schoolverlaters,
        # Ook de uitbreidings- en vervangingsvraag, met hun percentage van de werkgelegenheid (#1613).
        "prognose_tot_2030": partial(arbeidsmarkt.roa_prognose, onderwerpen=arbeidsmarkt.ROA_PROGNOSE_TOOL_INDICATOREN),
    }
    landelijk = arbeidsmarkt.ROA_LANDELIJK
    if regio == landelijk:
        return {"regio": landelijk} | {k: f(categorieen) for k, f in ophalen.items()}

    uit: dict = {"regio": regio, "regiotype": arbeidsmarkt.roa_regiotype(regio), "herkomst": {}}
    for onderdeel, f in ophalen.items():
        waarden = f(categorieen, regio)
        uit[onderdeel] = waarden or f(categorieen, landelijk)
        uit["herkomst"][onderdeel] = regio if waarden else landelijk
    if terugval := [k for k, r in uit["herkomst"].items() if r == landelijk]:
        # De onderdelen in woorden, met het SIS-jaar van het bestand: deze zin staat ook onder het antwoord (#1100).
        sis = arbeidsmarkt.roa_sis_label()
        namen = " en ".join(roa_onderdeel_in_zin(k, sis) for k in terugval)
        uit["terugval"] = f"ROA heeft voor {regio} geen cijfers voor {namen}; daar staan de landelijke cijfers."
    return uit


# Wat de bronnen voor een ho-vraag niet kunnen, in de woorden van de tool, niet van het model (#745).
_HBO_WO = (
    "ROA deelt in naar Bachelor en 'Master, doctor', niet naar hbo en wo: een hbo- en een wo-opleiding van hetzelfde "
    "niveau en vakgebied vallen in dezelfde categorie."
)
_KOPPELTABEL = (
    "De koppeling van DUO-onderdeel naar ROA-categorie is een vaste tabel van deze app (data/roa_koppeling.py), "
    "gemeten op de ISCED-rubrieken van de erkende opleidingen in DUO; geen indeling van DUO of ROA. Een onderdeel en een "
    "ROA-categorie vallen niet precies samen: de kanttekening per niveau zegt hoeveel opleidingen elders vallen."
)
_ONDERVERDELING = (
    "De opleidingstypen zijn de onderverdeling van de gekoppelde subsector door ROA; welk type bij welke opleiding van "
    "het onderdeel hoort, staat niet in de bron."
)
_TYPE_LANDELIJK = (
    "Opleidingstype alleen landelijk: ROA publiceert opleidingstypen niet per regio. De cijfers per opleidingstype "
    "gelden voor Nederland, niet voor {regio}."
)
_UWV_NIVEAU = (
    "UWV legt bij vacatures geen opleidingsniveau vast: vacatures (get_uwv_vacatures) zijn niet naar hbo- of "
    "wo-niveau uit te splitsen."
)


def _opleidingstypen(koppeling: roa_koppeling.Koppeling) -> list[str]:
    """Het gekoppelde type, of anders alle typen onder de gekoppelde subsector; geen bij een sector of zonder koppeling."""
    if koppeling.opleidingstype:
        return [koppeling.opleidingstype]
    if koppeling.laag != "subsector" or koppeling.categorie is None:
        return []
    return arbeidsmarkt.roa_opleidingstypen(koppeling.categorie)


def _ho_opleiding(onderdeel: str, regio: str) -> dict:
    """De ROA-categorieën bij een DUO-onderdeel: subsector of sector voor de regio, opleidingstypen landelijk (#745)."""
    koppelingen = roa_koppeling.KOPPELING[onderdeel]
    uit: dict = {"onderdeel": onderdeel, "koppeling": {n: k.uitvoer() for n, k in koppelingen.items()}}
    categorieen = {k.categorie: str(k.laag) for k in koppelingen.values() if k.categorie}
    typen = dict.fromkeys((t for k in koppelingen.values() for t in _opleidingstypen(k)), "type")
    meldingen = [
        f"{onderdeel} is voor {niveau} niet aan een ROA-categorie te koppelen; daar gelden alleen de cijfers per niveau."
        for niveau, k in koppelingen.items()
        if not k.categorie
    ]
    if categorieen:
        uit["categorie"] = _roa_onderdelen(categorieen, regio)
    if typen:
        uit["opleidingstype"] = _roa_onderdelen(typen, regio)
        if any(k.laag == "subsector" and not k.opleidingstype for k in koppelingen.values()):
            meldingen.append(_ONDERVERDELING)
        if regio != arbeidsmarkt.ROA_LANDELIJK and regio not in uit["opleidingstype"]["herkomst"].values():
            meldingen.append(_TYPE_LANDELIJK.format(regio=regio))
    return uit | {"meldingen": [*meldingen, _HBO_WO, _KOPPELTABEL, _UWV_NIVEAU]}


def roa_blokken(resultaat: dict) -> list[dict]:
    """De delen van een ROA-resultaat met cijfers: het niveau of de sector, en bij een ho-onderdeel de gekoppelde
    categorieën en de opleidingstypen. Elk deel heeft schoolverlaters en prognose met hun eigen `herkomst`."""
    ho = resultaat.get("ho_opleiding")
    extra = [ho[k] for k in ("categorie", "opleidingstype") if isinstance(ho, dict) and isinstance(ho.get(k), dict)]
    return [resultaat, *extra]


def _regio_label(regionaam: str) -> str:
    """'provincie Utrecht' blijft zo; een arbeidsmarktregio krijgt dat woord ervoor."""
    return (
        regionaam if arbeidsmarkt.roa_regiotype(regionaam) != "arbeidsmarktregio" else f"arbeidsmarktregio {regionaam}"
    )


def _regio_aanname(regio: str, gekozen: str, andere: list[str]) -> str:
    """Een naam die bij meer ROA-regio's past, wordt gekozen en niet stil (#966): welke en wat er nog meer is."""
    opties = ", ".join(f"de {_regio_label(r)} (regio='{r}')" for r in andere)
    return (
        f"'{regio}' is gelezen als {_regio_label(gekozen)}. Onder die naam heeft ROA ook {opties}. Zeg in het antwoord "
        "welke regio je toont en welke er onder die naam nog meer is; zeg niet dat ROA daarvoor geen cijfers heeft."
    )


_LAAGNAMEN = {"sector": "sectoren", "subsector": "subsectoren", "type": "opleidingstypen (alleen landelijk)"}


def _onbekende_sector(sector: str) -> str:
    """De geldige namen, gegroepeerd: de ho-sectoren, en per mbo-niveau de sectoren, subsectoren en typen (#1500)."""
    mbo = arbeidsmarkt.roa_categorienamen("mbo")
    ho = [s for s in arbeidsmarkt.roa_sectoren() if s not in mbo]
    delen = []
    for niveau in arbeidsmarkt.ROA_NIVEAUS["mbo"]:
        per_laag = [
            f"{naam}: {namen}"
            for laag, naam in _LAAGNAMEN.items()
            if (namen := [n for n, lagen in mbo.items() if n.startswith(f"{niveau} - ") and laag in lagen])
        ]
        if per_laag:
            delen.append(f"{niveau}: " + "; ".join(per_laag))
    if ho:
        delen.append(f"Bachelor en master (sectoren): {ho}")
    return f"ROA-opleidingssector '{sector}' is onbekend. Kies een van deze ROA-categorieën. " + ". ".join(delen) + "."


def get_roa_benchmark(sector: str | None = None, regio: str | None = None, onderdeel: str | None = None) -> str:
    if blokkade := scope_blokkade(ROA_ID):
        return blokkade
    if sector and onderdeel:
        return "Kies een ROA-opleidingssector of een DUO-onderdeel, niet beide."
    ho = roa_koppeling.onderdeel(onderdeel) if onderdeel else None
    if onderdeel and ho is None:
        return f"DUO-onderdeel '{onderdeel}' is geen hbo/wo-onderdeel. Kies een van: {roa_koppeling.ONDERDELEN}."
    try:
        if sector:
            # De naam zoals ROA hem spelt, ongeacht hoofdletters, koppeltekens en spaties (#1615): de rijen, de
            # data_key en de snippet gebruiken die.
            if (naam := arbeidsmarkt.roa_sectornaam(sector)) is None:
                return _onbekende_sector(sector)
            sector = naam
        lagen = arbeidsmarkt.roa_sectorlagen(sector) if sector else ()
        regionaam = arbeidsmarkt.roa_regio(regio) if regio else arbeidsmarkt.ROA_LANDELIJK
        if regionaam is None:
            return f"ROA-regio '{regio}' is onbekend. Kies een arbeidsmarktregio of provincie: {arbeidsmarkt.roa_regios()}."
        if sector:
            # De fijnste passende laag; een mbo-subsector of -type is geen bredere sector (#1500).
            laag = arbeidsmarkt.roa_categorielaag(lagen, regionaam)
            categorieen = {sector: laag}
        else:
            laag = None
            niveaus = (
                arbeidsmarkt.ROA_NIVEAUS["ho"] if ho else (n for ns in arbeidsmarkt.ROA_NIVEAUS.values() for n in ns)
            )
            categorieen = dict.fromkeys(niveaus, "niveau")
        resultaat = _roa_onderdelen(categorieen, regionaam)
        if laag == "type" and regionaam != arbeidsmarkt.ROA_LANDELIJK:
            # Een mbo-type met een regio: landelijk, en de tool zegt waarom, ook in de Regio-regel onder het antwoord.
            resultaat["meldingen"] = [_TYPE_LANDELIJK.format(regio=regionaam)]
            if "terugval" in resultaat:
                resultaat["terugval"] += " ROA publiceert opleidingstypen niet per regio."
        if regio and (andere := arbeidsmarkt.roa_regio_alternatieven(regio, regionaam)):
            resultaat["aanname"] = _regio_aanname(regio, regionaam, andere)
        if ho:
            resultaat["ho_opleiding"] = _ho_opleiding(ho, regionaam)
        versie, editie, sis = arbeidsmarkt.roa_versie(), arbeidsmarkt.roa_editie(), arbeidsmarkt.roa_sis_label()
        peil = arbeidsmarkt.roa_peilmoment()
    except Exception as e:
        return fouten.bronfout("ROA", e)
    args = {k: v for k, v in (("sector", sector), ("regio", regio), ("onderdeel", ho)) if v}
    key = ":".join(["roa", _slug(regionaam), *(_slug(v) for v in (sector, ho) if v)])
    tabel = pd.concat([_roa_tabel(blok, sis) for blok in roa_blokken(resultaat)], ignore_index=True)
    _bewaar(key, tabel, TOOL_GET_ROA_BENCHMARK, args, peil)
    kop = {"bron": f"ROA, {catalogus_titel(ROA_ID)}", "dataset": ROA_ID, "data_key": key, "editie": editie}
    return _json(kop | {"sis": sis, "versie": versie, "eenheden": arbeidsmarkt.ROA_EENHEDEN, **resultaat})
