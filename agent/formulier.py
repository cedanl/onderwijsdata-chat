"""Het verduidelijkingsformulier (#1304, #1306): alle open vragen bij één vraag in één blok, met één bevestiging.

Eerder kwam elke open dimensie als losse kaart, tot drie na elkaar, en elke klik was een verzoek voor de tempolimiet. Nu
krijgt een vraag hoogstens één formulier: de vragen uit code (agent/scopevraag.py) samen, of het formulier van het
model na de toets in code (`formulier_voorleggen`, agent/modelformulier.py). Per vraag radiobuttons, of vinkjes bij
`meerdere`, een aanbevolen optie die vooraf gekozen staat, en
altijd een vrij "Anders"-antwoord. Een vraag met `alleen_bij` staat er alleen als op een eerdere vraag die optie gekozen is.

Dit module bouwt het formulier, toetst de antwoorden die terugkomen en maakt er de tekst van die het gesprek in gaat:
per vraag de kop en de keuze, zodat `Beurtvraag.met_keuzes` (agent/beurtvraag.py) de vraag met haar keuzes leest zoals
voorheen.
"""

from __future__ import annotations

import itertools
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TypeGuard

from . import verduidelijkstaat

# Hoogstens zoveel vragen in één formulier, uit code en van het model (besluit 7 in #1304).
MAX_VRAGEN = 4
# Hoogstens zoveel formulieren voor één vraag, uit code of van het model (#1304, besluit 4); daarna gaat het model door
# met aannames, die het onder "Uitgangspunt" noemt. De sessiestaat staat in agent/verduidelijkstaat.py.
MAX_RONDES = verduidelijkstaat.MAX_RONDES
# Een vrij antwoord is een korte afbakening, geen nieuwe vraag.
MAX_ANDERS = 300
# Het open formulier in de sessie: wat de server bij `clarification_form` verwacht, en waarmee "Wijzig" terugzet.
# Alleen agent/verduidelijkstaat.py schrijft het.
OPEN = verduidelijkstaat.FORMULIER_OPEN

# De korte naam van een vraag, in het ingeklapte formulier en in de tekst die het gesprek in gaat.
_KOPPEN = {
    "scope": "Instelling of woonplaats",
    "maat": "Maat",
    "keuze": "Keuze",
}

# Wat de gebruiker hoort als het formulier niet (meer) open staat of de antwoorden niet kloppen. Vaste teksten: de
# server noemt geen veld- of optienaam uit het frame terug.
VERLOPEN = "Dit formulier is niet meer open. Stel je vraag opnieuw."
ONGELDIG = "De antwoorden passen niet bij het formulier. Kies per vraag een optie of vul 'Anders' in."


def _optie(optie) -> dict | None:
    if isinstance(optie, str) and optie.strip():
        return {"label": optie.strip()}
    if isinstance(optie, dict) and isinstance(optie.get("label"), str) and optie["label"].strip():
        uit = {"label": optie["label"].strip()}
        if isinstance(optie.get("beschrijving"), str) and optie["beschrijving"].strip():
            uit["beschrijving"] = optie["beschrijving"].strip()
        if optie.get("aanbevolen") is True:
            uit["aanbevolen"] = True
        return uit
    return None


def vraag(
    sleutel: str,
    tekst: str,
    opties: Iterable,
    *,
    kop: str | None = None,
    meerdere: bool = False,
    alleen_bij: dict | None = None,
) -> dict:
    """Eén vraag van het formulier, met precies één aanbevolen optie (de gemarkeerde, anders de eerste)."""
    schoon = [o for o in (_optie(o) for o in opties) if o is not None]
    aanbevolen = next((i for i, o in enumerate(schoon) if o.get("aanbevolen")), 0)
    for i, o in enumerate(schoon):
        o.pop("aanbevolen", None)
        if i == aanbevolen:
            o["aanbevolen"] = True
    uit: dict = {
        "sleutel": sleutel,
        "kop": kop or _KOPPEN.get(sleutel, sleutel.capitalize()),
        "vraag": tekst,
        "opties": schoon,
    }
    if meerdere:
        uit["meerdere"] = True
    if alleen_bij:
        uit["alleen_bij"] = {"vraag": alleen_bij["vraag"], "optie": alleen_bij["optie"]}
    return uit


def _zichtbaar_bij(vragen: list[dict], keuzes: dict[str, str]) -> int:
    """Hoeveel vragen er in beeld staan als `keuzes` (sleutel → gekozen label) gekozen zijn."""
    return sum(
        1 for v in vragen if not v.get("alleen_bij") or keuzes.get(v["alleen_bij"]["vraag"]) == v["alleen_bij"]["optie"]
    )


def max_zichtbaar(vragen: list[dict]) -> int:
    """Het grootste aantal vragen dat bij één reeks keuzes tegelijk in beeld staat: een vraag met `alleen_bij` telt alleen
    in de tak waar ze bij hoort, dus twee takken tellen niet op."""
    ouders = sorted({v["alleen_bij"]["vraag"] for v in vragen if v.get("alleen_bij")})
    labels = {o: [x["label"] for v in vragen if v["sleutel"] == o for x in v["opties"]] or [None] for o in ouders}
    return max(
        (
            _zichtbaar_bij(vragen, dict(zip(ouders, keuze, strict=True)))
            for keuze in itertools.product(*labels.values())
        ),
        default=_zichtbaar_bij(vragen, {}),
    )


