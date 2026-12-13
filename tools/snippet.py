"""Genereer reproduceerbare Python-snippets uit tool calls.

Een snippet moet buiten de app draaien met alleen de gedocumenteerde pakketten
(pandas, plotly, onderwijsbronnen): `store` bestaat daar niet (#131). Elke
snippet begint daarom met de laadstap van zijn bron, uit de laadaanroep die de
store bij de key bewaart.

Wat de tool met de data deed (sentinels uitgesloten, CBS-afronding, een afgekapte
pagina) komt als commentaar bovenaan, uit dezelfde response die het model las (#4).

Een afgeleide uitkomst (selectie, vaste maat, eigen berekening) herhaalt de stappen
van zijn ouder uit zijn recept (#472), zodat `df` in dezelfde snippet ontstaat en de
code opnieuw te draaien is op actuele data. Het script van een eigen berekening komt
daarbij uit het geheugen van de sessie, niet uit de database (agent.recepten). Zonder
bekende keten blijft alleen een kopie van de rijen over, met een opmerking die dat
zegt (#624).
"""

import ast
import json
import textwrap

from core.config import RIO_PAGE_SIZE
from core.sentinels import BETEKENIS, SENTINELS, SIGNED_HINTS
from data import arbeidsmarkt, arbeidsmarktregio, roa_koppeling, vacatures_cbs, vacatures_ontstaan

from . import (
    cbs,
    cbs_selectie,
    cbs_standaard,
    duo_bestandskeuze,
    geslacht_opleiding,
    instellingsprovincie,
    kaartlocaties,
    maten,
    regiolocaties,
    scriptcontrole,
    store,
    studiekeuze,
    vacatures,
    wo_personeel,
)
from .bron_ids import cbs_tabel_id
from .canoniek import parse_filter_key
from .duo import cijferresource, is_prognose
from .herlaad import Receptbron
from .outcome import outcome
from .pakketversies import versiekop
from .periode import STUDIEJAAR_LABEL
from .plot import (
    GEOJSON_URLS,
    KAART_GETALLEN,
    KAART_OPTIES,
    is_liggend,
    kaart_hoverlabel,
    kaartlabel,
    resolve_chart_type,
    schone_titel,
    waardeas_vanaf_nul,
)
from .query import GEWOGEN, NUMERIEKE_AGG
from .schemas import (
    TOOL_COMPUTE_KPI,
    TOOL_CREATE_CHOROPLETH_MAP,
    TOOL_CREATE_PLOT,
    TOOL_GET_BESTUURSFINANCIEN,
    TOOL_GET_CBS_DATA,
    TOOL_GET_DUO_DATA,
    TOOL_GET_MAAT,
    TOOL_GET_ONTSTANE_VACATURES,
    TOOL_GET_RIO_DATA,
    TOOL_GET_ROA_BENCHMARK,
    TOOL_GET_STUDIEKEUZE,
    TOOL_GET_UWV_VACATURES,
    TOOL_GET_VACATURES,
    TOOL_GET_WO_PERSONEEL,
    TOOL_QUERY_DATA,
    TOOL_RUN_ANALYSIS,
)

# Alleen nog voor een onbekende keten: meer rijen dan dit gaan niet als literal de snippet in (#624).
_MAX_INLINE_RIJEN = 200

# Zo lang mag een receptenketen zijn, zoals herlaad._MAX_STAPPEN: een rondlopend recept loopt niet door (#624).
_MAX_KETEN = 10

# De sandbox geeft np, px en go kant-en-klaar; buiten de app moet een script ze zelf importeren.
_ANALYSE_IMPORTS = ["import numpy as np", "import plotly.express as px", "import plotly.graph_objects as go"]


def _lit(value) -> str:
    """Een literal in dubbele aanhalingstekens voor tekst, repr voor de rest."""
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else repr(value)


def _duo_laadregels(args: dict) -> list[str]:
    return [
        "import pandas as pd",
        "from onderwijsbronnen import duo",
        "",
        # De resource zoals de app hem laadde: "4" is index 4, niet een naamdeel (#944).
        f"df = duo.load({_lit(args['dataset_id'])}, {_lit(cijferresource(args.get('resource', 0)))})",
        *_duo_sentinelregels(),
        # De app voegt dit label toe (#115); analysecode mag het gebruiken.
        'if "STUDIEJAAR" in df.columns:',
        f'    df["{STUDIEJAAR_LABEL}"] = df["STUDIEJAAR"].map(lambda j: f"{{j}}/{{j + 1}}")',
        *_instellingsregioregels(args["dataset_id"]),
    ]


def _instellingsregioregels(dataset_id: str) -> list[str]:
    """De provincie en de arbeidsmarktregio van de instelling, zoals de app ze bij deze mbo-bestanden toevoegt (#453,
    #744): de provincie uit DUO's adressenbestand, de regio uit de gemeente en dezelfde CBS-indeling als de app."""
    if dataset_id not in instellingsprovincie.DATASETS:
        return []
    kolom, regiokolom = instellingsprovincie.KOLOM, instellingsprovincie.REGIOKOLOM
    gemeentekolom, (adressen, resource) = instellingsprovincie.GEMEENTEKOLOM, instellingsprovincie.ADRESBESTAND
    indeling = arbeidsmarktregio.bron()
    return [
        f"# De app voegt {kolom} en {regiokolom} toe uit DUO's adressenbestand; een code zonder adres blijft leeg.",
        f"adressen = duo.load({_lit(adressen)}, {resource})",
        "_code = dict(zip(adressen['INSTELLINGSCODE'].astype(str).str.strip(), adressen.index))",
        'if "INSTELLINGSCODE" in df.columns:',
        "    _rij = df['INSTELLINGSCODE'].astype(str).str.strip().map(_code)",
        f'    if "{kolom}" not in df.columns:',
        f"        df[\"{kolom}\"] = _rij.map(adressen['PROVINCIE'])",
        f'    if "{regiokolom}" not in df.columns:',
        f"        # De arbeidsmarktregio van de gemeente: CBS {indeling['tabel']} ({indeling['titel']}).",
        "        from onderwijsbronnen.cbs import data",
        "",
        f"        _indeling = pd.DataFrame(data({_lit(indeling['tabel'])}))",
        "        _regio = dict(zip(_indeling['RegioS'].str.strip().str.removeprefix('GM'), "
        f"_indeling[{_lit(indeling['kolom'])}].str.strip()))",
        "",
        "        def _gemeentecode(waarde):",
        "            try:",
        "                return f'{int(str(waarde).strip()):04d}'",
        "            except ValueError:",
        "                return None",
        "",
        f'        _gemeente = df["{gemeentekolom}"] if "{gemeentekolom}" in df.columns '
        "else _rij.map(adressen['GEMEENTENUMMER'])",
        f'        df["{regiokolom}"] = _gemeente.map(lambda g: _regio.get(_gemeentecode(g)))',
    ]


def _duo_sentinelregels() -> list[str]:
    """Dezelfde maskering als core.sentinels.mask_sentinels in de app, met dezelfde constanten (#227)."""
    return [
        f"# DUO-sentinel -1 = {BETEKENIS}. De app sluit ze uit.",
        "# Totalen over een selectie met zulke cellen zijn een ondergrens.",
        "for kolom in df.select_dtypes('number').columns:",
        f"    if not any(h in str(kolom).upper() for h in {SIGNED_HINTS!r}):",
        f"        df[kolom] = df[kolom].mask(df[kolom].isin({list(SENTINELS)!r}))",
    ]


def _cbs_filters(args: dict) -> dict:
    """De OData-parameters van de aanroep: de bewaarde `filters`, of het compilaat van een
    gesloten selectie (#343), met de standaard die de app laadde (#653). Zonder poort: de snippet reproduceert de
    aanroep, hij keurt hem niet."""
    if (filters := args.get("filters")) is not None:
        return dict(filters)
    if (selectie := args.get("selectie")) is None:
        return {}
    if isinstance(selectie, dict):
        # De filter vraagt de API-sleutel, ook als het model de titel gaf (#1012); valt de bron uit, dan zoals gegeven.
        met_sleutels = cbs_selectie.met_sleutels(selectie, cbs._load_definitions(cbs_tabel_id(args["dataset_id"])))
        selectie = met_sleutels if isinstance(met_sleutels, dict) else selectie
    selectie, _ = cbs_standaard.toegepast(args["dataset_id"], selectie)
    compilaat = cbs_selectie.compileer(args["dataset_id"], selectie, None)
    return compilaat if isinstance(compilaat, dict) else {}


def _cbs_laadregels(args: dict) -> list[str]:
    # Dezelfde aanroep als de app (#945): `$select` met de dimensies, en de sectorselectie in de aanroep en op de rijen
    # (CH-03), met de vo-rijen als de lading ze had (`vo_context` in het recept, #879). Alleen de paginagrens niet: de
    # snippet laadt de hele selectie, en zegt het als de app afkapte.
    filters = _cbs_filters(args)
    aanroep = cbs.bronparams(args["dataset_id"], filters, vo_context=bool(args.get("vo_context")))
    filters, selectie = aanroep if not isinstance(aanroep, str) else (filters, None)
    extra = f", **{filters!r}" if filters else ""
    regels = [
        "import pandas as pd",
        "from onderwijsbronnen.cbs import data, met_labels",
        "",
        f"df = pd.DataFrame(data({_lit(args['dataset_id'])}{extra}))",
        # Dezelfde functie als de app (#1373): analysecode en filters mogen op de labels en de status rekenen.
        f"df = met_labels(df, {_lit(args['dataset_id'])})  # <dimensie>_label en Periodestatus, zoals in de app",
    ]
    if selectie:
        rijen = f"df = df[df[{selectie.dimensie!r}].str.strip().isin({sorted(selectie.codes)!r})]"
        regels.append(f"{rijen}  # alleen {selectie.deel}")
    return regels


