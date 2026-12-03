"""Onderdrukte cellen: DUO -1 en een lege CBS-cel ('.') zijn geen telwaarde.

Eén plek voor de regel, omdat drie consumenten hem nodig hebben: de store
(chat-tools), de dashboards en de code-snippets. Toen alleen de store maskeerde,
toonde het dashboard -1 studenten en lagere totalen dan de chat (#228), en gaf
de snippet andere getallen dan de app (#227).

De waarden, hun betekenis en de uitgezonderde kolommen staan als regel [sentinel] in
data/domeinregels.toml, met de DUO-passage als bron (#363). Hier staat hoe ze worden toegepast.
"""

import re

import pandas as pd

from core import domeinregels

_REGEL = domeinregels.laad().sentinel

SENTINELS = _REGEL.waarden

# Wat -1 betekent, in de woorden die tool-output en snippets delen (#244).
BETEKENIS = _REGEL.betekenis

# Kolommen waarin -1 een geldige meetwaarde kan zijn in plaats van een onderdrukte cel.
SIGNED_HINTS = _REGEL.uitgezonderd_als_kolom_bevat

# Wat een lege CBS-cel betekent (#862). CBS publiceert een onderdrukte of ontbrekende cel als '.', en OData
# levert die als null: een som waarin zo'n cel valt, is net als bij DUO -1 een ondergrens.
CBS_BETEKENIS = "CBS publiceert hier geen cijfer: onbekend, onvoldoende betrouwbaar of geheim, geen 0"

EMPTY_CELLS = pd.DataFrame()


def is_maskable(df: pd.DataFrame, col) -> bool:
    if not pd.api.types.is_numeric_dtype(df[col]):
        return False
    return not any(hint in str(col).upper() for hint in SIGNED_HINTS)


