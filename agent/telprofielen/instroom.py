"""Het profiel instroom, ho en mbo (#1307, profielen 1 en 2 uit de bijlage van #1304; #1355).

Herkenning: instroom, instromers, ingestroomd, nieuwe studenten of deelnemers, eerstejaars. "Hoeveel studenten zijn er
ingestroomd?" is instroom: dit profiel staat in `PROFIELEN` voor studenten (#1450). De eerstejaars in de mbo-maat
"diploma's na 3 jaar per eerstejaars" tellen niet: die vraag is het diplomaprofiel (#1465). Een vraag met een ROA-begrip
("hoeveel instroom verwacht het ROA", "instroom van schoolverlaters", baanopeningen, ITA) is het prognoseprofiel (#1608).
Wat de opties betekenen, volgt uit wat de app erover kan laden (tools/maten.py); een optie die geen bron onderscheidt,
staat er niet:

- **Hoger onderwijs, definitie**: alleen wat er geteld wordt, niet waar (#1355). "Eerstejaars ho" is DUO p02ho1ejrs: wie
  voor het eerst in het ho staat, in het wo alleen bachelor, in het hbo bachelor en associate degree (geen hbo-masters),
  zonder doorstroom naar een master; per instelling en opleiding, en landelijk op te tellen. Het label belooft daarom
  geen "alleen bachelor" (#1448). "Ook masters" is CBS 85422NED: eerstejaars per opleidingsfase, bachelor en master
  naast elkaar, alleen landelijk. Beide beschrijvingen zeggen vóór de keuze of de optie per instelling kan. Eén instroom
  is het niet: #743. Een aparte fasevraag ("Alleen master") is er niet meer: de definitie legt de fase al vast. Een
  fase in de vraag (bachelor, master, propedeuse, Ad) legt de definitie vast; "eerstejaars" alleen niet (#1598): beide
  opties tellen eerstejaars, dus de definitievraag blijft staan ("Hoeveel eerstejaars in het wo?" kreeg anders CBS met
  masters, 71.500, terwijl de app "Eerstejaars ho" aanbeveelt, DUO 46.209).
- **Mbo, definitie**: de app kent drie tellingen van mbo-instroom. Twee uit het vmbo: CBS 85569NED, alleen landelijk
  (`doorstroom_vmbo_mbo`), en DUO "Instromende mbo-studenten" per instelling met een vmbo-diploma. De derde is de hele
  instroom (#1353): alle nieuwe mbo-studenten, met elke vooropleiding (havo, entree, een ander mbo-niveau, onbekend),
  uit DUO `instromende-mbo-studenten` (het bestand met soorten instroom) met `INSTROOM MBO` = J. Die telt per
  instelling en is landelijk op te tellen; ze staat er altijd, en is aanbevolen als het profiel of de vraag een
  mbo-instelling noemt (#1355): het landelijke vmbo-cijfer beantwoordt die vraag niet.
- **Periode**: het laatste jaar of een reeks (`opties.PERIODE`), niet langer dan de bronnen hieronder geven (#1352).
- **Regio** (landelijk, per instelling of per provincie): de bestaande dimensie, geen aanname van het model (#1355).
  Per instelling kan alleen bij de DUO-tellingen; legt het profiel of de vraag een instelling vast, dan valt de vraag
  weg en zegt de beschrijving van elke definitie of ze per instelling telt.

Het formulier voor "Hoeveel instroom?" is zo: onderwijs, definitie, periode en regio (hoogstens vier tegelijk).

Na de keuze volgt de beurt de definitie in code, niet alleen in de prompt (agent/formulierroute.py, #1568): na
"Eerstejaars ho" komt het getal uit DUO p02ho1ejrs, per instelling met `get_maat` eerstejaars_ho, landelijk of per
provincie opgeteld uit het DUO-bestand van hbo en wo (`get_maat` telt alleen per instelling); CBS 85422NED en 85421NED
laadt die beurt niet, want die tellen ook wie aan een master begint. Na "Ook masters" blijft het CBS 85422NED.
"""

from __future__ import annotations

import re

from .bepaald import HO, MBO, instellingtypen, nooit_bepaald, periode, regio, sector, studiekeuze_gevraagd
from .diplomas import MBO_MAAT
from .motor import Context, Dimensie, Profiel
from .opties import PERIODE
from .prognose import roa_gevraagd

_INSTROOM = re.compile(
    r"\b(instroom\w*|instromers?|instromen|ingestroomd\w*|nieuwe (?:studenten|deelnemers)|eerstejaars\w*|"
    r"eerste jaars)\b",
    re.IGNORECASE,
)
# Een fase die de vraag al noemt: bachelor, master, Ad, of een opleidingsnaam als "B Informatica". "Eerstejaars" is
# geen fase (#1598): DUO en CBS tellen allebei eerstejaars, de een zonder en de ander met masters.
_FASE = re.compile(
    r"\b(bachelor\w*|master\w*|propedeuse|associate degree|ad-\w+|vervolgopleiding\w*|pre-?master\w*)\b",
    re.IGNORECASE,
)
_OPLEIDINGSNAAM = re.compile(r"(?<!\w)(?:B|M|Ad) [A-Z]")