def _rio_laadregels(args: dict) -> list[str]:
    params = {**(args.get("filters") or {}), "page": 0, "pageSize": RIO_PAGE_SIZE}
    return [
        "import pandas as pd",
        "from onderwijsbronnen.rio import fetch",
        "",
        f"df = pd.DataFrame(fetch({_lit(args['resource'])}, **{params!r}))",
    ]


def _uwv_laadregels(args: dict) -> list[str]:
    """Dezelfde tabel als get_uwv_vacatures in de store zet (#577): alle beroepenclusters van de plaats, aflopend."""
    regels = [
        "import pandas as pd",
        "from onderwijsbronnen import uwv",
        "",
        'df = uwv.load("latest", rec_type="Vacature")',
        f'df = df[df["PROVINCIE"].str.lower() == {_lit(args["provincie"].lower())}]',
    ]
    if gemeente := args.get("gemeente"):
        regels.append(f'df = df[df["GEMEENTE"].str.lower() == {_lit(gemeente.lower())}]')
    regels += [
        'df = df.groupby("BEROEPENCLUSTER", as_index=False)["AANTAL"].sum().sort_values("AANTAL", ascending=False)',
        'df = df.rename(columns={"AANTAL": "VACATURES"})',
        f'df.insert(0, "PROVINCIE", {_lit(args["provincie"])})',
    ]
    if gemeente:
        regels.append(f'df.insert(1, "GEMEENTE", {_lit(gemeente)})')
    return regels


def _vacatures_laadregels(args: dict) -> list[str]:
    """Dezelfde tabel als get_vacatures in de store zet (#1226): CBS 83599NED via de client van onderwijsbronnen, met
    dezelfde stappen als data/vacatures_cbs.py: het laatste kwartaal met cijfers en het gemiddelde van de laatste vier,
    van duizendtallen naar een aantal; een lege cel blijft leeg (geen gegevens), nooit 0. Landelijk (#1390) is de regio
    Nederland (NL01) en laadt het filter van de lader ook die rij; een provincie houdt het filter op de provincies."""
    sectie = args.get("sectie")
    landelijk = args["provincie"] == vacatures_cbs.LANDELIJK
    regiotitel = args["provincie"] if landelijk else args["provincie"] + " (PV)"
    regiofilter = vacatures_cbs.LAADFILTER if landelijk else vacatures_cbs.FILTER
    keuze = f"code == {_lit(sectie)}" if sectie else "len(code) == 1"
    n = vacatures_cbs.GEMIDDELD_OVER
    return [
        "import pandas as pd",
        "from onderwijsbronnen.cbs import client",
        "",
        f"# CBS {vacatures_cbs.DATASET} {_lit(vacatures_cbs.TITEL)} ({vacatures_cbs.LICENTIE}), {vacatures_cbs.STATLINE_URL}",
        f"dataset = {_lit(vacatures_cbs.DATASET)}",
        f'regio = next(k for k, t in client.dimension(dataset, "RegioS").items() if t == {_lit(regiotitel)})',
        'titels = client.dimension(dataset, "BedrijfstakkenBranchesSBI2008")',
        "perioden = [",
        '    (str(r["Key"]).strip(), str(r["Title"]).strip(), str(r.get("Status") or "").strip() == "Voorlopig")',
        '    for r in client.get(dataset, "Perioden")',
        "]",
        "cellen = [",
        "    r",
        f'    for r in client.data(dataset, **{{"$filter": {_lit(regiofilter)}}})',
        '    if r.get("OpenstaandeVacatures_1") is not None',
        "]",
        "# Het laatste kwartaal met cijfers (voor elke provincie hetzelfde) en de kwartalen van het gemiddelde.",
        'met_cijfers = {r["Perioden"] for r in cellen}',
        "laatste = max(i for i, p in enumerate(perioden) if p[0] in met_cijfers)",
        f"venster = perioden[max(laatste - {n - 1}, 0) : laatste + 1]",
        f"venster = venster if len(venster) == {n} else []",
        'waarde = {(r["BedrijfstakkenBranchesSBI2008"], r["Perioden"]): float(r["OpenstaandeVacatures_1"]) for r in cellen if r["RegioS"] == regio}',
        "",
        "",
        "def aantal(sbi, kwartalen):",
        "    # In duizendtallen; een kwartaal zonder cijfer maakt het gemiddelde 'geen gegevens'.",
        "    getallen = [waarde.get((sbi, p[0])) for p in kwartalen]",
        "    if not getallen or any(g is None for g in getallen):",
        "        return None",
        "    return round(sum(getallen) / len(getallen) * 1000)",
        "",
        "",
        "def periode(kwartalen):",
        "    if not kwartalen:",
        '        return ""',
        '    return kwartalen[0][1] if len(kwartalen) == 1 else f"{kwartalen[0][1]} t/m {kwartalen[-1][1]}"',
        "",
        "",
        'codes = {k: t.split(" ", 1)[0] for k, t in titels.items()}',
        f'gekozen = [k for k, code in codes.items() if code == "A-U"] + [k for k, code in codes.items() if code != "A-U" and {keuze}]',
        "rijen = [",
        "    {",
        f'        "PROVINCIE": {_lit(args["provincie"])},',
        '        "SECTIE": titels[sbi],',
        '        "MAAT": maat,',
        '        "Perioden": periode(kwartalen),',
        '        "Periodestatus": ("Voorlopig" if any(p[2] for p in kwartalen) else "Definitief") if kwartalen else None,',
        '        "VACATURES": aantal(sbi, kwartalen),',
        "    }",
        "    for sbi in gekozen",
        f"    for maat, kwartalen in (({_lit(vacatures.LAATSTE_KWARTAAL)}, [perioden[laatste]]), ({_lit(vacatures.GEMIDDELDE)}, venster))",
        "]",
        "df = pd.DataFrame(rijen)",
        'df["VACATURES"] = df["VACATURES"].astype("Int64")',
    ]


def _ontstane_vacatures_laadregels(args: dict) -> list[str]:
    """Dezelfde tabel als get_ontstane_vacatures in de store zet (#1227): CBS 85081NED via de client van
    onderwijsbronnen, met de eenheid uit de metadata, alle economische activiteiten en de beroepen die de app koos."""
    niveau, beroep = args.get("niveau", vacatures_ontstaan.SEGMENT), args.get("beroep")
    if beroep is None:
        keuze = f"niveau(t) == {_lit(niveau)}"
    elif len(beroep) == 2 and niveau == vacatures_ontstaan.SEGMENT:
        keuze = f'code(t) == {_lit(beroep)} or (niveau(t) == "segment" and code(t)[:2] == {_lit(beroep)})'
    else:
        keuze = f"code(t) == {_lit(beroep)}"
    return [
        "import re",
        "",
        "import pandas as pd",
        "from onderwijsbronnen.cbs import client",
        "",
        f"# CBS {vacatures_ontstaan.DATASET} {_lit(vacatures_ontstaan.TITEL)} ({vacatures_ontstaan.LICENTIE}), "
        f"{vacatures_ontstaan.STATLINE_URL}",
        f"dataset = {_lit(vacatures_ontstaan.DATASET)}",
        "# De eenheid uit de metadata van de tabel: x 1 000 is een aantal in duizendtallen.",
        "eenheid = next(",
        f'    str(p.get("Unit") or "").strip() for p in client.properties(dataset) if str(p.get("Key") or "").strip() == {_lit(vacatures_ontstaan.MEETWAARDE)}',
        ")",
        f'factor = {vacatures_ontstaan.EENHEDEN!r}[re.sub(r"\\s+", "", eenheid).lower()]',
        "jaren = [",
        '    (str(r["Key"]).strip(), str(r["Title"]).strip(), "voorlopig" in str(r.get("Status") or "").lower())',
        '    for r in client.get(dataset, "Perioden")',
        "]",
        "waarde = {",
        f'    (r["Beroepenindeling"], r["Perioden"]): float(r[{_lit(vacatures_ontstaan.MEETWAARDE)}])',
        f'    for r in client.data(dataset, **{{"$filter": {_lit(vacatures_ontstaan.FILTER)}}})',
        f"    if r.get({_lit(vacatures_ontstaan.MEETWAARDE)}) is not None and r.get({_lit(vacatures_ontstaan.SBI)}) == {_lit(vacatures_ontstaan.SBI_TOTAAL)}",
        "}",
        'titels = client.dimension(dataset, "Beroepenindeling")',
        "",
        "",
        "def code(titel):",
        "    # BRC 2014: twee cijfers is een beroepsklasse, drie een beroepssegment; zonder code het totaal.",
        '    gevonden = re.match(r"^(\\d{2,3})\\s+(.+)$", titel)',
        '    return gevonden[1] if gevonden else ""',
        "",
        "",
        "def niveau(titel):",
        '    return "totaal" if not code(titel) else "klasse" if len(code(titel)) == 2 else "segment"',
        "",
        "",
        'klassen = {code(t): t for t in titels.values() if niveau(t) == "klasse"}',
        f'gekozen = [k for k, t in titels.items() if niveau(t) == "totaal" or {keuze}]',
        "rijen = [",
        "    {",
        '        "BEROEP": titels[k],',
        '        "NIVEAU": niveau(titels[k]),',
        '        "KLASSE": klassen.get(code(titels[k])[:2]) if niveau(titels[k]) == "segment" else None,',
        '        "Perioden": jaar,',
        '        "Periodestatus": "Voorlopig" if voorlopig else "Definitief",',
        '        "ONTSTANE_VACATURES": None if (cel := waarde.get((k, sleutel))) is None else round(cel * factor),',
        "    }",
        "    for k in gekozen",
        "    for sleutel, jaar, voorlopig in jaren",
        "]",
        "df = pd.DataFrame(rijen)",
        'df["ONTSTANE_VACATURES"] = df["ONTSTANE_VACATURES"].astype("Int64")',
    ]