def mask_sentinels(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Vervang DUO-sentinels (-1) door pd.NA en geef per rij aan welke cellen dat waren.

    DUO markeert onderdrukte waarden (kleine aantallen) met -1. Die mogen nooit als
    telwaarde meedoen. De cellen worden bijgehouden omdat een onderdrukte cel betekent
    dat een totaal een ondergrens is: bij 2 onderdrukte cellen kan 300 in werkelijkheid
    hoger liggen, en dat moet de gebruiker kunnen zien.

    Geeft (gemaskeerde df, cellen) terug; `cellen` heeft de index van df, alleen rijen
    met minstens één sentinel, en per maskeerbare kolom het aantal (0/1).
    Idempotent: al gemaskeerde data levert niets op.
    """
    masks = {}
    for col in df.columns:
        if is_maskable(df, col):
            mask = df[col].isin(SENTINELS)
            if mask.any():
                masks[col] = mask
    if not masks:
        return df, EMPTY_CELLS
    # Pas kopiëren als er echt iets te maskeren valt: put() draait dit op elke
    # DataFrame die de store in gaat, ook de al gemaskeerde.
    out = df.copy()
    for col, mask in masks.items():
        out.loc[mask, col] = pd.NA
    cells = pd.DataFrame(masks).astype(int)
    return out, cells[cells.any(axis=1)]


def lege_cellen(df: pd.DataFrame) -> pd.DataFrame:
    """Per rij de lege cellen (null) in de maskeerbare kolommen van een CBS-tabel (#862).

    Dezelfde vorm als de cellen van mask_sentinels: de index van df, alleen rijen met minstens één
    lege cel, per kolom 0/1. Er valt niets te maskeren, de cel is al leeg; de telling maakt een totaal
    erover een ondergrens. Kolommen met een teken (SIGNED_HINTS) en tekstkolommen tellen niet: daar is
    leeg geen onderdrukte telwaarde.
    """
    masks = {col: mask for col in df.columns if is_maskable(df, col) and (mask := df[col].isna()).any()}
    return _als_cellen(masks)


def lege_cellen_onderdrukt(df: pd.DataFrame, dimensies: list[str], periodekolom: str | None) -> pd.DataFrame:
    """De lege cellen van een geladen CBS-tabel zonder de combinaties die niet bestaan (#1213) en zonder de cellen die
    CBS nog niet heeft gepubliceerd (#1367, zie nog_niet_gepubliceerd).

    Een combinatie van dimensiewaarden (de periode niet meegerekend) die in een kolom in elk jaar van de geladen tabel
    leeg is, heeft daar geen cijfer omdat ze niet voorkomt: 85424NED kent geen hbo-associate degree binnen het wo. Zo'n
    cel is geen onderdrukt cijfer, en een som erover is volledig. Een cel die maar in sommige jaren leeg is, blijft
    onderdrukt; net als elke lege cel bij minder dan twee jaren, of zonder bekende dimensies of periodekolom: bij
    twijfel blijft de ondergrens staan. Zelfde vorm als lege_cellen.
    """
    nog_niet = _nog_niet_gepubliceerd(df, dimensies, periodekolom)
    combinatie = [d for d in dimensies if d in df.columns and d != periodekolom]
    groepen = None
    if combinatie and periodekolom and periodekolom in df.columns:
        groepen = df.groupby(combinatie, dropna=False, sort=False)
        meer_jaren = groepen[periodekolom].transform("nunique").ge(2)
    masks = {}
    for col in df.columns:
        if not is_maskable(df, col) or not (leeg := df[col].isna()).any():
            continue
        mask = leeg
        if groepen is not None:
            mask = mask & ~(meer_jaren & groepen[col].transform("count").eq(0))
        if col in nog_niet:
            mask = mask & ~nog_niet[col]
        if mask.any():
            masks[col] = mask
    return _als_cellen(masks)


# Een CBS-periodecode: 2020SJ00 (studiejaar), 2023JJ00 (jaar), 2023KW01 (kwartaal), 2023MM01 (maand).
_PERIODECODE = re.compile(r"^\d{4}[A-Z]{2}\d{2}$")
# De sleutel van de CBS-TimeDimension. Ze is nooit een cohort, ook niet als de meta haar niet als periodekolom noemt
# (mislukte DataProperties-call): een leeg laatste jaar daar is een onderdrukte cel.
_TIJDDIMENSIE = "Perioden"


def cohortkolom(df: pd.DataFrame, dimensies: list[str], periodekolom: str | None) -> str | None:
    """De cohortdimensie van een CBS-tabel: een dimensie naast de periode waarvan elke waarde een periodecode is.

    De cohorttabellen (83282NED, 83285NED, 83286NED) hebben geen TimeDimension: Startjaar (2020SJ00) is een gewone
    dimensie naast Peilmoment. None als er geen is, of meer dan één: bij twijfel geen reeks. De TimeDimension
    (Perioden) telt nooit mee, ook niet zonder periodekolom.
    """
    kandidaten = [
        d
        for d in dimensies
        if d not in (periodekolom, _TIJDDIMENSIE)
        and d in df.columns
        and (waarden := df[d].dropna()).size
        and waarden.map(lambda w: isinstance(w, str) and bool(_PERIODECODE.match(w))).all()
    ]
    return kandidaten[0] if len(kandidaten) == 1 else None


def nog_niet_gepubliceerd(df: pd.DataFrame, dimensies: list[str], periodekolom: str | None) -> pd.DataFrame:
    """De lege cellen van een cohorttabel die CBS nog niet heeft gepubliceerd (#1367). Zelfde vorm als lege_cellen.

    Startjaar 2022 heeft na 5 jaar geen cijfer omdat 2022 plus 5 na de laatste publicatie valt: dat is geen onderdrukt
    cijfer en een som erover geen ondergrens. Binnen een groep (alle dimensies behalve de cohortdimensie) is een lege
    cel nog niet gepubliceerd als ze in een afsluitende reeks lege startjaren ligt (elk later startjaar van de groep is
    ook leeg) en er een eerder startjaar met een cijfer is. Een gat midden in de reeks blijft onderdrukt, net als een
    groep zonder enig cijfer en elke lege cel zonder cohortdimensie of zonder andere dimensie: bij twijfel blijft de
    ondergrens staan.
    """
    return _als_cellen(_nog_niet_gepubliceerd(df, dimensies, periodekolom))


def _nog_niet_gepubliceerd(df: pd.DataFrame, dimensies: list[str], periodekolom: str | None) -> dict:
    """Per kolom het masker van nog_niet_gepubliceerd; leeg zonder cohortdimensie of zonder groep."""
    kolom = cohortkolom(df, dimensies, periodekolom)
    groep = [d for d in dimensies if d in df.columns and d != kolom]
    if kolom is None or not groep:
        return {}
    # Periodecodes van één soort sorteren als tekst in de tijd: 2018SJ00 < 2020SJ00.
    rang = df[kolom].rank(method="dense")
    sleutels = [df[d] for d in groep]
    masks = {}
    for col in df.columns:
        if not is_maskable(df, col) or not (leeg := df[col].isna()).any():
            continue
        laatste_gevuld = rang.where(df[col].notna()).groupby(sleutels, dropna=False, sort=False).transform("max")
        if (mask := leeg & laatste_gevuld.notna() & rang.gt(laatste_gevuld)).any():
            masks[col] = mask
    return masks


def _als_cellen(masks: dict) -> pd.DataFrame:
    """Per kolom een masker → de cellen: alleen rijen met minstens één cel, per kolom 0/1."""
    if not masks:
        return EMPTY_CELLS
    cells = pd.DataFrame(masks).astype(int)
    return cells[cells.any(axis=1)]
