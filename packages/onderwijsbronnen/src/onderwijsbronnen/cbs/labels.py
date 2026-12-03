"""Het label en de periodestatus naast elke dimensiecode van een CBS-tabel.

    from onderwijsbronnen.cbs import data, met_labels

    df = met_labels(pd.DataFrame(data("85423NED")), "85423NED")

Naast `Geslacht` (`3000`) komt `Geslacht_label` (`Mannen`), naast de tijddimensie `Periodestatus` (`Voorlopig`). De
chat-app doet dit met dezelfde functie, zodat een script buiten de app dezelfde kolommen heeft: een filter of analyse
op `Geslacht_label` draait dan ook daar. Levert CBS een dimensie niet, dan komt er geen kolom: niets raden.
"""

import re
from collections.abc import Callable, Iterable

from . import client

LABEL_SUFFIX = "_label"
PERIODESTATUS = "Periodestatus"

# CBS kapt de Title van een dimensiewaarde zelf af op circa 40 tekens, met "..." of "…" ("04 Recht, administratie, handel
# en za…"). Eerste regel of zin van de Description is dan de volledige naam.
_AFGEKAPT = re.compile(r"^(?P<code>\d+\s+)?(?P<stem>.+?)\s*(?:\.\.\.|…)$")
_EERSTE_ZIN = re.compile(r"^(.+?)(?:\.(?:\s|$)|\r?\n|$)", re.DOTALL)
_MAX_VOLLEDIGE_NAAM = 90


def volledige_titel(titel: str, omschrijving: str | None) -> str:
    """De titel met zijn volledige naam als CBS hem afkapte en de omschrijving met die naam begint; anders ongewijzigd."""
    if not (afgekapt := _AFGEKAPT.match(titel)) or not omschrijving:
        return titel
    if not (zin := _EERSTE_ZIN.match(omschrijving.strip())):
        return titel
    naam = " ".join(zin.group(1).split())
    stem = afgekapt["stem"].casefold()
    if len(naam) > _MAX_VOLLEDIGE_NAAM or len(naam) <= len(stem) or not naam.casefold().startswith(stem):
        return titel
    return f"{afgekapt['code'] or ''}{naam}"


def schone_dimensierijen(rijen: Iterable[dict]) -> list[dict]:
    """Dimensierijen zoals CBS ze geeft, met tekst zonder spaties eromheen en een afgekapte Title voluit."""
    schoon = [{k: v.strip() if isinstance(v, str) else v for k, v in rij.items()} for rij in rijen]
    for rij in schoon:
        if isinstance(rij.get("Title"), str):
            rij["Title"] = volledige_titel(rij["Title"], rij.get("Description"))
    return schoon


def dimensierijen(dataset_id: str, dimensie: str) -> list[dict]:
    """De rijen van een dimensie (Key, Title en waar CBS hem heeft Status), opgeschoond."""
    return schone_dimensierijen(client.get(dataset_id, dimensie))


def met_labels(
    df,
    dataset_id: str,
    definities: dict | None = None,
    rijen: Callable[[str], Iterable[dict]] | None = None,
):
    """`df` met per dimensie `<dimensie>_label` (de Title bij de code) en `Periodestatus` (de Status).

    `definities` zijn de kolomdefinities van `definitions(dataset_id)`; `rijen` geeft per dimensie haar rijen
    (standaard `dimensierijen`). Een dimensie die niet in `df` staat, of zonder titels of status, krijgt geen kolom.
    """
    definities = client.definitions(dataset_id) if definities is None else definities
    haal = rijen if rijen is not None else (lambda dimensie: dimensierijen(dataset_id, dimensie))
    extra = {}
    for dimensie, definitie in definities.items():
        if not (definitie.get("type") or "").endswith("Dimension") or dimensie not in df.columns:
            continue
        dimensie_rijen = list(haal(dimensie))
        if titels := {r["Key"]: r["Title"] for r in dimensie_rijen if r.get("Title")}:
            extra[dimensie + LABEL_SUFFIX] = df[dimensie].map(titels)
        if statussen := {r["Key"]: r["Status"] for r in dimensie_rijen if r.get("Status")}:
            extra[PERIODESTATUS] = df[dimensie].map(statussen)
    return df.assign(**extra)