def _roa_ho_regels(onderdeel: str) -> list[str]:
    """De ROA-rijen bij een DUO-onderdeel (#745): de ho-niveaus, de categorieën uit de koppeltabel van de app en de
    opleidingstypen; die van een subsector zonder eigen type via de ONR2019-code in `waarde` (subsector 32120, typen
    32121-32129)."""
    lagen = {k: v.strip() for k, v in arbeidsmarkt.ROA_AGGREGATIE.items()}
    koppelingen = roa_koppeling.KOPPELING[onderdeel].values()
    laag = dict.fromkeys(arbeidsmarkt.ROA_NIVEAUS["ho"], lagen["niveau"])
    laag |= {k.categorie: lagen[str(k.laag)] for k in koppelingen if k.categorie}
    laag |= {k.opleidingstype: lagen["type"] for k in koppelingen if k.opleidingstype}
    onderverdeeld = [k.categorie for k in koppelingen if k.laag == "subsector" and not k.opleidingstype]
    return [
        f"# De app koppelt het DUO-onderdeel {onderdeel} met een vaste tabel aan deze ROA-categorieën "
        "(data/roa_koppeling.py).",
        f"laag = {laag!r}",
        'lagen = df["aggregatieniveau"].str.strip()',
        "code = pd.to_numeric(df['waarde'], errors='coerce') // 10",
        f'subsectoren = code[(lagen == {_lit(lagen["subsector"])}) & df["detailniveau"].isin({onderverdeeld!r})]',
        f'df = df[(df["detailniveau"].map(laag) == lagen) | ((lagen == {_lit(lagen["type"])}) & code.isin(subsectoren))]',
    ]


def _roa_laadregels(args: dict) -> list[str]:
    """De ROA-rijen achter get_roa_benchmark (#577): de regio (of landelijk) voor schoolverlaters en prognose.

    De app neemt per onderdeel de regio en valt terug op Nederland als ROA daar geen cijfers heeft;
    die keuze staat als commentaar, de rijen van beide staan in `df`.
    """
    regio = args.get("regio") or "Nederland"
    sleutel = arbeidsmarkt.roa_naamsleutel(regio)
    niveau = arbeidsmarkt.ROA_AGGREGATIE["niveau"]
    if sector := args.get("sector"):
        # Dezelfde laag als de tool: voor het mbo ook een subsector of opleidingstype (#1500).
        regionaam = arbeidsmarkt.roa_regio(regio) or arbeidsmarkt.ROA_LANDELIJK
        lagen = arbeidsmarkt.roa_sectorlagen(sector) or ("sector",)
        niveau = arbeidsmarkt.ROA_AGGREGATIE[arbeidsmarkt.roa_categorielaag(lagen, regionaam)].strip()
    # Hetzelfde bestand als de app: de editie die de catalogus de nieuwste noemt, of de pin (#1091).
    bestand = arbeidsmarkt.roa_bestand()
    regels = [
        "import pandas as pd",
        "from onderwijsbronnen import roa",
        "",
        f"# ROA AIS 2030, editie {bestand.editie}: het bestand dat de app laadt.",
        f'df = roa.load("ais2030", {_lit(bestand.resource)})',
        # De regio ongeacht hoofdletters, koppeltekens en spaties, zoals de app hem zoekt (#1615).
        r'regio = df["regionaam"].str.casefold().str.replace(r"[-_\u2010\u2013]", " ", regex=True).str.split().str.join(" ")',
        f'df = df[regio.isin([{_lit(sleutel)}, "nederland", "provincie " + {_lit(sleutel)}])]',
    ]
    if onderdeel := args.get("onderdeel"):
        regels += _roa_ho_regels(onderdeel)
    else:
        regels.append(f'df = df[df["aggregatieniveau"].str.strip() == {_lit(niveau)}]')
    if sector:
        regels.append(f'df = df[df["detailniveau"] == {_lit(sector)}]')
    regels += [
        'df = df[["thema", "regionaam", "detailniveau", "onderwerp", "perc", "aantal", "typering", "versie"]]',
        "# De app neemt per onderdeel (schoolverlaters, prognose) de regio en valt terug op Nederland als ROA daar geen cijfers heeft.",
    ]
    return regels


def _wopi_jaarfilter(args: dict) -> list[str]:
    """Eén jaar, of de reeks vanaf de breuk in de reeks: met GEZO vanaf 2006, vast/tijdelijk vanaf 2003 (#936)."""
    if not args.get("reeks"):
        return [f'df = df[df["jaar"] == {args["jaar"]!r}]']
    grenzen = [wo_personeel.GEZO_VANAF] * (args["gezo"] == "incl")
    grenzen += [wo_personeel.AANSTELLING_VANAF] * (args["uitsplitsing"] == "vast_tijdelijk")
    return [f'df = df[df["jaar"] >= {max(grenzen)}]  # de reeks begint na de breuk'] if grenzen else []


def _wopi_laadregels(args: dict) -> list[str]:
    """Dezelfde stappen als `wo_personeel.reken` en `wo_personeel.tabel` (#936, #956), op `unl.load`, met de laadaanroep
    van de tabel in de store: de BRIN (of landelijk) en één jaar of de reeks."""
    maat, tabel = ("fte", "functie") if args["eenheid"] == "fte" else ("personen", "personen")
    gezo, uitsplitsing = _lit(args["gezo"]), args["uitsplitsing"]
    selectie = _wopi_jaarfilter(args)
    if args["instelling"] != "landelijk":
        selectie.append(f'df = df[df["brin"] == {_lit(args["instelling"])}]')
    regels = [
        "import pandas as pd",
        "from onderwijsbronnen import unl",
        "",
        "# Totalen zijn sommen over de records van de draaitabellen, nooit over een rij 'Totaal'.",
        f"df = unl.load({_lit(tabel)}, gezo={gezo})",
        *selectie,
        f'uit = df.groupby("jaar")[{_lit(maat)}].sum().rename("totaal").to_frame()',
    ]
    if uitsplitsing == "wp_obp":
        regels += [
            'groep = df["functie"].eq("OBP").map({True: "obp", False: "wetenschappelijk_personeel"})',
            f'uit = uit.join(df.groupby(["jaar", groep])[{_lit(maat)}].sum().unstack(fill_value=0))',
        ]
    elif kolom := wo_personeel.KOLOM.get(uitsplitsing):
        regels.append(f'uit = uit.join(df.groupby(["jaar", {_lit(kolom)}])[{_lit(maat)}].sum().unstack(fill_value=0))')
    elif uitsplitsing == "geslacht":
        regels += [
            "# Het totaal staat al in `uit`; de vrouwen komen uit een eigen tabel van dezelfde variant.",
            f'df = unl.load({_lit(tabel)}, gezo={gezo}, geslacht="vrouwen")',
            *selectie,
            f'uit["vrouwen"] = df.groupby("jaar")[{_lit(maat)}].sum()',
            'uit["vrouwen"] = uit["vrouwen"].fillna(0)',
            'uit["aandeel_vrouwen_procent"] = (100 * uit["vrouwen"] / uit["totaal"]).round(1)',
        ]
    afronden = "round(2)" if maat == "fte" else "astype(int)"
    regels += [
        "df = uit.fillna(0).reset_index()",
        'waarden = [k for k in df.columns if k not in ("jaar", "aandeel_vrouwen_procent")]',
        f"df[waarden] = df[waarden].{afronden}",
    ]
    if uitsplitsing == "vast_tijdelijk":
        regels += [
            "# Het aandeel tijdelijk is berekend over vast plus tijdelijk, zonder de restpost 'onbekend'.",
            'bekend = df.get("vast", 0) + df.get("tijdelijk", 0)',
            'df["aandeel_tijdelijk_procent"] = (100 * df.get("tijdelijk", 0) / bekend).round(1)',
        ]
    regels.append("# De selectie als kolommen, zoals de app de tabel bewaart en exporteert.")
    return regels + [
        f"df.insert({plek}, {_lit(kolom)}, {_lit(args[kolom])})"
        for plek, kolom in enumerate(("instelling", "eenheid", "gezo"))
    ]


