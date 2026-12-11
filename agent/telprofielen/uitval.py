"""Het profiel uitval en voortijdig schoolverlaten, mbo (#1308, profiel 5 uit de bijlage van #1304).

Herkenning: uitval, voortijdig schoolverlaten, vsv, uitvallers of "valt uit" in een vraag naar cijfers (hoeveel,
percentage, trend, landelijk), of stoppen ("stopt") met een studie en wisselen van opleiding bij een telling (hoeveel,
aantal). Uitval wint van instroom en diploma's: "hoeveel eerstejaars vallen uit" en "studiesucces: hoeveel valt uit"
gaan hierheen (#1369). "Schoolverlaters" op zich is geen uitval: dat zijn de schoolverlaters van ROA
(prognose.py). Een kale vraag ("Wat is de uitval?") herkent dit profiel niet: die bakent het model af met zijn eigen
formulier, en een vraag daarin die alleen bij het mbo hoort, moet na een sectorvraag staan met `alleen_bij` op die
vraag (de kale vraag legt de sector niet vast); anders keurt code het formulier af (agent/modelformulier.py, #1571).

Wat de opties betekenen, volgt uit wat de app kan laden:

- **Landelijk (CBS 85368NED)**: leerlingen die in een jaar het onderwijs verlaten zonder startkwalificatie, de jaarlijkse
  aanwas per schooljaar. Het is niet het cijfer nieuwe vsv'ers van OCW/DUO (andere definitie en populatie, #1405): de
  beschrijving en de `definitienoot` van `get_cbs_data` zeggen dat. De tabel gaat over mbo en vo; de chat laadt alleen de mbo-rijen (`CBS_SECTORFILTER`), want het
  vo is geen onderdeel van het profiel.
- **Per mbo-instelling (DUO)**: het percentage nieuwe vsv'ers uit het jaardocument mbo (`get_mbo_indicatoren`), met de
  vergelijkingsgroep (alle roc's of alle beroepscolleges), drie schooljaren; het laatste jaar is voorlopig. Het
  cijfer verschilt van dat van CBS door definitie en populatie (docs/databronnen.md): de beschrijving zegt dat.
- **Welk deel van het mbo (alleen bij CBS)**: de dimensie `Onderwijssoort` van 85368NED kent de totalen van het mbo, de
  niveaus (entree, 2, 3, 4) en de leerwegen (bol, bbl, extranei) als losse categorieën. Het is één dimensie, dus de
  keuze is niveau of leerweg, niet allebei.

Bewust niet als optie, uit de bijlage:

- **Hbo en wo: wie na het eerste jaar stopt of van opleiding wisselt**: geen bron die de app laadt. De CBS-cohorten geven
  alleen diploma's en de onderwijspositie op een peilmoment, geen uitval, en de doorstroom naar jaar 2 per opleiding
  staat in de Studiekeuzedatabase achter een sleutel. Over een ho-vraag legt het profiel niets voor, zodat het model
  zegt wat er niet is. Een ho-vraag is ook een vraag zonder sectorwoord over een opleiding die alleen het ho kent
  ("Geneeskunde in Utrecht", "de bachelor Psychologie", `HO_OPLEIDING`), en een vervolg zonder sectorwoord op een
  antwoord over het ho ("hoeveel stoppen er bij die twee?"). Een mbo-woord, een mbo-niveau ("niveau 4", "entree") of
  een leerweg (bol, bbl) in de vraag gaat voor: "Verpleegkunde niveau 4" is het mbo. Besluit (#1406): een vaste
  verwijzing, geen eigen cijfer. De systeemprompt laat het model zeggen
  dat de app geen uitvalcijfer voor hbo/wo heeft, dat "uit het hbo op peilmoment" in CBS 83286NED/83282NED iets anders
  meet (de overstap naar het wo telt mee, alle hbo-starters, laatste cohort 2022) dan de uitval van de Vereniging
  Hogescholen (uit het ho, voltijd bachelor), en naar de Factsheet Studiesucces van de VH verwijzen.
- **Regio**: het cijfer per regio staat in CBS 84780NED, die de chat niet laadt (alle onderwijssoorten, zonder
  sectorselectie). Landelijk of per instelling volgt uit de definitie, dus de regio is geen eigen vraag.
"""

