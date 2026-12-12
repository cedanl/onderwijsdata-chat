"""Het profiel studenten: het aantal studenten of ingeschrevenen (#1308, profiel 3 uit de bijlage van #1304).

Herkenning: hoeveel of aantal, met studenten, lerenden, leerlingen, deelnemers, ingeschrevenen of inschrijvingen.
"Eerstejaars" en "ingestroomd" zijn instroom, "gediplomeerden" zijn diploma's en "uitval" is uitval: die profielen staan
voor dit profiel, dat daarom het laatste is. Het profiel nam de afbakeningsvraag van "Hoeveel studenten?" over (#932, #1021, #1049): geen formulier bij
een waarom-vraag of een genoemde dataset, en de onderwijsvraag valt weg bij een sector, studierichting, gebied,
eigennaam of instelling in de vraag, of een instelling of sector in het profiel van de gebruiker (`afbakening.py`).
Een vraag naar het NSE-oordeel, de tevredenheid of de doorstroom naar jaar 2 ("hoeveel gaan er door naar het tweede
jaar?") herkent het niet (#1603): die beantwoordt de Studiekeuzedatabase per opleiding, met één jaar en dus zonder trend
(`bepaald.STUDIEKEUZE`).

Wat de opties betekenen, volgt uit wat de app kan laden (tools/maten.py):

- **Onderwijs**: landelijk mbo, hbo en wo samen of naast elkaar (CBS 85701NED, onderwijssoort en woonregio), alleen het
  hoger onderwijs (DUO p01hoinges per instelling, CBS 85423NED landelijk) of alleen het mbo (DUO
  mbo-studenten-per-instelling, CBS 85354NED landelijk). Eén instelling of regio noemt de gebruiker bij "Anders".
- **Telling, alleen ho**: personen (`ingeschreven_personen_ho`, hoofdinschrijvingen, iemand telt één keer) of
  inschrijvingen (`inschrijvingen_ho`, hoofd- en neveninschrijvingen). Het mbo kent één telling: hoofdinschrijvingen.
- **Opleidingsvorm, alleen ho**: voltijd, deeltijd of duaal, de vormen van het recept (`VORMEN_HO`, bij CBS
  `VORMEN_HO_CBS`).
- **Leerweg, alleen mbo**: bol of bbl, de leerwegen van het recept (`LEERWEGEN_MBO`, CBS 85354NED `Leerweg`).
- **Periode en regio**: het laatste jaar of een reeks; per instelling kan met de DUO-bestanden, de woonplaats van de
  student alleen met CBS 85701NED.

Bewust niet als optie, uit de bijlage:

- **Peildatum**: elke bron telt op 1 oktober (DUO hoofdinschrijvingen op 1 oktober, CBS-teldatum 1 oktober); een telling
  over het hele studiejaar kent de app niet.
- **Bachelor of master**: het recept legt de opleidingsfase op het totaal; alleen CBS 85423NED onderscheidt haar, en dat
  is geen vaste maat. Wie het vraagt, vult het bij "Anders" in.
- **Mbo-niveau (entree, 2, 3, 4)**: het recept legt het niveau op het totaal; CBS 85354NED heeft de dimensie wel, maar
  er is geen maat voor.

"Hoeveel studenten?" geeft zo: onderwijs, telling, opleidingsvorm, leerweg en periode, met hoogstens vier tegelijk in
beeld; de regio valt af en wordt een aanname onder "Uitgangspunt".
"""

from __future__ import annotations

import re

from .afbakening import afgebakend
from .bepaald import HO, MBO, leerweg, periode, regio, sector, studiekeuze_gevraagd
from .motor import Context, Dimensie, Profiel
from .opties import PERIODE, regio_van_studenten

_TELLING = re.compile(r"\b(hoeveel|aantal(?:len)?)\b", re.IGNORECASE)
_PERSONEN = re.compile(r"\b(studenten|lerenden|leerlingen|deelnemers|ingeschreven\w*|inschrijving\w*)\b", re.IGNORECASE)
_TELLING_VORM = re.compile(r"\b(inschrijving\w*|personen|unieke \w+)\b", re.IGNORECASE)
_VORM = re.compile(r"\b(voltijd\w*|deeltijd\w*|duaal|duale|opleidingsvorm\w*)\b", re.IGNORECASE)