def _financien_laadregels(args: dict) -> list[str]:
    """Het overzicht van DUO's verantwoording uit XBRL (#935, #956), met dezelfde pakketfunctie als de tool en de
    bestuurssleutel waartoe de app de vraag herleidde (een bestuur, of één eenheid van bestuur 40833)."""
    return [
        "import pandas as pd",
        "from onderwijsbronnen.duo import financien",
        "",
        "# De nieuwste editie van DUO's verantwoording uit XBRL: variant standaard, alleen mbo, hbo en wo.",
        "f = financien.laad()",
        f"df = pd.DataFrame(financien.overzicht(f, {_lit(args['instelling_of_bestuur'])}))",
        "# Kengetallen als fractie, zoals DUO ze geeft (rentabiliteit 0.02 = 2 %). De kolommen *_sector zijn het",
        "# gewogen sectorcijfer van de Inspectie; de signaleringswaarden zijn die van de Inspectie (2024).",
    ]


def _skdb_laadregels(args: dict, lading: tuple[str, str] | None = None) -> list[str]:
    """De Studiekeuzedatabase (#957): dezelfde pakketfunctie als de tool (`studiekeuze.pakketaanroep`), op de export van
    vandaag, met de BRIN- en opleidingscode waartoe de app de vraag herleidde. De sleutel komt uit de omgeving, nooit
    uit de snippet.

    LCSK levert alleen de export van vandaag, dus de snippet leest live (#981). Met de `lading` van de app (peilmoment en
    sha256 uit de store) noemt de kop welke export de app las, en waarschuwt de snippet als hij een andere leest: dan
    kunnen de cijfers afwijken van wat de app toonde."""
    functie, kwargs = studiekeuze.pakketaanroep(args)
    argumenten = "".join(f", {naam}={_lit(waarde)}" for naam, waarde in kwargs.items())
    sleutel = f"de sleutel komt uit {_lit('STUDIEKEUZEDATABASE_API_KEY')} (eigen sleutel van LCSK)"
    if lading is None:
        kop, controle = [f"# De export van vandaag; {sleutel}."], []
    else:
        beschrijving, sha256 = lading
        kop = [
            f"# De app las de export van LCSK met {beschrijving},",
            f"# sha256 {sha256}.",
            "# Deze code leest de export van vandaag; een andere hash is een andere export.",
            f"# {sleutel[0].upper()}{sleutel[1:]}.",
        ]
        controle = [
            f"if export.herkomst.sha256 != {_lit(sha256)}:",
            '    print(f"Let op: een andere export dan de app las (versie {export.herkomst.versie} van '
            '{export.herkomst.datum}); de cijfers kunnen afwijken.")',
        ]
    return [
        "import pandas as pd",
        "from onderwijsbronnen import skdb",
        "",
        *kop,
        "export = skdb.lees(*skdb.haal_op())",
        *controle,
        f"df = pd.DataFrame(skdb.{functie}(export{argumenten}))",
        f"# {studiekeuze.skdb.VERPLICHTE_ZIN} ({studiekeuze.skdb.DOCUMENTATIE})",
    ]


_LAADREGELS = {
    "get_duo_data": _duo_laadregels,
    "get_cbs_data": _cbs_laadregels,
    "get_rio_data": _rio_laadregels,
    "get_uwv_vacatures": _uwv_laadregels,
    TOOL_GET_VACATURES: _vacatures_laadregels,
    TOOL_GET_ONTSTANE_VACATURES: _ontstane_vacatures_laadregels,
    "get_roa_benchmark": _roa_laadregels,
    TOOL_GET_WO_PERSONEEL: _wopi_laadregels,
    TOOL_GET_BESTUURSFINANCIEN: _financien_laadregels,
    TOOL_GET_STUDIEKEUZE: _skdb_laadregels,
}


def _bron_van_key(data_key: str) -> tuple[str, dict] | None:
    """De laadaanroep voor een key zonder bewaarde metadata, als de key hem ondubbelzinnig bevat."""
    soort, _, rest = data_key.partition(":")
    if soort == "duo" and rest.count(":") >= 1:
        dataset_id, resource = rest.split(":", 1)
        return "get_duo_data", {"dataset_id": dataset_id, "resource": resource}
    if soort == "cbs" and rest and ":" not in rest:
        return "get_cbs_data", {"dataset_id": rest}
    if soort == "rio" and rest and ":" not in rest:
        return "get_rio_data", {"resource": rest}
    return None


def _afgeleide_regels(data_key: str) -> list[str]:
    """Een selectie of analyse-uitkomst als rijen: alleen als de keten niet bekend is (#624)."""
    df = store.get(data_key)
    if df is not None and len(df) <= _MAX_INLINE_RIJEN:
        records = json.loads(df.to_json(orient="records", force_ascii=False))
        return [
            "import pandas as pd",
            "",
            f"df = pd.DataFrame({records!r})  # kopie van een eerdere stap: de keten is onbekend, "
            "deze waarden groeien niet mee met de bron",
        ]
    return []


def _stapregels(recept: object, recept_van: Receptbron | None, stappen: int, known=None) -> list[str] | None:
    """De stappen van de aanroep die deze key opleverde: eerst de ouder, dan deze stap (#624).

    Uit het recept dat de sessie bijhoudt (#472), niet uit de argumenten van de huidige
    aanroep: de grafiek of KPI noemt alleen de key. Zonder bruikbaar recept keert dit
    terug en bakt _afgeleide_regels de rijen in.
    """
    if not isinstance(recept, dict) or stappen >= _MAX_KETEN:
        return None
    tool, args = recept.get("tool"), recept.get("args")
    if not isinstance(args, dict):
        return None
    ouder = recept.get("afgeleid_van")
    if tool == TOOL_QUERY_DATA and isinstance(ouder, str):
        return [*_laadregels(ouder, recept_van, stappen + 1), *_query_stappen(_met_locatiecodes(args, known))]
    if tool == TOOL_RUN_ANALYSIS and isinstance(ouder, str) and isinstance(code := args.get("code"), str):
        # Het script staat alleen in het geheugen van de sessie (agent.recepten.van_session), nooit in de database.
        ouderregels = _laadregels(ouder, recept_van, stappen + 1)
        return [
            *ouderregels,
            *_analyse_regels(code, ouderregels, recept_van, stappen + 1),
            "",
            "df = pd.DataFrame(result)  # de uitkomst van deze berekening is de tabel van de volgende stap",
        ]
    if tool == TOOL_GET_MAAT:
        # Het recept van een vaste maat laadt en selecteert zelf (#188), zoals herlaad._hermaat.
        regels, fout = _maat_regels(args)
        return None if fout else regels
    return None


def _recept_laad(recept: object) -> tuple[str, dict] | None:
    """De laadaanroep uit een recept ({laad: [tool, args]}, #472); niets als die er niet is."""
    laad = recept.get("laad") if isinstance(recept, dict) else None
    tool, args = laad if isinstance(laad, list | tuple) and len(laad) == 2 else (None, None)
    return (tool, args) if isinstance(tool, str) and isinstance(args, dict) and tool in _LAADREGELS else None


def _met_geldig_op(laad: tuple[str, dict], known) -> tuple[dict]:
    """De argumenten van een RIO-laadaanroep met de dag waarop de app bevroeg (`datumGeldigOp`, #718): zo haalt de
    snippet dezelfde stand op, ook als het register intussen is veranderd. Een eigen datum van de gebruiker blijft."""
    tool, args = laad
    filters = args.get("filters") or {}
    if tool != "get_rio_data" or known is None or not known.geldig_op or "datumGeldigOp" in filters:
        return (args,)
    return ({**args, "filters": {**filters, "datumGeldigOp": known.geldig_op}},)


def _rio_zonder_peildag(laad: tuple[str, dict], known) -> list[str]:
    """Een RIO-resource zonder `datumGeldigOp` kan geen vaste stand opvragen: de snippet zegt dat (#718)."""
    if (
        laad[0] != "get_rio_data"
        or known is None
        or known.geldig_op
        or "datumGeldigOp" in (laad[1].get("filters") or {})
    ):
        return []
    return [
        "# NB: deze RIO-resource kent geen datumGeldigOp: deze code geeft de stand van het moment van draaien,",
        "# dus de uitkomst kan afwijken van wat de app toonde.",
    ]


def _skdb_lading(laad: tuple[str, dict], known) -> dict:
    """De lading die de app las, voor de kop van een SKDB-snippet (#981); leeg bij een andere bron of zonder lading."""
    if laad[0] != TOOL_GET_STUDIEKEUZE or (gevonden := studiekeuze.lading(known)) is None:
        return {}
    return {"lading": gevonden}


def _laadregels(data_key: str, recept_van: Receptbron | None = None, stappen: int = 0) -> list[str]:
    """Regels die `df` zetten voor een key, zonder `store`."""
    if (regels := _bekende_laadregels(data_key, recept_van, stappen)) is not None:
        return regels
    return [
        "import pandas as pd",
        "",
        f"# Geen laadstap bekend voor {data_key!r}: laad de data met de tool waarmee hij is opgehaald.",
        "df = pd.DataFrame()",
    ]


