"""De verduidelijkingsstaat van een vraag in de sessie: de enige plek die haar sleutels schrijft.

Bij één vraag houdt de sessie bij hoeveel verduidelijkingsrondes er waren (`RONDES`), welke keuzes de gebruiker maakte
(`KEUZES`, elke keuze los, en `KEUZES_PER_VRAAG`, per vraag van het formulier), welke optielabels de formulieren uit
code in deze reeks toonden (`CODE_OPTIES`), en welk formulier of plan openstaat (`FORMULIER_OPEN`, `PLAN_OPEN`) of
bevestigd is (`PLAN_BEVESTIGD`). De chatroute (routes/chat.py) en de beurt (agent/run.py) schrijven die sleutels alleen
via de functies hieronder; lezen gaat via `rondes`, `keuzes`, `keuzes_per_vraag`, `formulierkeuzes`, `code_opties` en
`formulier_mogelijk`. `formulierkeuzes` geeft de keuzes per vraag als `Keuzes`: daarop lezen de route na het formulier
en de Uitgangspunt-regel welke optie de gebruiker koos.

Een nieuwe vraag zet de staat terug (`reset_clarify`). "Wijzig" op een formulier zet het aantal rondes en de keuzes
terug naar hoe ze bij het formulier stonden, maar niet `CODE_OPTIES`: dat is een bewuste keuze (docs/architecture-
decisions.md, "Wijzig en de opties uit code").

Dit module importeert niets uit `agent`: `formulier` en `plankaart` nemen hun sleutels hier over.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

# Hoeveel verduidelijkingsrondes de vraag had: een antwoord op een formulier of een losse keuze telt er één.
RONDES = "clarify_rondes"
# De keuzes bij de vraag, elk los ("Hbo", "Bachelor"): voor de controle na het antwoord en de zoekpoort.
KEUZES = "clarify_keuzes"
# Dezelfde keuzes per vraag van het formulier: {sleutel: [label, ...]}; een losse keuze staat onder `LOSSE_KEUZE`.
KEUZES_PER_VRAAG = "clarify_keuzes_per_vraag"
# De optielabels van de formulieren uit code in deze reeks: een keuze daaruit telt niet voor de zoekpoort.
CODE_OPTIES = "clarify_code_opties"
# Het open formulier: wat de server bij `clarification_form` verwacht, en waarmee "Wijzig" terugzet.
FORMULIER_OPEN = "clarify_formulier"
# Het plan dat op "Klopt, ga door" of "Pas aan" wacht, en het plan dat de beurt na "Klopt, ga door" uitvoert.
PLAN_OPEN = "plan_open"
PLAN_BEVESTIGD = "plan_bevestigd"

# Hoogstens zoveel formulieren voor één vraag, uit code of van het model; daarna gaat het model door met aannames, die
# het onder "Uitgangspunt" noemt.
MAX_RONDES = 1
# De sleutel in `KEUZES_PER_VRAAG` van een keuze op de losse verduidelijkingskaart, die geen formuliervraag heeft.
LOSSE_KEUZE = "losse_keuze"


class Formulierantwoord(Protocol):
    """Het antwoord op één vraag van het formulier (`formulier.Antwoord`)."""

    @property
    def sleutel(self) -> str: ...

    @property
    def waarden(self) -> list[str]: ...


@dataclass(frozen=True)
class Keuzes:
    """De keuzes bij een vraag als data, voor de beurt na het formulier (agent/formulierroute.py, de Uitgangspunt-regel in
    agent/uitgangspunt.py): de gekozen labels per vraag van het formulier, en de vraag van de gebruiker zelf, zonder de
    keuzes die erop volgden. Zo zoekt de beurt een gekozen optie niet als woord in de tekst."""

    per_vraag: Mapping[str, tuple[str, ...]] = field(default_factory=dict, hash=False)
    vraag: str = ""

    @property
    def labels(self) -> frozenset[str]:
        """Alle gekozen labels (en vrije antwoorden), van elke vraag."""
        return frozenset(label for labels in self.per_vraag.values() for label in labels)

    def eerste(self, labels: Iterable[str]) -> str | None:
        """Het eerste van `labels` dat de gebruiker koos, in de volgorde van `labels`; None als geen."""
        gekozen = self.labels
        return next((label for label in labels if label in gekozen), None)


# ── Lezen ─────────────────────────────────────────────────────────────────────


def rondes(session: dict) -> int:
    """Het aantal verduidelijkingsrondes bij de vraag; 0 zonder."""
    return session.get(RONDES, 0)


def keuzes(session: dict) -> list[str]:
    """De keuzes bij de vraag, elk los, in volgorde; de lijst van de sessie zelf, of een lege."""
    return session.get(KEUZES, [])


def keuzes_per_vraag(session: dict) -> dict[str, tuple[str, ...]]:
    """De keuzes bij de vraag per vraag van het formulier: {sleutel: (label, ...)}."""
    return {sleutel: tuple(labels) for sleutel, labels in (session.get(KEUZES_PER_VRAAG) or {}).items()}


def formulierkeuzes(session: dict, vraag: str) -> Keuzes | None:
    """De keuzes bij de vraag als data, met `vraag` de vraag zelf. None als de sessie ze niet bijhoudt (een sessie zonder
    verduidelijkingsstaat, zoals bij een aanroep met alleen tekst): dan lezen de route en de Uitgangspunt-regel de keuzes
    uit de vraag met haar keuzes als tekst, zoals in een heropend gesprek."""
    if KEUZES_PER_VRAAG not in session:
        return None
    return Keuzes(keuzes_per_vraag(session), vraag)


def code_opties(session: dict) -> list[str]:
    """De optielabels van de formulieren uit code in deze reeks."""
    return session.get(CODE_OPTIES, [])


def formulier_mogelijk(session: dict) -> bool:
    """Mag er bij deze vraag nog een formulier komen, uit code of van het model? Niet na `MAX_RONDES` rondes."""
    return rondes(session) < MAX_RONDES


# ── Schrijven ─────────────────────────────────────────────────────────────────


def reset_clarify(session: dict) -> None:
    """Een nieuwe vraag: geen rondes, geen keuzes en geen optielabels uit code meer."""
    session[RONDES] = 0
    session[KEUZES] = []
    session[CODE_OPTIES] = []
    session[KEUZES_PER_VRAAG] = {}


def sluit_open(session: dict) -> None:
    """Een nieuwe vraag: een plan of formulier dat nog openstond, en een bevestigd plan, zijn voorbij."""
    session.pop(PLAN_OPEN, None)
    session.pop(PLAN_BEVESTIGD, None)
    session.pop(FORMULIER_OPEN, None)


def sluit_plan(session: dict) -> None:
    """Het open plan is voorbij: beantwoord, aangepast, of er kwam iets anders."""
    session.pop(PLAN_OPEN, None)


def sluit_formulier(session: dict) -> None:
    """Het open formulier is voorbij."""
    session.pop(FORMULIER_OPEN, None)


def vergeet_bevestigd_plan(session: dict) -> None:
    """Een bevestigd plan geldt voor de beurt die het uitvoert, niet voor een volgende kaart of vraag."""
    session.pop(PLAN_BEVESTIGD, None)


def open_plan(session: dict, plan: dict) -> None:
    """Het plan wacht in de sessie op "Klopt, ga door" of "Pas aan"."""
    session[PLAN_OPEN] = plan


def bevestig_plan(session: dict, plan: dict) -> None:
    """ "Klopt, ga door": het plan is niet meer open, de volgende beurt voert het uit."""
    session.pop(PLAN_OPEN, None)
    session[PLAN_BEVESTIGD] = plan


def open_formulier(session: dict, form: dict, na: int) -> None:
    """Het formulier staat open, met hoe het gesprek erbij stond: `na` (het aantal berichten), de rondes en de keuzes.
    Zo kan "Wijzig" het antwoord op dit formulier vervangen zonder dat de eerste keuze in de vraag blijft hangen."""
    session[FORMULIER_OPEN] = {
        **form,
        "na": na,
        "rondes": rondes(session),
        "keuzes": list(keuzes(session)),
        "keuzes_per_vraag": {sleutel: list(labels) for sleutel, labels in keuzes_per_vraag(session).items()},
    }


def voeg_code_opties_toe(session: dict, labels: Iterable[str]) -> None:
    """De optielabels van een formulier uit code: een keuze daaruit is tekst van code, niet van de gebruiker."""
    session.setdefault(CODE_OPTIES, []).extend(labels)


def kies(session: dict, keuze: str) -> None:
    """Een keuze op de losse verduidelijkingskaart: een ronde erbij, en de keuze bij de andere."""
    session[RONDES] = rondes(session) + 1
    session.setdefault(KEUZES, []).append(keuze)
    per_vraag = session.setdefault(KEUZES_PER_VRAAG, {})
    per_vraag[LOSSE_KEUZE] = [*per_vraag.get(LOSSE_KEUZE, []), keuze]


def beantwoord_formulier(session: dict, open_form: dict, antwoorden: Sequence[Formulierantwoord]) -> bool:
    """Het antwoord op het open formulier, ook na "Wijzig": de rondes en de keuzes van het formulier plus dit antwoord.

    `CODE_OPTIES` blijft staan (zie boven). Geeft terug of het formulier al beantwoord was (dan is dit "Wijzig"), en
    markeert het als beantwoord."""
    session[RONDES] = open_form["rondes"] + 1
    # Elke keuze los, voor de controle na het antwoord en de zoekpoort, niet de hele beurt.
    session[KEUZES] = [*open_form["keuzes"], *(w for a in antwoorden for w in a.waarden)]
    session[KEUZES_PER_VRAAG] = {
        **(open_form.get("keuzes_per_vraag") or {}),
        **{a.sleutel: list(a.waarden) for a in antwoorden},
    }
    wijzig = open_form.get("beantwoord", False)
    open_form["beantwoord"] = True
    return wijzig
