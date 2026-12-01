"""Opties die meer profielen gebruiken (#1308): een periode en een regio in de woorden van de vraag.

Een optie die maar bij één profiel hoort, staat in dat profiel; hier staat wat studenten en diploma's delen. Elk
tuple heeft precies één `aanbevolen` (agent/formulier.py).
"""

from __future__ import annotations

PERIODE: tuple[dict, ...] = (
    {
        "label": "Laatste beschikbare jaar",
        "beschrijving": "Het nieuwste studiejaar waarvan de bron cijfers heeft.",
        "aanbevolen": True,
    },
    {"label": "Laatste 5 jaar als trend", "beschrijving": "Eén cijfer per studiejaar, de vijf nieuwste."},
)


def regio_van_studenten(per_instelling: str) -> tuple[dict, ...]:
    """Landelijk, per instelling, per provincie van de instelling of de woonplaats van de student (regel 7 van #1304).

    `per_instelling` zegt wat "Per instelling" in dat profiel betekent: het verschilt per bron."""
    return (
        {"label": "Landelijk", "beschrijving": "Eén totaal voor heel Nederland.", "aanbevolen": True},
        {"label": "Per instelling", "beschrijving": per_instelling},
        {"label": "Per provincie van de instelling", "beschrijving": "De provincie waar de instelling staat."},
        {
            "label": "Woonplaats van de student (provincie)",
            "beschrijving": "De provincie waar de student woont, niet waar de instelling staat (CBS, woonregio).",
        },
    )
