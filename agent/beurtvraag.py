"""De vraag van de beurt: één keer per beurt berekend uit het gesprek en de verduidelijkingsstaat (`bouw`).

Na een verduidelijkingsformulier is het laatste bericht alleen de keuzes ("Sector: mbo"); de vraag van de gebruiker
staat ervoor. Wat de beurt daarom leest, staat hier op één plek, in plaats van op elke plek opnieuw uitgerekend:

- `met_keuzes`: de vraag met de keuzes die erop volgden, de laatste `rondes + 1` vragen; daarop beslissen het formulier
  uit code, het formulier van het model, de taal van het antwoord, de route na het formulier, de Uitgangspunt-regel,
  de plankaart en de afbakening van de vervolgvragen;
- `poortvraag`: de vraag met haar keuzes zonder de optielabels van een formulier uit code, voor de zoekpoort van de
  vo-context en de vraag of de gebruiker om een verklaring vroeg (een label uit code is tekst van code, niet van de
  gebruiker);
- `vorige`: de vraag vóór deze beurt, voor een elliptisch vervolg ("En voor wo?");
- `formulier_mogelijk`: mag er bij deze vraag nog een formulier komen (agent/verduidelijkstaat.py);
- `keuzelabels` (elke keuze los, voor de controle) en `keuzes` (per vraag van het formulier, met haar sleutel);
- `formulierkeuzes`: die keuzes per vraag met de vraag zelf als data (`verduidelijkstaat.Keuzes`), voor de route na het
  formulier en de Uitgangspunt-regel; None als de sessie ze niet bijhoudt, dan lezen die de keuzes in `met_keuzes`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import verduidelijkstaat


def tekst(content) -> str:
    """De tekst van een bericht, ook als de inhoud een lijst blokken is."""
    return (
        " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        if isinstance(content, list)
        else str(content)
    )


def laatste_vraag(messages: list[dict]) -> str:
    """Het laatste bericht van de gebruiker; leeg zonder."""
    return tekst(next((m["content"] for m in reversed(messages) if m.get("role") == "user"), ""))


def vragen(messages: list[dict]) -> list[str]:
    """Alle berichten van de gebruiker in het gesprek, in volgorde."""
    return [tekst(m["content"]) for m in messages if m.get("role") == "user"]


@dataclass(frozen=True)
class Beurtvraag:
    """De vraag van deze beurt, zoals het gesprek en de verduidelijkingsstaat haar bij het begin van de beurt geven."""

    laatste: str  # het laatste bericht van de gebruiker
    vragen: tuple[str, ...]  # alle berichten van de gebruiker, in volgorde
    rondes: int  # verduidelijkingsrondes bij deze vraag
    formulier_mogelijk: bool  # mag er nog een formulier komen, uit code of van het model
    met_keuzes: str  # de vraag met de keuzes die erop volgden
    poortvraag: str  # de vraag met haar keuzes, zonder de optielabels uit code
    vorige: str  # de vraag vóór deze beurt; leeg zonder
    keuzelabels: tuple[str, ...]  # de keuzes, elk los
    keuzes: dict[str, tuple[str, ...]] = field(default_factory=dict, hash=False)  # per vraag van het formulier
    formulierkeuzes: verduidelijkstaat.Keuzes | None = None  # de keuzes als data; None: alleen als tekst


def bouw(messages: list[dict], session: dict) -> Beurtvraag:
    """De vraag van de beurt; één keer per beurt, bij het begin (agent/run.py)."""
    alle = vragen(messages)
    rondes = verduidelijkstaat.rondes(session)
    keuzelabels = tuple(verduidelijkstaat.keuzes(session))
    uit_code = set(verduidelijkstaat.code_opties(session))
    # De vraag met haar keuzes: een gekozen plaats, instelling of jaar hoort bij de vraag.
    deze = alle[-(rondes + 1) :]
    vraag = (deze or [""])[0]
    beurt = rondes + 1
    return Beurtvraag(
        laatste=laatste_vraag(messages),
        vragen=tuple(alle),
        rondes=rondes,
        formulier_mogelijk=verduidelijkstaat.formulier_mogelijk(session),
        met_keuzes=" ".join(deze),
        # Per keuze, niet per beurt: het antwoord op een formulier is één beurt met alle keuzes.
        poortvraag=" ".join([vraag, *(k for k in keuzelabels if k not in uit_code)]),
        vorige=alle[-beurt - 1] if len(alle) > beurt else "",
        keuzelabels=keuzelabels,
        keuzes=verduidelijkstaat.keuzes_per_vraag(session),
        formulierkeuzes=verduidelijkstaat.formulierkeuzes(session, vraag),
    )