def _bekende_laadregels(data_key: str, recept_van: Receptbron | None, stappen: int) -> list[str] | None:
    """De regels die `df` zetten uit het recept, de keten of de laadaanroep van de key; None als geen daarvan bekend is."""
    recept = recept_van(data_key) if recept_van else None
    known = store.meta(data_key)
    if (stap := _stapregels(recept, recept_van, stappen, known)) is not None:
        return stap
    if known and known.afgeleid_van:
        if inline := _afgeleide_regels(data_key):
            return inline
        root = data_key
        while (parent := store.meta(root)) and parent.afgeleid_van:
            root = parent.afgeleid_van
        return [
            *_laadregels(root, recept_van, stappen + 1),
            "# NB: de keten van deze selectie is niet bekend en er zijn meer rijen dan in de snippet passen:",
            "# deze code laadt de hele bron, dus de uitkomst kan afwijken van wat de app toonde.",
        ]
    laad = known.laad if known and known.laad else _recept_laad(recept) or _bron_van_key(data_key)
    if laad:
        regels = _LAADREGELS[laad[0]](*_met_geldig_op(laad, known), **_skdb_lading(laad, known))
        return [*regels, *_rio_zonder_peildag(laad, known)]
    return None


_VERGELIJKING = {"gte": ">=", "lte": "<="}


def _filterregel(key: str, val) -> str:
    """Eén filter met de semantiek van query._apply_filters (#227).

    Gelijkheid zonder hoofdletters op de tekstvorm, zodat "2025" ook een int-kolom
    raakt; een bereik numeriek als de grens een getal is, anders op tekst.
    """
    col, op = parse_filter_key(key)
    if op in ("eq", "in"):
        vals = [str(v).lower() for v in (val if isinstance(val, list) else [val])]
        if all(v.isdigit() for v in vals):
            # Codes als tekst met voorloopnul ('0363' voor 363, #542): eerst exact, anders zonder voorloopnullen.
            kaal = [v.lstrip("0") or "0" for v in vals]
            return "\n".join(
                [
                    f"_kolom = df[{col!r}].astype(str)",
                    f"_exact = _kolom.str.lower().isin({vals!r})",
                    f"df = df[_exact] if _exact.any() else df[_kolom.str.isdigit() & _kolom.str.lstrip('0').replace('', '0').isin({kaal!r})]",
                ]
            )
        return f"df = df[df[{col!r}].astype(str).str.lower().isin({vals!r})]"
    teken = _VERGELIJKING[op]
    try:
        grens = float(val)
    except (TypeError, ValueError):
        return f"df = df[df[{col!r}].astype(str).str.lower() {teken} {str(val).lower()!r}]"
    return f'df = df[pd.to_numeric(df[{col!r}], errors="coerce") {teken} {grens!r}]'


_SOM_OF_LEEG = "lambda s: s.sum(min_count=1)"


def _teller(kolom: str) -> str:
    return f"_teller_{kolom}"


def _noemer(kolom: str) -> str:
    return f"_noemer_{kolom}"


def _aggregatiefuncties(aggregate: dict, gewogen: dict[str, str]) -> str:
    """Het agg-argument als code: een som zonder één waarde blijft leeg, zoals in query (#394); een gewogen
    gemiddelde telt teller en noemer per groep op (#1017)."""
    delen = []
    for kolom, fn in aggregate.items():
        if kolom in gewogen:
            delen += [f"{_teller(kolom)!r}: {_SOM_OF_LEEG}", f"{_noemer(kolom)!r}: {_SOM_OF_LEEG}"]
        else:
            delen.append(f"{kolom!r}: " + (_SOM_OF_LEEG if fn == "sum" else repr(fn)))
    return "{" + ", ".join(delen) + "}"


def _gewogen_voorregels(gewogen: dict[str, str]) -> list[str]:
    """Teller (waarde * gewicht) en noemer (gewicht) per rij, alleen waar beide een getal zijn (#1017)."""
    lines: list[str] = []
    for kolom, gewicht in gewogen.items():
        lines += [
            f"# Gewogen gemiddelde van {kolom!r} naar {gewicht!r}: som(waarde × gewicht) / som(gewicht) per groep.",
            "# Een rij zonder waarde of gewicht telt in teller en noemer niet mee.",
            f'_gewicht = pd.to_numeric(df[{gewicht!r}], errors="coerce")',
            f"_beide = df[{kolom!r}].notna() & _gewicht.notna()",
            f"df[{_teller(kolom)!r}] = (df[{kolom!r}] * _gewicht).where(_beide)",
            f"df[{_noemer(kolom)!r}] = _gewicht.where(_beide)",
        ]
    return lines


def _gewogen_naregels(gewogen: dict[str, str]) -> list[str]:
    """Teller door noemer per groep; zonder bruikbare rij of met gewichtssom 0 leeg, nooit 0 (#1017)."""
    lines: list[str] = []
    for kolom in gewogen:
        lines += [
            f"_noemer = df.pop({_noemer(kolom)!r})",
            f"df[{_teller(kolom)!r}] = df[{_teller(kolom)!r}] / _noemer.where(_noemer != 0)",
        ]
    if namen := {_teller(kolom): kolom for kolom in gewogen}:
        lines.append(f"df = df.rename(columns={namen!r})")
    return lines


def _aggregatieregels(group_by: list[str], aggregate: dict, weights: dict | None = None) -> list[str]:
    """Zoals query._apply_aggregation: rekenkolommen numeriek, lege groepen houden (#227, #411)."""
    lines = [f"group_by = {group_by!r}"]
    if "STUDIEJAAR" in group_by:
        lines += [
            f'if "{STUDIEJAAR_LABEL}" in df.columns and "{STUDIEJAAR_LABEL}" not in group_by:',
            f'    group_by.append("{STUDIEJAAR_LABEL}")',
        ]
    numeriek = [kolom for kolom, fn in aggregate.items() if fn in NUMERIEKE_AGG]
    if numeriek:
        lines += [
            f"for kolom in {numeriek!r}:",
            '    df[kolom] = pd.to_numeric(df[kolom], errors="coerce")',
        ]
    gewichten = weights if isinstance(weights, dict) else {}
    gewogen = {k: gewichten[k] for k, fn in aggregate.items() if fn == GEWOGEN and isinstance(gewichten.get(k), str)}
    lines += [
        *_gewogen_voorregels(gewogen),
        f"df = df.groupby(group_by, dropna=False).agg({_aggregatiefuncties(aggregate, gewogen)}).reset_index()",
        *_gewogen_naregels(gewogen),
    ]
    return lines


def _met_locatiecodes(args: dict, known) -> dict:
    """De argumenten met de instellingen die de app via een onderwijslocatie meenam (#744): die staan niet in de
    aanroep van het model maar op de selectie die hij opleverde."""
    codes = regiolocaties.locatiecodes(known.nevenlocaties) if known else {}
    return {**args, "locatiecodes": codes} if codes else args


def _regiofilterregels(key: str, val, codes: list[str]) -> list[str]:
    """Een regiofilter zoals de app het toepast: de kolom, of een onderwijslocatie in het gebied (#744)."""
    return [
        "_voor = df",
        _filterregel(key, val),
        "# De app neemt ook de instellingen mee met een onderwijslocatie in het gebied (RIO en mbo_opleidingsaanbod).",
        f"df = _voor[_voor.index.isin(df.index) | _voor['{regiolocaties.CODEKOLOM}'].astype(str).str.strip()"
        f".isin({codes!r})]",
    ]


def _query_stappen(args: dict) -> list[str]:
    """De selectie van query_data op een bestaande `df`: filters, kolommen en aggregatie (#227, #624)."""
    lines: list[str] = []
    locatiecodes = args.get("locatiecodes") or {}
    for key, val in (args.get("filters") or {}).items():
        kolom, op = parse_filter_key(key)
        if op in ("eq", "in") and (codes := locatiecodes.get(kolom)):
            lines += _regiofilterregels(key, val, codes)
        elif op in ("eq", "in", *_VERGELIJKING):
            lines.append(_filterregel(key, val))
    if columns := args.get("columns"):
        lines.append(f"df = df[{columns!r}]")
    if (group_by := args.get("group_by")) and (aggregate := args.get("aggregate")):
        lines += _aggregatieregels(group_by, aggregate, args.get("weights"))
    return lines


def _query_data_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    lines = [*_laadregels(args.get("data_key", ""), recept_van), *_query_stappen(args)]

    # Prognoses op hele personen, zoals query_data ze teruggeeft (#247).
    lines.append("print(df.round())" if is_prognose(store.meta(args.get("data_key", ""))) else "print(df)")
    return "\n".join(lines)


_KPI_EXPRESSIES = {
    "last": "s.iloc[-1]",
    "first": "s.iloc[0]",
    "sum": "s.sum()",
    "mean": "s.mean()",
    "min": "s.min()",
    "max": "s.max()",
    "delta": "s.iloc[-1] - s.iloc[0]",
    "pct_change": "(s.iloc[-1] / s.iloc[0] - 1) * 100",
    "index": "s.iloc[-1] / s.iloc[0] * 100",
    # De grootste stap tussen twee opeenvolgende waarden (#1682), zoals tools/kpi._largest_step: het verschil zelf.
    "max_drop": "s.diff().where(lambda d: d < 0).min()",
    "max_rise": "s.diff().where(lambda d: d > 0).max()",
}


