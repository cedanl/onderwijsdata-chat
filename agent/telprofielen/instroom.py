"""Het profiel instroom, ho en mbo (#1307, profielen 1 en 2 uit de bijlage van #1304).

Herkenning: instroom, instromers, nieuwe studenten of deelnemers, eerstejaars. Wat de opties betekenen, volgt uit wat de
app erover kan laden (tools/maten.py); een optie die geen bron onderscheidt, staat er niet:

- **Hoger onderwijs, definitie**: eerstejaars ho per instelling (DUO p02ho1ejrs, zonder doorstroom naar een master, dus
  geen masters) of landelijk per opleidingsfase (CBS 85422NED, bachelor én master). Eén instroom is het niet: #743.
- **Hoger onderwijs, fase**: alleen bij CBS; DUO telt per opleiding en kent hier geen fase.
- **Mbo, definitie**: de app kent drie tellingen van mbo-instroom. Twee uit het vmbo: CBS 85569NED landelijk
  (`doorstroom_vmbo_mbo`) en DUO "Instromende mbo-studenten" per instelling met een vmbo-diploma. De derde is de hele
  instroom (#1353): alle nieuwe mbo-studenten, met elke vooropleiding (havo, entree, een ander mbo-niveau, onbekend),
  uit DUO `instromende-mbo-studenten` (het bestand met soorten instroom) met `INSTROOM MBO` = J. Die telt per
  instelling en is landelijk op te tellen.
- **Periode en regio**: het laatste jaar of een reeks. Per instelling kan alleen bij de DUO-telling.

Het formulier voor "Hoeveel instroom?" is zo: onderwijs, definitie, fase (alleen bij CBS) en periode; de regio valt
dan af (hoogstens vier) en wordt een aanname onder "Uitgangspunt".
"""

from __future__ import annotations

import re

from .bepaald import HO, MBO, nooit_bepaald, periode, regio, sector
from .motor import Context, Dimensie, Profiel

_INSTROOM = re.compile(
    r"\b(instroom\w*|instromers?|instromen|nieuwe (?:studenten|deelnemers)|eerstejaars\w*|eerste jaars)\b",
    re.IGNORECASE,
)
# Een fase die de vraag al noemt: bachelor, master, eerstejaars, Ad, of een opleidingsnaam als "B Informatica".
_FASE = re.compile(
    r"\b(bachelor\w*|master\w*|eerstejaars\w*|eerste jaar|propedeuse|associate degree|ad-\w+|vervolgopleiding\w*|"
    r"pre-?master\w*)\b",
    re.IGNORECASE,
)
_OPLEIDINGSNAAM = re.compile(r"(?<!\w)(?:B|M|Ad) [A-Z]")

DUO_ERSTEJAARS = "Eerstejaars ho per instelling (DUO, zonder masters)"
CBS_PER_FASE = "Ook masters: landelijk per hbo en wo (CBS 85422NED)"
VMBO_CBS = "Uit het vmbo, landelijk (CBS 85569NED)"
VMBO_DUO = "Uit het vmbo, per instelling (DUO)"
ALLE_MBO = "Alle nieuwe mbo-studenten, per instelling (DUO)"


def _fase_genoemd(ctx: Context) -> str | None:
    return "" if _FASE.search(ctx.vraag) or _OPLEIDINGSNAAM.search(ctx.vraag) else None


_PERIODE = (
    {
        "label": "Laatste beschikbare jaar",
        "beschrijving": "Het nieuwste studiejaar waarvan de bron cijfers heeft.",
        "aanbevolen": True,
    },
    {"label": "Laatste 5 jaar als trend", "beschrijving": "Eén cijfer per studiejaar, de vijf nieuwste."},
)

_REGIO = (
    {"label": "Landelijk", "beschrijving": "Eén totaal voor heel Nederland.", "aanbevolen": True},
    {"label": "Per instelling", "beschrijving": "Alleen bij de DUO-telling; CBS telt landelijk."},
    {"label": "Per provincie van de instelling", "beschrijving": "De provincie waar de instelling staat."},
)

INSTROOM = Profiel(
    "instroom",
    lambda ctx: bool(_INSTROOM.search(ctx.vraag)),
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
                    "beschrijving": "Wie voor het eerst in het hoger onderwijs staat, per instelling en opleiding. "
                    "Doorstroom naar een master telt niet mee.",
                    "aanbevolen": True,
                },
                {
                    "label": CBS_PER_FASE,
                    "beschrijving": "Eerstejaars per opleidingsfase, bachelor en master; niet per instelling of opleiding.",
                },
            ),
            _fase_genoemd,
            alleen_bij=("sector", HO),
        ),
        Dimensie(
            "fase",
            "Fase",
            "Welke opleidingsfase?",
            (
                {"label": "Bachelor en master naast elkaar", "aanbevolen": True},
                {"label": "Alleen bachelor"},
                {"label": "Alleen master"},
            ),
            _fase_genoemd,
            alleen_bij=("definitie", CBS_PER_FASE),
        ),
        Dimensie(
            "definitie_mbo",
            "Instroom",
            "Welke instroom in het mbo bedoel je?",
            (
                {
                    "label": VMBO_CBS,
                    "beschrijving": "Mbo-instromers die een jaar eerder in vmbo-leerjaar 3 of 4 zaten; "
                    "CBS rondt af op tientallen.",
                    "aanbevolen": True,
                },
                {
                    "label": VMBO_DUO,
                    "beschrijving": "Mbo-instromers met een vmbo-diploma, direct of later na het diploma.",
                },
                {
                    "label": ALLE_MBO,
                    "beschrijving": "Alle nieuwe mbo-studenten, met elke vooropleiding; per instelling, en landelijk "
                    "op te tellen.",
                },
            ),
            nooit_bepaald,
            alleen_bij=("sector", MBO),
        ),
        Dimensie("periode", "Periode", "Welk studiejaar?", _PERIODE, periode),
        Dimensie("regio", "Regio", "Waar telt de instroom?", _REGIO, regio),
    ),
)
