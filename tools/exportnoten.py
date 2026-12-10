"""De herkomstregels boven een export: één functie voor de tabel-CSV en de CSV bij een grafiek of kaart (#809).

De CSV bij een grafiek had alleen bron, selecties en afronding (`store.herkomst`); de inhoudshash (#715) en de
md5 van het DUO-bestand (#717) stonden alleen boven de tabel-CSV. Twee paden liepen zo uit elkaar. Wat alleen bij
de tabel-CSV hoort (de herlaadnotitie per gebruiker, de prognosenoot bij afgeronde cellen) blijft in csv_export.
"""

from . import inhoudshash, ondergrens, store

# Wat de CSV zegt als de tabel afgekapt is (BEV-08): in de taal van wie het bestand opent, niet de
# aanwijzing voor de tool (store.ONVOLLEDIG). Een compleet bestand krijgt geen regel: dat is het gewone geval.
ONVOLLEDIG_EXPORT = (
    "Onvolledig bestand: de bron levert deze data in delen en dit bestand bevat alleen het eerste deel. "
    "Aantallen, sommen en totalen die je hieruit berekent, kloppen dus niet."
)

# De hash van het geladen bronbestand (KeyMeta.bronhash) per bron: de md5 van een DUO-bestand (#717), de sha256 van de
# export van de Studiekeuzedatabase (#981). Een SKDB-hash heet nooit "md5 van het DUO-bestand".
_BRONHASH = {
    "duo": (
        "md5 van het DUO-bestand{welke}: {hash} (zoals DUO het levert, na te rekenen met md5sum; "
        "zie docs/reproducibility.md)"
    ),
    "skdb": (
        "sha256 van de export van de Studiekeuzedatabase{welke}: {hash} (het ZIP-bestand van LCSK zoals de app het "
        "ophaalde, na te rekenen met sha256sum; zie docs/reproducibility.md)"
    ),
}


def _hashregels(bron: str, known: store.KeyMeta, meerdere: bool, met_resource: bool = False) -> list[str]:
    """De inhoudshash of de hash van het bronbestand (DUO-md5, SKDB-sha256) van één geladen tabel; bij meer bronnen
    met de dataset erbij, anders zijn ze niet uit elkaar te houden, en met de resource als twee bronnen dezelfde dataset
    zijn (de bestanden van een keuze per jaar, #1491). Een hash die bij het afleiden is vastgelegd, gaat voor (#985):
    de tabel kan al weg zijn."""
    resource = f", resource {known.resource}" if met_resource and known.resource is not None else ""
    welke = f" ({known.dataset}{resource})" if meerdere else ""
    regels = []
    if inhoud := known.inhoudshash or inhoudshash.hash_van(bron):
        regels.append(
            f"inhoudshash van de brontabel{welke}: {inhoud} (sha256 van df.to_csv(index=False), eerste 12 tekens; "
            "zie docs/reproducibility.md)"
        )
    if known.bronhash:
        regels.append(_BRONHASH.get(known.bron, _BRONHASH["duo"]).format(welke=welke, hash=known.bronhash))
    return regels


def herkomstregels(key: str) -> list[str]:
    """Bron, selecties, afronding, inhoudshash of de hash van het bronbestand (DUO-md5, SKDB-sha256), afkap en
    onderdrukte cellen van `key`, zonder '#'.

    Over elke geladen tabel achter `key`, niet alleen die van de eerste ouder (#977): een koppeling van SKDB met DUO
    noemt LCSK met de sha256 van haar export en de md5 van het DUO-bestand, in welke volgorde het script ze ook las.
    Ook als de store een van die tabellen intussen kwijt is: de keten staat vastgelegd in de meta van `key` (#985).
    """
    regels = store.herkomst(key)
    bronnen = store.bronnen(key)
    datasets = [known.dataset for _, known in bronnen]
    for bron, known in bronnen:
        regels += _hashregels(bron, known, len(bronnen) > 1, datasets.count(known.dataset) > 1)
    known = store.meta(key)
    if known is not None and not known.volledig:
        regels.append(ONVOLLEDIG_EXPORT)
    # Hoeveel onderdrukte cellen in de selectie vallen, of expliciet geen (#1279): dezelfde regel als in het antwoord.
    return regels + ondergrens.selectieregels(key)