def _bereikregels(sort_column: str | None, van: int | None, tot: int | None) -> list[str]:
    """De `van`/`tot`-selectie van compute_kpi: rijen waarvan het startjaar binnen het bereik valt."""
    if not sort_column or (van is None and tot is None):
        return []
    ondergrens = "-inf" if van is None else van
    bovengrens = "inf" if tot is None else tot
    return [
        f"jaar = pd.to_numeric(df[{sort_column!r}].astype(str).str[:4], errors='coerce')",
        f"df = df[jaar.between(float('{ondergrens}'), float('{bovengrens}'))]",
    ]


def _compute_kpi_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    """Maak de KPI-berekening reproduceerbaar, zodat de gebruiker het getal kan narekenen."""
    metric = args.get("metric", "")
    expressie = _KPI_EXPRESSIES.get(metric)
    if expressie is None:
        return ""
    value_column = args.get("value_column", "")
    sort_column = args.get("sort_column")
    label = args.get("label", "")

    # Zelfstandig: de KPI laadt zijn eigen data, net als de andere snippets (#227).
    lines = [*_laadregels(args.get("data_key", ""), recept_van), "", f"# KPI: {label} ({metric})"]
    lines += _bereikregels(sort_column, args.get("van"), args.get("tot"))
    if sort_column:
        lines.append(f"df = df.sort_values({sort_column!r})")
    lines.append(f's = pd.to_numeric(df[{value_column!r}], errors="coerce").dropna()')
    lines.append(f"kpi = {expressie}")
    lines.append("print(kpi)")
    return "\n".join(lines)


def _gelezen_keys(code: str) -> tuple[str, ...]:
    """De keys die het script letterlijk met `store_get` leest, zoals de controle van run_analysis ze vindt."""
    try:
        return scriptcontrole.ontleed(code).keys
    except (scriptcontrole.Geweigerd, SyntaxError):
        return ()  # zo'n script draaide in de app niet


def _store_get_regels(keys: tuple[str, ...], recept_van: Receptbron | None, stappen: int) -> list[str]:
    """Een `store_get` zoals de sandbox hem het script geeft (#1372): per gelezen key zijn eigen laadstap.

    De laadregels staan in de functie, zodat een tabel die zelf een berekening met `store_get` is, haar eigen `df` en
    `store_get` houdt. Is voor een key geen laadstap bekend, dan stopt het script met een melding die de key noemt.
    """
    if not keys:
        return []
    regels = ["", "def store_get(key):", '    """De tabel achter een key, geladen zoals de app hem laadde."""']
    for key in keys:
        if (laad := _bekende_laadregels(store.canoniek(key), recept_van, stappen + 1)) is None:
            continue
        regels += [f"    if key == {_lit(key)}:", textwrap.indent("\n".join(laad), " " * 8), "        return df"]
    regels.append(
        '    raise SystemExit(f"Geen laadstap bekend voor store_get({key!r}): laad die tabel met de tool waarmee hij '
        'is opgehaald.")'
    )
    return [*regels, ""]


def _analyse_regels(code: str, eerder: list[str], recept_van: Receptbron | None = None, stappen: int = 0) -> list[str]:
    """Het script van een eigen berekening met zijn imports en de tabellen die het met `store_get` leest (#1372); de
    imports niet dubbel na een eerdere berekening in de keten."""
    imports = [regel for regel in ["import pandas as pd", *_ANALYSE_IMPORTS] if regel not in eerder]
    return [*imports, *_store_get_regels(_gelezen_keys(code), recept_van, stappen), "", code]


def _zet_result(code: str) -> bool:
    """Zet het script `result`? Een script dat alleen `figure` zet, heeft niets om te printen."""
    try:
        boom = ast.parse(code)
    except SyntaxError:
        return False
    return any(isinstance(n, ast.Name) and n.id == "result" and isinstance(n.ctx, ast.Store) for n in ast.walk(boom))


def _run_analysis_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    """Laadstap van `df` en van elke tabel die het script met `store_get` leest, het script, en de uitkomst (#1374).

    Zonder `data_key` leest het script alleen via `store_get`: dan is er geen `df`, maar wel elke laadstap (#1372)."""
    code = args.get("code", "")
    data_key = args.get("data_key")
    laad = _laadregels(data_key, recept_van) if data_key else []
    regels = [*laad, *_analyse_regels(code, laad, recept_van)]
    # Alleen hier, niet in een keten (`_stapregels`): daar is de uitkomst de tabel van de volgende stap.
    if _zet_result(code):
        regels.append("print(result)")
    return "\n".join(regels)


def _get_duo_data_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    return "\n".join([*_duo_laadregels(args), "print(df)"])


def _get_cbs_data_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    return "\n".join([*_cbs_laadregels(args), "print(df)"])


def _get_rio_data_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    return "\n".join([*_rio_laadregels(args), "print(df)"])


def _frame_regels(args: dict, data_key: str | None, recept_van: Receptbron | None = None) -> list[str]:
    """Laadstap plus plotly-import voor een grafiek: uit de key, of uit de meegegeven rijen."""
    if data_key:
        regels = _laadregels(data_key, recept_van)
    else:
        regels = ["import pandas as pd", "", f"df = pd.DataFrame({args.get('data', [])!r})"]
    return [*regels, "import plotly.express as px", ""]


def _sankey_regels(args: dict, title: str) -> list[str]:
    """De sankey zoals create_plot hem tekent (#995): alleen stromen boven 0, eerst de herkomsten en dan de
    bestemmingen als knopen, elk van groot naar klein."""
    bron, doel, aantal = (_lit(args.get(k) or k) for k in ("source", "target", "value"))
    return [
        "import plotly.graph_objects as go",
        "",
        "# Een rij met een aantal boven 0, een herkomst en een bestemming is een stroom.",
        f"df = df[(df[{aantal}] > 0) & df[{bron}].notna() & df[{doel}].notna()]",
        f"bronnen = df.groupby({bron})[{aantal}].sum().sort_values(ascending=False).index.tolist()",
        f"doelen = df.groupby({doel})[{aantal}].sum().sort_values(ascending=False).index.tolist()",
        "fig = go.Figure(",
        "    go.Sankey(",
        '        node={"label": [str(naam) for naam in bronnen + doelen]},',
        "        link={",
        f'            "source": [bronnen.index(b) for b in df[{bron}]],',
        f'            "target": [len(bronnen) + doelen.index(d) for d in df[{doel}]],',
        f'            "value": df[{aantal}].tolist(),',
        "        },",
        "    )",
        ")",
        f'fig.update_layout(title={_lit(title)}, separators=",.")',
    ]


def _create_plot_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    if args.get("chart_type") == "sankey":
        data_key = args.get("data_key")
        regels = _frame_regels(args, data_key, recept_van) + _sankey_regels(args, schone_titel(args.get("title", "")))
        return "\n".join([*regels, "fig.show()"])
    x = args.get("x", "x")
    y = args.get("y", "y")
    title = schone_titel(args.get("title", ""))
    color_by = args.get("color_by")
    data_key = args.get("data_key")

    lines = _frame_regels(args, data_key, recept_van)

    df = store.get(data_key) if data_key else None
    rows = df.to_dict(orient="records") if df is not None else args.get("data") or []
    chart_type = resolve_chart_type(rows, args.get("chart_type", "auto"), x, color_by, args.get("is_share", False))
    # Op de x-kolom zelf kleurt create_plot per staaf zonder legenda; px zou er een legenda van maken.
    color_arg = f', color="{color_by}"' if color_by and color_by != x else ""
    vanaf_nul = chart_type != "pie" and waardeas_vanaf_nul(chart_type, y, data_key, args.get("y_vanaf_nul"))
    if chart_type == "pie":
        lines.append(f'fig = px.pie(df, names="{x}", values="{y}", title="{title}")')
    elif chart_type == "bar" and is_liggend(rows, chart_type, x, data_key):
        lines.append(f'fig = px.bar(df, x="{y}", y="{x}", orientation="h", title="{title}"{color_arg})')
        lines.append('fig.update_yaxes(autorange="reversed")')
        if vanaf_nul:
            lines.append('fig.update_xaxes(rangemode="tozero")')
    else:
        px_func = {"line": "px.line", "scatter": "px.scatter", "histogram": "px.histogram"}.get(chart_type, "px.bar")
        lines.append(f'fig = {px_func}(df, x="{x}", y="{y}", title="{title}"{color_arg})')
        if vanaf_nul:
            lines.append('fig.update_yaxes(rangemode="tozero")')
    lines.append("fig.show()")
    return "\n".join(lines)