def maak(vragen: list[dict]) -> dict:
    """Het formulier met een nieuw `id`; hoogstens MAX_VRAGEN vragen tegelijk zichtbaar. Past het niet, dan valt de laatste
    vraag af (de volgorde is die van belang), met de vragen die van haar afhangen."""
    gekozen = list(vragen)
    while gekozen and max_zichtbaar(gekozen) > MAX_VRAGEN:
        gekozen.pop()
        sleutels = {v["sleutel"] for v in gekozen}
        gekozen = [v for v in gekozen if not v.get("alleen_bij") or v["alleen_bij"]["vraag"] in sleutels]
    return {"id": secrets.token_hex(6), "vragen": gekozen}


def als_tekst(formulier: dict) -> str:
    """Het formulier als tekst voor het gesprek: de assistentbeurt die het model daarna als zijn vraag leest."""
    regels = []
    for v in formulier["vragen"]:
        opties = "; ".join(o["label"] for o in v["opties"])
        regels.append(f"{v['vraag']} ({opties}; of anders)")
    return "\n".join(regels)


@dataclass(frozen=True)
class Antwoord:
    """Het antwoord op één vraag: de gekozen optielabels en eventueel de vrije tekst bij "Anders"."""

    sleutel: str
    kop: str
    labels: tuple[str, ...]
    anders: str | None

    @property
    def waarden(self) -> list[str]:
        return [*self.labels, *([self.anders] if self.anders else [])]


def _gekozen(antwoord: object) -> tuple[list, object] | None:
    """(gekozen labels, anders-tekst) uit één antwoord in het frame; None als het geen geldig object is."""
    if not isinstance(antwoord, dict):
        return None
    keuzes = [antwoord["keuze"]] if "keuze" in antwoord else antwoord.get("keuzes", [])
    if not isinstance(keuzes, list):
        return None
    return keuzes, antwoord.get("anders")


def _zichtbaar(v: dict, labels: dict[str, set[str]]) -> bool:
    bij = v.get("alleen_bij")
    return not bij or bij["optie"] in labels.get(bij["vraag"], set())


def _telling(waarde: object) -> TypeGuard[int]:
    return isinstance(waarde, int) and not isinstance(waarde, bool) and waarde >= 0


def _vraag_klopt(v: object) -> bool:
    if not isinstance(v, dict):
        return False
    bij = v.get("alleen_bij")
    return (
        isinstance(v.get("sleutel"), str)
        and isinstance(v.get("kop"), str)
        and isinstance(v.get("opties"), list)
        and all(isinstance(o, dict) and isinstance(o.get("label"), str) for o in v["opties"])
        and (bij is None or (isinstance(bij, dict) and isinstance(bij.get("vraag"), str) and "optie" in bij))
    )


def klopt_open(open_form: object, berichten: object) -> bool:
    """Heeft het open formulier in de sessie de vorm die `open_formulier` (agent/verduidelijkstaat.py) zet, en valt `na`
    binnen het gesprek? Code zet geen ander formulier; dit vangt een bug af vóór `toets` en de route erop leunen (#1305).
    Een `na` buiten het gesprek wiste anders de verkeerde beurten (None of -1), of liet het formulier weg uit de vraag."""
    if not isinstance(open_form, dict) or not isinstance(berichten, list):
        return False
    id_, na, vragen, keuzes = (open_form.get(k) for k in ("id", "na", "vragen", "keuzes"))
    return (
        isinstance(id_, str)
        and bool(id_)
        and _telling(na)
        and na <= len(berichten)
        and _telling(open_form.get("rondes"))
        and isinstance(keuzes, list)
        and all(isinstance(k, str) for k in keuzes)
        and isinstance(vragen, list)
        and bool(vragen)
        and all(_vraag_klopt(v) for v in vragen)
    )


def toets(formulier: dict, antwoorden: object) -> list[Antwoord] | None:
    """De antwoorden per zichtbare vraag, in de volgorde van het formulier; None als ze niet kloppen.

    Elke zichtbare vraag heeft een antwoord: een of meer labels uit haar opties (meer alleen bij `meerdere`), of een
    vrije tekst bij "Anders". Een antwoord op een onbekende of verborgen vraag, of een label dat er niet staat, maakt het
    geheel ongeldig: dan loopt er niets, en de gebruiker hoort waarom."""
    if not isinstance(antwoorden, dict) or not antwoorden:
        return None
    vragen = {v["sleutel"]: v for v in formulier["vragen"]}
    if any(not isinstance(s, str) or s not in vragen for s in antwoorden):
        return None
    uit: list[Antwoord] = []
    labels: dict[str, set[str]] = {}
    for v in formulier["vragen"]:
        if not _zichtbaar(v, labels):
            if v["sleutel"] in antwoorden:
                return None
            continue
        gekozen = _gekozen(antwoorden.get(v["sleutel"]))
        if gekozen is None:
            return None
        keuzes, anders = gekozen
        geldig = {o["label"] for o in v["opties"]}
        if any(not isinstance(k, str) or k not in geldig for k in keuzes) or len(set(keuzes)) != len(keuzes):
            return None
        if anders is not None and not (isinstance(anders, str) and anders.strip() and len(anders) <= MAX_ANDERS):
            return None
        anders = " ".join(anders.split()) if isinstance(anders, str) else None
        if not keuzes and not anders:
            return None
        if not v.get("meerdere") and len(keuzes) + bool(anders) != 1:
            return None
        labels[v["sleutel"]] = set(keuzes)
        uit.append(Antwoord(v["sleutel"], v["kop"], tuple(keuzes), anders))
    return uit


def tekst(antwoorden: list[Antwoord]) -> str:
    """De antwoorden als de beurt van de gebruiker: per vraag "Kop: keuze", één regel per vraag."""
    return "\n".join(f"{a.kop}: {', '.join(a.waarden)}" for a in antwoorden)
