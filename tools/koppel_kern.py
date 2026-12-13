"""De gedeelde kern van koppel_data (`tools/koppel.py`) en de verrijkingen erna (`tools/koppel_skdb.py`).

De twee kanten van een koppeling, haar uitkomst, de kolomnamen die bezet zijn en de velden die de tekst van koppel_data
uit de aanvullingen overneemt. Hier, zodat koppel.py het register van verrijkingen kan importeren zonder importcyclus.
"""

from dataclasses import dataclass

import pandas as pd

from . import store

KOPPELSTATUS = "koppelstatus"
STAP = "koppeling (koppel_data)"  # het begin van KeyMeta.stap: zo noemt de herkomst de stap
BEIDE = "beide"
# De velden van de tellingen per graad en van de rijen `alleen DUO` (#1231, #1274): de verrijking zet ze, de tekst van
# koppel_data neemt ze over.
PER_GRAAD = "niet_gekoppeld_per_graad"
GEKOPPELD_PER_GRAAD = "gekoppeld_per_graad"
ALLEEN_DUO = "alleen_duo"


@dataclass(frozen=True)
class _Kant:
    """Eén tabel van de koppeling: haar key, haar label in `koppelstatus`, de kolom per sleutel en per sleutel alle
    kolommen die hem dragen (`_kandidaten`)."""

    key: str
    label: str
    df: pd.DataFrame
    kolommen: dict[str, str]
    kandidaten: dict[str, list[str]]

    @property
    def alleen(self) -> str:
        return f"alleen {self.label}"


@dataclass(frozen=True)
class _Uitkomst:
    df: pd.DataFrame
    korrel: dict[str, str]
    kardinaliteit: str
    uniek: dict[str, int]
    zonder_sleutel: dict[str, int]

    @property
    def koppeling(self) -> str:
        """De kardinaliteit van de koppeling, links eerst: one_to_many, zoals relatie haar noemt."""
        return "_to_".join(self.korrel.values())


def _is_koppeling(key: str) -> bool:
    known = store.meta(key)
    return known is not None and (known.stap or "").startswith(STAP)


def _bezet(sleutels: list[str], ander: _Kant) -> set[str]:
    """De namen die een kolom van de ene kant niet mag houden: de sleutels, `koppelstatus` en de kolommen van de andere."""
    return {*sleutels, KOPPELSTATUS} | set(ander.df.columns)


def _hernoeming(kant: _Kant, bezet: set[str]) -> dict[str, str]:
    """Een eigen kolom met een naam die al bezet is, krijgt het label ervoor, zo vaak als nodig: een eerdere koppeling
    heeft zelf al `SKDB_brin` naast `brin`. Alleen de kolommen die een andere naam krijgen."""
    genomen = set(kant.df.columns) | bezet
    nieuw: dict[str, str] = {}
    for k in kant.df.columns:
        if k in bezet:
            naam = f"{kant.label}_{k}"
            while naam in genomen:
                naam = f"{kant.label}_{naam}"
            nieuw[k] = naam
            genomen.add(naam)
    return nieuw