# Het recept vertaalt locaties zoals tools/kaartlocaties.py: een code, een naam in elke spelling, en per niveau
# wat DUO erbij schrijft. Het kan `tools` niet importeren (het draait buiten de app), dus staat de regel hier.
_KAART_VERTALING = [
    "def sleutel(naam):",
    '    tekst = str(naam).replace("’", "\'").casefold().replace(".", "")',
    '    return re.sub(r"\\s+", " ", tekst).strip().lstrip("\'")',
    "",
    "",
    'ids = {f["id"] for f in geojson["features"]}',
    "namen, kort = {}, {}",
    'for f in geojson["features"]:',
    '    naam = sleutel(f["properties"]["statnaam"])',
    '    namen.setdefault(naam, f["id"])',
    '    kort.setdefault(re.sub(r"\\s*\\([^)]*\\)$", "", naam), []).append(f["id"])',
    "# HENGELO voor Hengelo (O.): alleen als één gebied zo heet.",
    "namen = {**{k: v[0] for k, v in kort.items() if len(v) == 1}, **namen}",
]
_KAART_PROVINCIE = ['namen.setdefault("friesland", namen.get("fryslân"))  # DUO schrijft Friesland']
_KAART_GEMEENTENUMMER = [
    "    try:  # DUO schrijft het gemeentenummer: 344 of '344.0'",
    '        nummer = f"GM{int(float(tekst)):04d}"',
    "    except ValueError:",
    "        return None",
    "    return nummer if nummer in ids else None",
]


def _kaartcode_regels(niveau: str) -> list[str]:
    """`kaartcode(waarde)`: de feature-id van een code of naam, of None als de kaart hem niet kent."""
    regels = ["", "", "def kaartcode(waarde):", "    tekst = str(waarde).strip()"]
    regels += ["    if tekst.upper() in ids:", "        return tekst.upper()"]
    regels += ["    if sleutel(tekst) in namen:", "        return namen[sleutel(tekst)]"]
    regels += _KAART_GEMEENTENUMMER if niveau == "gemeente" else ["    return None"]
    return regels


def _create_choropleth_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    """De kaart zoals de app hem tekent: de GeoJSON van het niveau, locaties naar feature-id, dezelfde opmaak (#630)."""
    location_col = args.get("location_col", "")
    value_col = args.get("value_col", "")
    title = schone_titel(args.get("title", ""))
    data_key = args.get("data_key")
    # Het recept draait zonder tools: de kleurenbalktitel van de app staat er letterlijk in (#640).
    labels = {value_col: kaartlabel(value_col, store.meta(data_key) if data_key else None)}
    level = args.get("level")
    niveau = level if isinstance(level, str) and level in GEOJSON_URLS else "provincie"
    opmaak = ", ".join(f"{naam}={waarde!r}" for naam, waarde in KAART_OPTIES.items())

    lines = _frame_regels(args, data_key, recept_van)
    lines += ["import json", "import re", "import urllib.request", ""]
    lines += ["# De kaart tekent op CBS-gebiedscodes (PV26, GM0344, CR17); namen gaan er hieronder naartoe.", ""]
    lines += [f"GEOJSON = {GEOJSON_URLS[niveau]!r}", "with urllib.request.urlopen(GEOJSON, timeout=15) as resp:"]
    lines += ["    geojson = json.loads(resp.read())", "", ""]
    lines += _KAART_VERTALING
    lines += _KAART_PROVINCIE if niveau == "provincie" else []
    lines += _kaartcode_regels(niveau)
    lines += ["", ""]
    lines += [f'df["kaartcode"] = df[{location_col!r}].map(kaartcode)']
    lines += ['if df["kaartcode"].isna().any():']
    lines += [
        f'    print("Niet op de kaart:", sorted(df.loc[df["kaartcode"].isna(), {location_col!r}].astype(str).unique()))'
    ]
    lines += ['df = df[df["kaartcode"].notna()]']
    lines += ["# Een tik op een gebied toont de naam uit de GeoJSON, ook als de data codes heeft."]
    lines += [
        'df["kaartnaam"] = df["kaartcode"].map({f["id"]: f["properties"]["statnaam"] for f in geojson["features"]})'
    ]
    lines += [
        f'fig = px.choropleth_map(df, geojson=geojson, locations="kaartcode", featureidkey="id", '
        f'hover_name="kaartnaam", hover_data={{"kaartcode": False}}, color={value_col!r}, labels={labels!r}, '
        f"{opmaak}, title={title!r})",
        f"fig.update_traces(hovertemplate={kaart_hoverlabel(labels[value_col])!r})",
        "fig.update_layout(" + ", ".join(f"{naam}={waarde!r}" for naam, waarde in KAART_GETALLEN.items()) + ")",
        "fig.show()",
    ]
    return "\n".join(lines)


def _maat_regels(args: dict) -> tuple[list[str], str | None]:
    """De regels van een vaste maat zonder `print`: laden, filteren, per studiejaar optellen (#188, #624).

    Retourneert (regels, foutmelding); bij een melding zijn de regels leeg. Zonder print
    kan het recept van een eerdere KPI of grafiek dezelfde regels herhalen (#624).
    """
    p = maten.plan(
        args.get("maat"),
        args.get("instelling"),
        args.get("sector"),
        args.get("vorm", maten.ALLE),
        args.get("schooljaren"),
        args.get("opleiding_naar_geslacht"),
    )
    if isinstance(p, str):
        return [], p
    if p.opleiding:
        return _geslachtregels(p), None
    if isinstance(p.recept, maten.CbsRecepten):
        params = cbs_selectie.compileer(p.recept.dataset, maten.selectie(p), None)
        lines = _cbs_laadregels({"dataset_id": p.recept.dataset, "filters": params if isinstance(params, dict) else {}})
        if isinstance(r := p.recept, maten.CbsSomRecept):
            # Elke andere dimensie ligt vast: per periode één rij per code, en zonder een van de codes geen som (#667).
            lines.append(f"# {r.onderwerp} = som van {r.somdimensie} {' + '.join(r.somcodes)}")
            lines.append(
                f'df = df.groupby("Perioden", as_index=False)[{r.onderwerp!r}].sum(min_count={len(r.somcodes)})'
            )
        return lines, None
    if maten.kiest_per_jaar(p):
        lines = _bestandskeuzeregels(p)
    else:
        lines = _duo_laadregels({"dataset_id": p.recept.dataset, "resource": p.bestand})
    lines += [_filterregel(key, val) for key, val in maten.filters(p).items()]
    lines += _aggregatieregels([p.recept.periodekolom], maten.aggregate(p))
    if isinstance(p.recept, maten.DuoBreedRecept):
        kolommen = list(p.recept.leerwegen[p.vorm])
        lines.append(f'df["{maten.AANTAL}"] = df[{kolommen!r}].sum(axis=1, min_count=1)')
    return lines, None


def _bestandskeuzeregels(p: maten.Plan) -> list[str]:
    """De bestandskeuze van get_maat (#1238) als script: elk bestand van de sector, per instelling en jaar één.

    Dezelfde regel als `duo_bestandskeuze.kies_rijen`: de minste onderdrukte cellen in de telkolom, dan het hoogste
    totaal zonder die cellen, dan het eerste bestand van de groep. Daarna dezelfde maskering als bij één bestand.
    """
    r = p.recept
    assert isinstance(r, maten.DuoRecept) and p.instelling is not None
    periodekolom, waardekolom = duo_bestandskeuze.TELKOLOMMEN[r.dataset]
    sleutel = [r.instellingskolom, periodekolom]
    indexen = duo_bestandskeuze.kandidaten(r.dataset, p.sector)
    return [
        "import pandas as pd",
        "from onderwijsbronnen import duo",
        "",
        f"# Bestandskeuze (#1238): {duo_bestandskeuze.KEUZEREGEL}.",
        "bestanden = {}",
        f"for index in {indexen!r}:",
        f"    deel = duo.load({_lit(r.dataset)}, index)",
        f"    bestanden[index] = deel[deel[{r.instellingskolom!r}].astype(str).isin({maten.instellingscodes(p.instelling)!r})]",
        "tellingen = []",
        "for positie, (index, deel) in enumerate(bestanden.items()):",
        f"    onderdrukt = deel[{waardekolom!r}].isin({list(SENTINELS)!r})",
        f"    telling = deel[{sleutel!r}].assign(",
        "        onderdrukt=onderdrukt.astype(int),",
        f"        totaal=deel[{waardekolom!r}].mask(onderdrukt),",
        "    )",
        f"    telling = telling.groupby({sleutel!r})[['onderdrukt', 'totaal']].sum().reset_index()",
        "    tellingen.append(telling.assign(positie=positie, index=index))",
        "keuze = pd.concat(tellingen).sort_values(['onderdrukt', 'totaal', 'positie'], ascending=[True, False, True])",
        f"keuze = keuze.drop_duplicates({sleutel!r})",
        "df = pd.concat(",
        f"    [deel.merge(keuze.loc[keuze['index'] == index, {sleutel!r}]) for index, deel in bestanden.items()],",
        "    ignore_index=True,",
        ")",
        *_duo_sentinelregels(),
        'if "STUDIEJAAR" in df.columns:',
        f'    df["{STUDIEJAAR_LABEL}"] = df["STUDIEJAAR"].map(lambda j: f"{{j}}/{{j + 1}}")',
    ]