from __future__ import annotations

import re

from tools import instelling

from .bepaald import HO, MBO, leerweg, periode, sector
from .motor import Context, Dimensie, Profiel

_TELLING = re.compile(r"\b(hoeveel|aantal(?:len)?|percentage|aandeel)\b", re.IGNORECASE)
# Ook het werkwoord (#1369): "valt uit", "vallen in het eerste jaar uit", "uitgevallen". "Uit" moet het einde van de
# bijzin zijn ("valt uit bij HU?"), niet het begin van een plaats ("vallen onder studenten uit Utrecht").
_UITVAL = re.compile(
    r"\b(uitval\w*|uitgevallen|voortijdig\w* schoolverla\w*|vsv\w*|uitvallers?|drop-?outs?)\b|\bstudie-?uitval\b|"
    r"\b(?:val(?:t|len)|viel(?:en)?)(?:\s+[\w'/-]+){0,4}?\s+uit(?=\s*(?:[?.!,;:]|$|\s+(?:in|bij|na|tijdens|op)\b))",
    re.IGNORECASE,
)
# Een vraag naar cijfers: "wat is vsv?" vraagt een uitleg, geen aantal.
_CIJFER = re.compile(
    r"\b(hoeveel|aantal(?:len)?|percentage\w*|aandeel|hoe (?:hoog|groot|vaak)|cijfers?|trend\w*|ontwikkeling\w*|verloop|"
    r"per (?:jaar|schooljaar|instelling)|landelijk\w*)\b",
    re.IGNORECASE,
)
# Stoppen of wisselen is alleen uitval bij een telling: "hoe stop ik met roken" is het niet.
_STOPPEN = re.compile(r"\b(stop(?:t|te|ten)?|stopp\w+|switch\w+|wissel\w+ van (?:studie|opleiding))\b", re.IGNORECASE)
_LANDELIJK = re.compile(r"\b(landelijk\w*|nederland\w*)\b", re.IGNORECASE)
_NIVEAU = re.compile(r"\b(niveau ?[1-4]|entree\w*|mbo ?[1-4])\b", re.IGNORECASE)
# Een opleiding die alleen het hoger onderwijs kent, of een woord dat alleen bij het ho hoort: "Geneeskunde",
# "Rechtsgeleerdheid", "Toegepaste Psychologie", "de bachelor Psychologie", "B Informatica", "propedeuse". Smal: de
# namen die op -kunde, -geleerdheid of -wetenschap(pen) eindigen en een vaste lijst, geen los "techniek" of "zorg" (die
# kent het mbo ook). Verpleegkunde en de namen op -bouwkunde (Bouwkunde, Werktuigbouwkunde) tellen niet mee: die
# opleidingen heten in het mbo ook zo. Het mbo noemt zijn eigen opleidingen met een mbo-woord ("de mbo-opleiding
# Verzorgende IG") of een niveau.
HO_OPLEIDING = re.compile(
    r"\b(?:(?!\w*bouwkunde\b|verpleegkunde\b)\w+kunde|\w+geleerdheid|\w+wetenschap(?:pen)?|\w*(?:psycho|bio|socio|crimino|antropo|theo|politico|"
    r"archeo)logie|farmacie|filosofie|informatica|econometrie|fysiotherapie|logopedie|ergotherapie|pabo|social work|"
    r"propedeuse\w*|bindend studieadvies|bsa|bachelor\w*|master\w*|associate degree)\b"
    r"|(?-i:(?<!\w)(?:B|M|Ad) [A-Z])",
    re.IGNORECASE,
)

CBS_VSV = "Voortijdig schoolverlaten, landelijk (CBS)"
DUO_VSV = "Nieuwe vsv'ers per mbo-instelling (DUO)"
HEEL_MBO = "Heel het mbo samen"
PER_NIVEAU = "Per niveau: entree, 2, 3 en 4 naast elkaar"
PER_LEERWEG = "Per leerweg: bol en bbl naast elkaar"


