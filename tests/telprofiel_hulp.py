"""Gedeeld door de tests van de telvraagprofielen (#1308): het register, het formulier van een vraag en de vaste regels.

De regels gelden voor elk profiel (#1304): hoogstens vier vragen tegelijk zichtbaar, 2 tot 4 opties met precies één
aanbevolen, geen dubbele labels, en twee aanroepen geven woordelijk hetzelfde.
"""

from agent import formulier
from agent import scopevraag as module
from agent.scopevraag import Kaart
from agent.telprofielen import kies, profielvragen
from agent.telprofielen.motor import MAX_ZICHTBAAR, Context, Profiel
from agent.vaste_vragen import vaste_vragen
from tools import instelling

REGISTER = [
    {"naam": "Hogeschool van Amsterdam", "type": "hbo", "aliassen": ["HvA"]},
    {"naam": "Universiteit Leiden", "type": "wo", "aliassen": []},
    {"naam": "ROC van Amsterdam", "type": "mbo", "aliassen": ["ROCvA"]},
]


def zet_register(monkeypatch) -> None:
    monkeypatch.setattr(module, "get_all", lambda: REGISTER)
    monkeypatch.setattr(instelling, "get_all", lambda: REGISTER)


def sleutels(vraag: str, settings: dict | None = None) -> list[str]:
    return [k.slot for k in vaste_vragen(vraag, settings)]


def aanbevolen(vraag: str, settings: dict | None = None) -> list[tuple[str, list[str]]]:
    """Per formuliervraag van `profielvragen` de sleutel en de aanbevolen optie(s)."""
    return [
        (k.slot, [o["label"] for o in k.opties if o.get("aanbevolen")]) for k in profielvragen(vraag, settings) or []
    ]


# De schrijfwijzen van mbo-niveau 4 (#1609): elk moet hetzelfde formulier geven als "mbo 4".
MBO4_SCHRIJFWIJZEN = ("mbo-4", "mbo4", "Mbo4", "mbo-niveau 4", "mbo 4")


def profielnaam(vraag: str) -> str | None:
    """De naam van het profiel dat de vraag krijgt; None zonder profiel."""
    profiel = kies(Context(vraag))
    return profiel.naam if profiel else None


def formulier_van(kaarten: list[Kaart]) -> dict:
    """Het formulier zoals de beurt het maakt (agent/run.py)."""
    return formulier.maak(
        [
            formulier.vraag(k.slot, k.vraag, k.opties, kop=k.kop, meerdere=k.meerdere, alleen_bij=k.alleen_bij)
            for k in kaarten
        ]
    )


def controleer_vaste_regels(vraag: str) -> None:
    """Kaal: hoogstens vier tegelijk zichtbaar, één aanbevolen per vraag, 2 tot 4 opties, unieke labels, stabiel."""
    kaarten = vaste_vragen(vraag)
    assert kaarten, vraag
    assert kaarten == vaste_vragen(vraag)
    assert formulier.max_zichtbaar(formulier_van(kaarten)["vragen"]) <= MAX_ZICHTBAAR
    for kaart in kaarten:
        labels = [o["label"] for o in kaart.opties]
        assert 2 <= len(labels) <= 4, kaart.slot
        assert len(labels) == len(set(labels)), kaart.slot
        assert sum(bool(o.get("aanbevolen")) for o in kaart.opties) == 1, kaart.slot


def controleer_profiel(profiel: Profiel) -> None:
    """Elke dimensie van het profiel heeft een uniek label per optie, een beschrijving en precies één aanbevolen."""
    sleutels_ = [d.sleutel for d in profiel.dimensies]
    assert len(sleutels_) == len(set(sleutels_))
    for d in profiel.dimensies:
        labels = [o["label"] for o in d.opties]
        assert 2 <= len(labels) <= 4, d.sleutel
        assert len(labels) == len(set(labels)), d.sleutel
        assert sum(bool(o.get("aanbevolen")) for o in d.opties) == 1, d.sleutel
        if d.alleen_bij:
            ouder, optie = d.alleen_bij
            vorige = sleutels_[: sleutels_.index(d.sleutel)]
            assert ouder in vorige, d.sleutel
            assert optie in [o["label"] for x in profiel.dimensies if x.sleutel == ouder for o in x.opties], d.sleutel
            assert next(x for x in profiel.dimensies if x.sleutel == ouder).alleen_bij is None, d.sleutel