def _geslachtregels(p: maten.Plan) -> list[str]:
    """Geslacht per opleiding (#742) als script: dezelfde regel als tools/geslacht_opleiding.py, in pandas."""
    r = p.recept
    assert isinstance(r, maten.DuoRecept) and p.bestanden is not None and p.instelling is not None and p.opleiding
    niveau, geslacht = p.bestanden
    codes = maten.instellingscodes(p.instelling)  # alle codes van de instelling (#1069)
    kolom = f'df["{r.instellingskolom}"].astype(str)'
    instelling = f"df[{kolom} == {_lit(codes[0])}]" if len(codes) == 1 else f"df[{kolom}.isin({codes!r})]"
    jaar = r.periodekolom
    lines = [
        *_duo_laadregels({"dataset_id": r.dataset, "resource": niveau}),
        f"niveau = {instelling}",
        *_duo_laadregels({"dataset_id": r.dataset, "resource": geslacht})[3:],
        f"geslacht = {instelling}",
        "# Geslacht staat in DUO niet per opleiding. Exact is de cel van het geslachtsbestand (de kolommen die beide",
        "# bestanden delen) waarin de opleiding dat jaar de enige is, zonder -1 en met hetzelfde totaal.",
        f"waarde = {_lit(r.waardekolom)}",
        "cel = [k for k in geslacht.columns if k in niveau.columns and k != waarde]",
        f"gevraagd = {_lit(p.opleiding.lower())}",
        f'code = niveau["{geslacht_opleiding.CODE}"].astype(str)',
        f'naam = niveau["{geslacht_opleiding.NAAM}"].astype(str).str.lower()',
        "if gevraagd.isdigit():",
        "    passend = code[code == gevraagd]",
        "elif (naam == gevraagd).any():",
        "    passend = code[naam == gevraagd]",
        "else:",
        "    passend = code[naam.str.contains(gevraagd, regex=False)]",
        "assert passend.nunique() == 1, sorted(set(passend))",
        "eigen = niveau[code == passend.iloc[0]]",
        "cellen = eigen[cel].drop_duplicates()",
        "in_cel, van_cel = niveau.merge(cellen, on=cel), geslacht.merge(cellen, on=cel)",
        f'enig = in_cel.groupby("{jaar}")["{geslacht_opleiding.CODE}"].nunique() == 1',
        f'zonder_min1 = eigen.groupby("{jaar}")[waarde].count().eq(eigen.groupby("{jaar}").size())',
        f'zonder_min1 &= van_cel.groupby("{jaar}")[waarde].count().eq(van_cel.groupby("{jaar}").size())',
        "per_cel = eigen.groupby(cel, dropna=False)[waarde].sum()",
        f'gelijk = per_cel.eq(van_cel.groupby(cel, dropna=False)[waarde].sum()).groupby(level="{jaar}").all()',
        "exact = (enig & zonder_min1 & gelijk).fillna(False)",
        f'df = van_cel[van_cel["{jaar}"].isin(exact[exact].index)]',
    ]
    if p.jaren:
        lines.append(f'df = df[df["{jaar}"].isin({list(p.jaren)!r})]')
    return [
        *lines,
        f'df = df.groupby(["{jaar}", "{geslacht_opleiding.GESLACHT}"], as_index=False)[waarde].sum()',
        f'df["{geslacht_opleiding.AANDEEL}"] = (100 * df[waarde] / df.groupby("{jaar}")[waarde].transform("sum")).round(1)',
    ]


def _get_maat_snippet(args: dict, recept_van: Receptbron | None = None) -> str:
    """Het recept van een vaste maat als zelfstandig script (#188)."""
    regels, fout = _maat_regels(args)
    return f"# {fout}" if fout else "\n".join([*regels, "print(df)"])


def _alleen_met_tabel(args: dict, recept_van: Receptbron | None = None) -> None:
    """get_wo_personeel, get_bestuursfinancien, get_studiekeuze (#935, #936, #957), get_uwv_vacatures en
    get_roa_benchmark (#577, #969) zetten hun tabel met laadaanroep in de store (#956): hun snippet komt uit
    `_LAADREGELS`, met de keuze van de app (BRIN, jaar, bestuurssleutel, plaats). Zonder tabel (een melding of
    weigering) is er geen snippet."""
    return None


# Een tool zonder generator maakt geen snippet: `generate` stopt hier, vóór `_LAADREGELS`.
_GENERATORS = {
    TOOL_GET_UWV_VACATURES: _alleen_met_tabel,
    TOOL_GET_VACATURES: _alleen_met_tabel,
    TOOL_GET_ONTSTANE_VACATURES: _alleen_met_tabel,
    TOOL_GET_ROA_BENCHMARK: _alleen_met_tabel,
    TOOL_GET_WO_PERSONEEL: _alleen_met_tabel,
    TOOL_GET_STUDIEKEUZE: _alleen_met_tabel,
    TOOL_GET_MAAT: _get_maat_snippet,
    TOOL_QUERY_DATA: _query_data_snippet,
    TOOL_RUN_ANALYSIS: _run_analysis_snippet,
    TOOL_COMPUTE_KPI: _compute_kpi_snippet,
    TOOL_GET_DUO_DATA: _get_duo_data_snippet,
    TOOL_GET_RIO_DATA: _get_rio_data_snippet,
    TOOL_GET_CBS_DATA: _get_cbs_data_snippet,
    TOOL_CREATE_PLOT: _create_plot_snippet,
    TOOL_CREATE_CHOROPLETH_MAP: _create_choropleth_snippet,
    TOOL_GET_BESTUURSFINANCIEN: _alleen_met_tabel,
}


def _bewerkingsregels(result: str | None) -> list[str]:
    """De bewerkingen en publicatieregels uit de tool-response, als commentaarregels.

    Uit de response zelf, niet opnieuw berekend: de verantwoording in de snippet
    kan zo niet uit de pas lopen met wat de tool deed en het model las.
    """
    try:
        data = json.loads(result) if result else None
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    regels = [r for r in data.get("databewerking") or [] if isinstance(r, str)]
    regels += [data[k] for k in ("afronding", "afronding_onbekend") if isinstance(data.get(k), str)]
    if data.get("volledig") is False or data.get("meer_beschikbaar") is True:
        regels.append(f"Afgekapt: {data.get('opgehaalde_rijen', '?')} rijen opgehaald, niet de hele bron.")
    return [f"# {r}" for r in regels]


def _resultaatkey(result: str | None) -> str | None:
    """De key die een toolresponse noemt; None zonder."""
    try:
        data = json.loads(result) if result else None
    except ValueError:
        return None
    return data["data_key"] if isinstance(data, dict) and isinstance(data.get("data_key"), str) else None


def _resultaatmeta(result: str | None):
    """De metadata van de key die een toolresponse noemt; None zonder."""
    return store.meta(key) if (key := _resultaatkey(result)) else None


def _geladen_key(tool_name: str, result: str | None) -> str | None:
    """De key die deze laadstap in de store zette, als de store zijn laadaanroep kent; anders None."""
    key = _resultaatkey(result)
    known = store.meta(key) if key else None
    return key if known and known.laad and known.laad[0] == tool_name else None


def generate(tool_name: str, args: dict, result: str | None = None, recept_van: Receptbron | None = None) -> str | None:
    """Genereer de snippet; `recept_van` levert de keten van een afgeleide key (#472, #624).

    Weigerde de scopegrens de stap (`buiten_scope`), dan kwam er geen data en is er geen code (#1103): die zou de
    geweigerde tabel laden alsof de stap slaagde. De chatlus slaat zo'n stap ook zelf over (`agent.loop`).
    """
    gen = _GENERATORS.get(tool_name)
    if gen is None:
        return None
    if result is not None and outcome(tool_name, result).get("status") == "buiten_scope":
        return None
    if isinstance(key := args.get("data_key"), str):
        # De key zoals tools.dispatch hem opzocht: `DUO:P01HOINGES:1` is `duo:p01hoinges:1` (#331, #945).
        args = {**args, "data_key": store.canoniek(key)}
    if tool_name == TOOL_CREATE_CHOROPLETH_MAP and args.get("level", "auto") == "auto":
        # De app leidde het niveau af uit de data; het recept leest het uit haar melding (#630).
        args = {**args, "level": kaartlocaties.niveau_uit_melding(result) or "auto"}
    if tool_name == TOOL_QUERY_DATA:
        # De instellingen die de app via een onderwijslocatie meenam (#744), van de selectie die de stap opleverde.
        args = _met_locatiecodes(args, _resultaatmeta(result))
    if tool_name in _LAADREGELS and (key := _geladen_key(tool_name, result)):
        # Een laadstap laadt wat de app laadde, uit de laadaanroep in de store, niet uit de ruwe argumenten van het
        # model (#945): de index achter een bestandsnaam of het standaardbestand, de dataset-ID in de spelling van de
        # catalogus, de peildag van RIO (#718), de vo-rijen die de poort van de beurt toeliet (#879), en de BRIN, het jaar
        # of de bestuurssleutel waartoe WOPI en de financien de vraag herleidden (#935, #936, #956).
        snippet = "\n".join([*_laadregels(key), "print(df)"])
    else:
        snippet = gen(args, recept_van=recept_van)
    if not snippet:
        return snippet
    # De versiekop staat boven de code, onder de databewerking: die blijft het eerste wat een lezer ziet (#4).
    if kop := versiekop(snippet):
        snippet = "\n".join([*kop, "", snippet])
    if regels := _bewerkingsregels(result):
        snippet = "\n".join(["# Databewerking in de app:", *regels, "", snippet])
    return snippet
