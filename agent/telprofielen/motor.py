"""De motor van de telvraagprofielen (#1304, #1307): per maat een vaste lijst dimensies, alleen wat nog open staat.

Een telvraag als "Hoeveel instroom?" liet het model zelf kiezen wat het afbakende: studiejaar, niveau en regio kwamen
nooit als vraag, en per run anders. Een profiel legt per maat vast welke dimensies er zijn, in welke volgorde, met welke
opties. De motor bepaalt wat de vraag of het profiel van de gebruiker al vastlegt, laat dat weg, past `alleen_bij` toe
en houdt hoogstens `MAX_ZICHTBAAR` vragen tegelijk over. Wat wegvalt, is een aanname van het model, die het onder
"Uitgangspunt" noemt (agent/uitgangspunt.py).

In een gesprek ligt vast waarop het vorige antwoord met data rustte (`Context.vorige`, agent/gespreksafbakening.py,
#1353): het onderwijs, de instelling, de schooljaren en de keuzes op het vorige formulier. Een dimensie die de vraag
zelf open laat, leest de motor daarna op die afbakening, met dezelfde `bepaald` en de vorige keuzes; wat de vraag zelf
noemt, gaat voor. Een vervolgvraag vraagt zo niet opnieuw naar de sector, en komt niet bij de mbo-definitie uit als het
gesprek over het hbo ging.

Een profiel is data: `Dimensie`'s in de volgorde van belang (wat er geteld wordt, wie, wanneer, waar). Wat de vraag al
bepaalt, zegt per dimensie een functie (`bepaald`); die staat in agent/telprofielen/bepaald.py. Opties staan alleen in
een profiel als de bron ze onderscheidt: bij elk profiel staat waar ze vandaan komen.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from .. import formulier
from ..scopevraag import Kaart

if TYPE_CHECKING:
    from ..gespreksafbakening import Gespreksafbakening
    from ..verduidelijkstaat import Keuzes

# Hoogstens zoveel vragen tegelijk zichtbaar in één formulier (#1304, besluit 7): zoveel past op een telefoon.
MAX_ZICHTBAAR = formulier.MAX_VRAGEN


@dataclass(frozen=True)
class Context:
    """Wat de motor van de beurt weet: de vraag met de keuzes van eerder, het profiel van de gebruiker, en waarop het
    vorige antwoord met data in dit gesprek rustte (None: een nieuw gesprek)."""

    vraag: str
    settings: dict = field(default_factory=dict)
    vorige: Gespreksafbakening | None = None
    # De keuzes op het formulier als data (agent/verduidelijkstaat.py), voor de beurt erna: de route en de
    # Uitgangspunt-regel. None: alleen de tekst in `vraag` (een heropend gesprek, of een aanroep met alleen tekst).
    keuzes: Keuzes | None = None


# Wat een dimensie zegt over de vraag: None = nog open; een optielabel = de vraag legt die keuze al vast (voor een
# dimensie die van een ander afhangt); "" = de vraag of het profiel legt haar vast, zonder dat een optie het is.
Bepaald = Callable[[Context], str | None]


@dataclass(frozen=True)
class Dimensie:
    sleutel: str  # ook de sleutel van het antwoord in het formulier
    kop: str  # de korte naam in het ingeklapte formulier en in de tekst die het gesprek in gaat
    vraag: str
    opties: tuple[dict, ...]  # één met `aanbevolen`; label, optioneel `beschrijving`
    bepaald: Bepaald
    meerdere: bool = False
    # (sleutel van een eerdere dimensie, label van haar optie): alleen te tonen bij die keuze. De eerdere dimensie
    # staat vóór deze in het profiel.
    alleen_bij: tuple[str, str] | None = None
    # Het label dat bij deze vraag aanbevolen is, als dat van de vraag afhangt (een rendementsvraag aan het mbo beveelt
    # de diploma's na 3 jaar per eerstejaars aan, een telling het aantal); None laat de optie met `aanbevolen` staan.
    aanbeveling: Callable[[Context], str | None] | None = None
    # De opties zoals deze vraag ze toont, als hun beschrijving van de vraag afhangt (het ho-rendement van het hbo is een
    # andere tabel dan dat van hbo en wo samen); dezelfde labels als `opties`. None toont `opties`.
    opties_bij: Callable[[Context], tuple[dict, ...]] | None = None


@dataclass(frozen=True)
class Profiel:
    naam: str
    herkent: Callable[[Context], bool]
    dimensies: tuple[Dimensie, ...]
    # Een vraag die het profiel herkent, maar die een andere bron beantwoordt (uitval in het ho, de cijfers van één
    # opleiding): dan legt het profiel niets voor. Elke dimensie zonder `alleen_bij` ligt dan vast (""), en wat van haar
    # afhangt, valt met haar weg. Dat geldt ook voor het vorige antwoord: zegt dat het, dan ligt een dimensie die de vraag
    # open laat daarop vast, net als met een eigen `bepaald`.
    zonder_formulier: Callable[[Context], bool] | None = None


def _waarde(profiel: Profiel, d: Dimensie, ctx: Context) -> str | None:
    """Wat de vraag over deze dimensie vastlegt: "" voor een dimensie zonder voorwaarde als het profiel bij deze vraag
    geen formulier geeft (`zonder_formulier`), anders wat `bepaald` leest."""
    if d.alleen_bij is None and profiel.zonder_formulier is not None and profiel.zonder_formulier(ctx):
        return ""
    return d.bepaald(ctx)


def _uit_vorige(profiel: Profiel, d: Dimensie, ctx: Context) -> str | None:
    """Wat het vorige antwoord van het gesprek over deze dimensie vastlegde: een keuze op het vorige formulier die een
    van haar opties is, anders wat `_waarde` op de vorige vraag met haar afbakening leest; None als ook dat niets is."""
    if ctx.vorige is None:
        return None
    labels = {o["label"] for o in d.opties}
    if keuze := next((k for k in ctx.vorige.keuzes if k in labels), None):
        return keuze
    return _waarde(profiel, d, Context(ctx.vorige.tekst, ctx.settings))


def _bekend(profiel: Profiel, ctx: Context) -> tuple[list[Dimensie], dict[str, str]]:
    """De dimensies die nog open staan, en wat de vraag (of anders het vorige antwoord) van de andere al vastlegt
    (sleutel → label of "")."""
    open_, bekend = [], {}
    for d in profiel.dimensies:
        waarde = _waarde(profiel, d, ctx)
        if waarde is None:
            waarde = _uit_vorige(profiel, d, ctx)
        if waarde is None:
            open_.append(d)
        else:
            bekend[d.sleutel] = waarde
    return open_, bekend


def _afhankelijkheden(open_: list[Dimensie], bekend: dict[str, str]) -> list[Dimensie]:
    """Een dimensie die van een vastliggende keuze afhangt, blijft alleen als die keuze de hare is, zonder voorwaarde;
    hangt ze van een open dimensie af die blijft, dan houdt ze haar voorwaarde. Een voorwaarde op een dimensie die er
    niet is, of die zelf wegviel, laat ook deze vallen. De ouder staat voor het kind: één keer in volgorde is genoeg."""
    uit: list[Dimensie] = []
    gebleven: set[str] = set()
    for d in open_:
        if d.alleen_bij is not None:
            ouder, optie = d.alleen_bij
            if ouder in bekend:
                if bekend[ouder] != optie:
                    continue
                d = replace(d, alleen_bij=None)
            elif ouder not in gebleven:
                continue
        uit.append(d)
        gebleven.add(d.sleutel)
    return uit


def _als_vragen(dimensies: list[Dimensie]) -> list[dict]:
    return [
        {
            "sleutel": d.sleutel,
            "opties": list(d.opties),
            "alleen_bij": {"vraag": d.alleen_bij[0], "optie": d.alleen_bij[1]} if d.alleen_bij else None,
        }
        for d in dimensies
    ]


def _opties(d: Dimensie, ctx: Context) -> list[dict]:
    """De opties van de dimensie, met de aanbeveling van deze vraag als die een van haar labels is."""
    opties = d.opties_bij(ctx) if d.opties_bij else d.opties
    label = d.aanbeveling(ctx) if d.aanbeveling else None
    if label not in {o["label"] for o in opties}:
        return [dict(o) for o in opties]
    uit = [{k: v for k, v in o.items() if k != "aanbevolen"} for o in opties]
    for o in uit:
        if o["label"] == label:
            o["aanbevolen"] = True
    return uit


def max_zichtbaar(dimensies: list[Dimensie]) -> int:
    """Het grootste aantal vragen dat bij één reeks keuzes tegelijk in beeld staat (agent/formulier.py)."""
    return formulier.max_zichtbaar(_als_vragen(dimensies))


def vragen(profiel: Profiel, ctx: Context) -> list[Kaart]:
    """De vragen van dit profiel die nog open staan, hoogstens `MAX_ZICHTBAAR` tegelijk.

    Past het niet, dan valt de laatste dimensie van het profiel weg (de volgorde is die van belang): ze is dan een
    aanname van het model onder "Uitgangspunt"."""
    open_, bekend = _bekend(profiel, ctx)
    gekozen = _afhankelijkheden(open_, bekend)
    while gekozen and max_zichtbaar(gekozen) > MAX_ZICHTBAAR:
        gekozen = _afhankelijkheden(gekozen[:-1], {})
    return [
        Kaart(
            d.sleutel,
            d.vraag,
            _opties(d, ctx),
            kop=d.kop,
            meerdere=d.meerdere,
            alleen_bij={"vraag": d.alleen_bij[0], "optie": d.alleen_bij[1]} if d.alleen_bij else None,
        )
        for d in gekozen
    ]