def _herkent(ctx: Context) -> bool:
    return bool(
        (_UITVAL.search(ctx.vraag) and _CIJFER.search(ctx.vraag))
        or (_TELLING.search(ctx.vraag) and _STOPPEN.search(ctx.vraag))
    )


def _buiten_bron(ctx: Context) -> bool:
    """Gaat de vraag over hbo of wo: daar laadt de app geen uitval, dus het profiel vraagt niets.

    Wat de vraag zelf noemt, beslist eerst: een sector of instelling, dan een mbo-niveau of leerweg (het mbo, ook naast
    een opleidingsnaam: "Verpleegkunde niveau 4"), dan een opleiding van het ho ("Geneeskunde", "de bachelor
    Psychologie"). Noemt ze niets, dan het vorige antwoord in het gesprek (een vervolg als "hoeveel stoppen er bij die
    twee?" na een antwoord over twee hbo-opleidingen), en pas daarna het profiel."""
    in_vraag = sector(Context(ctx.vraag))
    if in_vraag is not None:
        return in_vraag == HO
    if _NIVEAU.search(ctx.vraag) or leerweg(ctx) is not None:
        return False
    if HO_OPLEIDING.search(ctx.vraag):
        return True
    if ctx.vorige is not None and _buiten_bron(Context(ctx.vorige.tekst)):
        return True
    return sector(ctx) == HO


def _definitie(ctx: Context) -> str | None:
    """Het label van de bron die de vraag al kiest: een mbo-instelling is DUO, "landelijk" is CBS."""
    if _buiten_bron(ctx):
        return ""
    if sector(ctx) == MBO and (
        instelling.genoemde_namen(ctx.vraag) or str(ctx.settings.get("instelling") or "").strip()
    ):
        return DUO_VSV
    return CBS_VSV if _LANDELIJK.search(ctx.vraag) else None


def _deel(ctx: Context) -> str | None:
    return "" if leerweg(ctx) is not None or _NIVEAU.search(ctx.vraag) else None


def _periode(ctx: Context) -> str | None:
    return "" if _buiten_bron(ctx) else periode(ctx)


UITVAL = Profiel(
    "uitval",
    _herkent,
    (
        Dimensie(
            "uitval",
            "Uitval",
            "Welke uitval bedoel je?",
            (
                {
                    "label": CBS_VSV,
                    "beschrijving": "Jongeren die het onderwijs verlaten zonder startkwalificatie, landelijk per "
                    "schooljaar. Alleen het mbo. Niet het cijfer nieuwe vsv'ers van OCW/DUO: dat telt een andere "
                    "definitie en populatie.",
                    "aanbevolen": True,
                },
                {
                    "label": DUO_VSV,
                    "beschrijving": "Het percentage nieuwe vsv'ers van één instelling, naast haar vergelijkingsgroep. "
                    "CBS en DUO geven andere cijfers: de definitie en de populatie verschillen.",
                },
            ),
            _definitie,
        ),
        Dimensie(
            "deel",
            "Deel van het mbo",
            "Welk deel van het mbo?",
            (
                {"label": HEEL_MBO, "beschrijving": "Eén totaal voor alle niveaus en leerwegen.", "aanbevolen": True},
                {"label": PER_NIVEAU, "beschrijving": "Vier cijfers, één per niveau."},
                {"label": PER_LEERWEG, "beschrijving": "Bol en bbl, met de examendeelnemers (extranei) apart."},
            ),
            _deel,
            alleen_bij=("uitval", CBS_VSV),
        ),
        Dimensie(
            "periode",
            "Periode",
            "Welk schooljaar?",
            (
                {
                    "label": "Laatste beschikbare schooljaar",
                    "beschrijving": "Het nieuwste schooljaar; CBS en DUO noemen het voorlopig.",
                    "aanbevolen": True,
                },
                {"label": "Laatste 5 jaar als trend", "beschrijving": "Eén cijfer per schooljaar; DUO heeft er drie."},
            ),
            _periode,
        ),
    ),
)