# De bronnen achter de opties, voor de bewaking dat de trendoptie er niet meer jaren noemt dan ze geven (#1352).
BRONNEN = ("85701NED", "p01hoinges", "p03hoinschr", "85423NED", "mbo-studenten-per-instelling", "85354NED")

LANDELIJK = "Landelijk: mbo, hbo en wo samen"
PER_SECTOR = "Per sector: mbo, hbo en wo naast elkaar"


def _herkent(ctx: Context) -> bool:
    """Een telling van personen; niet als de vraag het NSE-oordeel, de tevredenheid of de doorstroom naar jaar 2 vraagt
    (#1603): dat geeft de Studiekeuzedatabase per opleiding, met één jaar, dus zonder de vragen van dit profiel."""
    return bool(_TELLING.search(ctx.vraag) and _PERSONEN.search(ctx.vraag)) and not studiekeuze_gevraagd(ctx)


def _onderwijs(ctx: Context) -> str | None:
    """De sector die de vraag of het profiel noemt, of "" als ze iets anders afbakent (een richting, plek of naam)."""
    if (genoemd := sector(ctx)) is not None:
        return genoemd
    return "" if afgebakend(ctx) else None


def _telling(ctx: Context) -> str | None:
    return "" if _TELLING_VORM.search(ctx.vraag) else None


def _vorm(ctx: Context) -> str | None:
    return "" if _VORM.search(ctx.vraag) else None


STUDENTEN = Profiel(
    "studenten",
    _herkent,
    (
        Dimensie(
            "sector",
            "Onderwijs",
            "Waarvoor wil je dit aantal: heel Nederland of per sector? Een instelling of regio vul je in bij 'Anders'.",
            (
                {"label": LANDELIJK, "beschrijving": "Eén totaal voor heel Nederland.", "aanbevolen": True},
                {"label": PER_SECTOR, "beschrijving": "Drie aantallen, één per sector."},
                {"label": HO, "beschrijving": "Alleen hogescholen en universiteiten."},
                {"label": MBO, "beschrijving": "Alleen roc's en andere mbo-instellingen."},
            ),
            _onderwijs,
        ),
        Dimensie(
            "telling",
            "Telling",
            "Tel je personen of inschrijvingen?",
            (
                {
                    "label": "Personen",
                    "beschrijving": "Iemand met twee opleidingen telt één keer: alleen de hoofdinschrijving.",
                    "aanbevolen": True,
                },
                {
                    "label": "Inschrijvingen",
                    "beschrijving": "Hoofd- én neveninschrijvingen: iemand met twee opleidingen telt twee keer.",
                },
            ),
            _telling,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "vorm",
            "Opleidingsvorm",
            "Welke opleidingsvorm?",
            (
                {
                    "label": "Alle vormen samen",
                    "beschrijving": "Voltijd, deeltijd en duaal opgeteld.",
                    "aanbevolen": True,
                },
                {"label": "Voltijd"},
                {"label": "Deeltijd"},
                {"label": "Duaal"},
            ),
            _vorm,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "leerweg",
            "Leerweg",
            "Bol, bbl of samen?",
            (
                {"label": "Alle leerwegen samen", "beschrijving": "Bol en bbl opgeteld.", "aanbevolen": True},
                {"label": "Bol", "beschrijving": "De beroepsopleidende leerweg."},
                {"label": "Bbl", "beschrijving": "De beroepsbegeleidende leerweg."},
            ),
            leerweg,
            alleen_bij=("sector", MBO),
        ),
        Dimensie("periode", "Periode", "Welk studiejaar?", PERIODE, periode),
        Dimensie(
            "regio",
            "Regio",
            "Waar tel je de studenten?",
            regio_van_studenten("Eén cijfer per hogeschool, universiteit of mbo-instelling (DUO)."),
            regio,
        ),
    ),
)