DUO_ERSTEJAARS = "Eerstejaars ho"
CBS_PER_FASE = "Ook masters"
VMBO_CBS = "Uit het vmbo, landelijk (CBS 85569NED)"
VMBO_DUO = "Uit het vmbo, per instelling (DUO)"
ALLE_MBO = "Alle nieuwe mbo-studenten, per instelling (DUO)"


# De bronnen achter de opties, voor de bewaking dat de trendoptie er niet meer jaren noemt dan ze geven (#1352).
BRONNEN = ("p02ho1ejrs", "85422NED", "85569NED", "instromende-mbo-studenten")


def _herkent(ctx: Context) -> bool:
    """De eerstejaars in de mbo-maat "diploma's na 3 jaar per eerstejaars" zijn de noemer van een rendement, geen
    instroom (#1465): zonder die maat leest dit profiel de rest van de vraag. Een ROA-begrip maakt van de instroom die
    van schoolverlaters op de arbeidsmarkt (#1608): dan wijkt dit profiel voor de prognose. De doorstroom van
    eerstejaars naar jaar 2 of hun oordeel geeft de Studiekeuzedatabase per opleiding, één jaar en dus zonder trend
    (#1603): dan legt dit profiel niets voor."""
    return (
        bool(_INSTROOM.search(MBO_MAAT.sub(" ", ctx.vraag)))
        and not roa_gevraagd(ctx.vraag)
        and not studiekeuze_gevraagd(ctx)
    )


def _fase_genoemd(ctx: Context) -> str | None:
    return "" if _FASE.search(ctx.vraag) or _OPLEIDINGSNAAM.search(ctx.vraag) else None


def _aanbeveling_mbo(ctx: Context) -> str | None:
    """De hele mbo-instroom per instelling als het profiel of de vraag een mbo-instelling noemt (#1355)."""
    return ALLE_MBO if "mbo" in instellingtypen(ctx) else None


_REGIO = (
    {"label": "Landelijk", "beschrijving": "Eén totaal voor heel Nederland.", "aanbevolen": True},
    {
        "label": "Per instelling",
        "beschrijving": "Alleen bij de DUO-tellingen (eerstejaars ho, mbo per instelling); CBS telt alleen landelijk.",
    },
    {"label": "Per provincie van de instelling", "beschrijving": "De provincie waar de instelling staat."},
)

INSTROOM = Profiel(
    "instroom",
    _herkent,
    (
        Dimensie(
            "sector",
            "Onderwijs",
            "Instroom in welk onderwijs?",
            (
                {"label": HO, "beschrijving": "Hogescholen en universiteiten.", "aanbevolen": True},
                {"label": MBO, "beschrijving": "Roc's en andere mbo-instellingen."},
            ),
            sector,
        ),
        Dimensie(
            "definitie",
            "Instroom",
            "Welke instroom bedoel je?",
            (
                {
                    "label": DUO_ERSTEJAARS,
                    "beschrijving": "Wie voor het eerst in het hoger onderwijs staat: in het wo alleen bachelor, in het "
                    "hbo bachelor en associate degree; doorstroom naar een master telt niet mee. Telt per instelling en "
                    "opleiding, en landelijk op te tellen (DUO).",
                    "aanbevolen": True,
                },
                {
                    "label": CBS_PER_FASE,
                    "beschrijving": "Eerstejaars per opleidingsfase, bachelor en master naast elkaar. Alleen landelijk, "
                    "niet per instelling of opleiding (CBS 85422NED).",
                },
            ),
            _fase_genoemd,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "definitie_mbo",
            "Instroom",
            "Welke instroom in het mbo bedoel je?",
            (
                {
                    "label": VMBO_CBS,
                    "beschrijving": "Mbo-instromers die een jaar eerder in vmbo-leerjaar 3 of 4 zaten; alleen "
                    "landelijk, niet per instelling. CBS rondt af op tientallen.",
                    "aanbevolen": True,
                },
                {
                    "label": VMBO_DUO,
                    "beschrijving": "Mbo-instromers met een vmbo-diploma, direct of later na het diploma; per "
                    "instelling.",
                },
                {
                    "label": ALLE_MBO,
                    "beschrijving": "Alle nieuwe mbo-studenten, met elke vooropleiding; per instelling, en landelijk "
                    "op te tellen.",
                },
            ),
            nooit_bepaald,
            alleen_bij=("sector", MBO),
            aanbeveling=_aanbeveling_mbo,
        ),
        Dimensie("periode", "Periode", "Welk studiejaar?", PERIODE, periode),
        Dimensie("regio", "Regio", "Waar telt de instroom?", _REGIO, regio),
    ),
)
