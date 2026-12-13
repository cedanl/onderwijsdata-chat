"""Personeel per jaar uit de WOPI-records (#936, #1682): de rekenstappen van onderwijsdata-chat (get_wo_personeel, het
dashboard Mijn instelling) en van de snippet die een gebruiker zelf draait, één implementatie.

    from onderwijsbronnen import unl

    df = unl.load("functie", gezo="excl")
    df = df[(df["jaar"] == 2025) & (df["brin"] == "21PD")]   # de selectie: jaar of reeks, en de instelling
    uit = unl.personeel_per_jaar(df, "fte", "wp_obp")

- Elk getal is een som over de records van de draaitabellen (`load`), nooit over getoonde cellen met een rij "Totaal".
  De kolom `totaal` is altijd de som over de records zelf, nooit over de groepen.
- Wetenschappelijk personeel en OBP, vast en tijdelijk met het aandeel tijdelijk, en het aandeel vrouwen rekent deze
  code uit; fte op twee decimalen, personen als geheel getal.
- Breuken in de reeks: met GEZO is een jaar vóór 2006 niet vergelijkbaar, vast/tijdelijk bestaat vanaf 2003
  (`reeks_vanaf`).

Vraagt pandas (`onderwijsbronnen[analyse]`).
"""

from __future__ import annotations

UITSPLITSINGEN = ("geen", "wp_obp", "functie", "vast_tijdelijk", "geslacht", "leeftijd")
# De kolom waarop een uitsplitsing groepeert; wp_obp is een afgeleide kolom (zie `personeel_per_jaar`).
KOLOM = {"functie": "functie", "vast_tijdelijk": "aanstelling", "leeftijd": "leeftijd"}
GEZO_VANAF = 2006  # vóór 2006 gingen de medische faculteiten over naar de umc's: "incl" is daar niet vergelijkbaar
AANSTELLING_VANAF = 2003  # vast/tijdelijk bestaat vanaf 2003; daarvoor staat er "n.b."


def reeks_vanaf(gezo: str, uitsplitsing: str) -> int | None:
    """Het eerste jaar waarmee een reeks vergelijkbaar is, na de breuk in de reeks: met GEZO 2006, vast/tijdelijk 2003
    (het laatste van beide); None als de variant geen breuk heeft."""
    grenzen = [GEZO_VANAF] * (gezo == "incl") + [AANSTELLING_VANAF] * (uitsplitsing == "vast_tijdelijk")
    return max(grenzen) if grenzen else None


def personeel_per_jaar(totaal, maat: str, uitsplitsing: str = "geen", vrouwen=None):
    """De cijfers per jaar: een som van `maat` ("fte" of "personen") over de records, per groep van de uitsplitsing.

    `totaal` en `vrouwen` zijn tidy records van `load` (één tabel, één GEZO-variant), al beperkt tot de gekozen jaren
    en instelling. `vrouwen` alleen bij de uitsplitsing "geslacht": de vrouwen komen uit een eigen tabel van dezelfde
    variant.
    """
    if uitsplitsing not in UITSPLITSINGEN:
        raise ValueError(f"onbekende uitsplitsing {uitsplitsing!r}; kies uit {list(UITSPLITSINGEN)}")
    uit = totaal.groupby("jaar")[maat].sum().rename("totaal").to_frame()
    if uitsplitsing == "wp_obp":
        groep = totaal["functie"].eq("OBP").map({True: "obp", False: "wetenschappelijk_personeel"})
        uit = uit.join(totaal.groupby(["jaar", groep])[maat].sum().unstack(fill_value=0))
    elif uitsplitsing in KOLOM:
        uit = uit.join(totaal.groupby(["jaar", KOLOM[uitsplitsing]])[maat].sum().unstack(fill_value=0))
    elif uitsplitsing == "geslacht" and vrouwen is not None:
        uit["vrouwen"] = vrouwen.groupby("jaar")[maat].sum()
        uit["vrouwen"] = uit["vrouwen"].fillna(0)
        uit["aandeel_vrouwen_procent"] = (100 * uit["vrouwen"] / uit["totaal"]).round(1)
    uit = uit.fillna(0).reset_index()
    waarden = [k for k in uit.columns if k not in ("jaar", "aandeel_vrouwen_procent")]
    uit[waarden] = uit[waarden].round(2) if maat == "fte" else uit[waarden].astype(int)
    if uitsplitsing == "vast_tijdelijk":
        # Over vast plus tijdelijk, zonder de restpost 'onbekend'; zonder bekende aanstelling leeg (NaN), geen 0.
        bekend = uit.get("vast", 0) + uit.get("tijdelijk", 0)
        uit["aandeel_tijdelijk_procent"] = (100 * uit.get("tijdelijk", 0) / bekend).round(1)
    return uit
