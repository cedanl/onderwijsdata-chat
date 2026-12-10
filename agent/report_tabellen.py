"""De tabellen uit het gesprek in het rapport (#1535, besluit 09-12-2026): gekozen in de checklist, eerst gecontroleerd.

Een chattabel is geen uitvoer van één tool, zoals een figuur (agent/report_figuren.py): het model stelde haar samen in
de antwoordtekst, vaak uit meer stappen. Ze komt daarom niet opnieuw uit een stap, maar als tekst die de server zelf
schreef (`rapportselectie.vaste_tabellen`) en gaat pas het rapport in na een eigen controle van elke cel
(`report_checks.tabelproblemen`), tegen het bewijs van de gekozen beurten: hun data in de store, hun rekenbewijs, de
datasetcontext en de waarden van de vaste figuren. De chatcontrole van toen bewijst niet dat de data van het rapport
dezelfde is.

Faalt één cel, dan valt de hele tabel weg, met een vaste regel vooraan in `beantwoordt_niet` (`NIET_GECONTROLEERD`), zoals
een figuur die niet opnieuw lukt (`NIET_OPNIEUW`); het rapport wordt daarom niet geweigerd. Een geslaagde tabel staat
ongewijzigd in het rapport: het model krijgt haar als vaste inhoud en schrijft er alleen een titel en een toelichting bij.
"""

from __future__ import annotations

import json
import logging

from agent.rapportselectie import ChatTabel
from agent.report_checks import tabelproblemen
from core.logging_util import tekst_kenmerk
from tools import store

logger = logging.getLogger(__name__)

NIET_GECONTROLEERD = (
    "Een gekozen tabel uit het gesprek is weggelaten: niet elk getal erin kwam terug in de data van het rapport."
)

# Zoveel rijen per key gaan als bewijs mee; een getal in een rij daarna dekt niets, en de tabel valt dan weg.
MAX_BEWIJSRIJEN = 5000


def databewijs(keys: list[str]) -> list[str]:
    """De data van de keys als toolresultaat voor de controles: per key `data_key` en de rijen, zoals de store ze heeft.

    Zo vindt de rijbinding (`agent/binding.py`) de key, en de getal- en percentagecontrole de waarden."""
    bewijs: list[str] = []
    for key in dict.fromkeys(keys):
        df = store.get(key)
        if df is None or not hasattr(df, "to_dict"):
            continue
        rijen = df.head(MAX_BEWIJSRIJEN).to_dict(orient="records")
        bewijs.append(json.dumps({"data_key": key, "rijen": rijen}, ensure_ascii=False, default=str))
    return bewijs


def controleer(tabellen: list[ChatTabel], bronnen: list[str]) -> tuple[list[ChatTabel], list[str]]:
    """De tabellen die elke controle doorstaan, en per weggevallen tabel de vaste regel."""
    goed: list[ChatTabel] = []
    voorbehoud: list[str] = []
    for tabel in tabellen:
        if problemen := tabelproblemen(tabel.tekst, bronnen):
            # Alleen kenmerken in het log: een cel citeert data en tekst uit het gesprek.
            logger.info(
                "RAPPORT tabel weggelaten  %s  meldingen=%d", tekst_kenmerk(tabel.tekst, "tabel_"), len(problemen)
            )
            voorbehoud.append(NIET_GECONTROLEERD)
        else:
            goed.append(tabel)
    return goed, voorbehoud


def vaste_tabellen_sectie(tabellen: list[ChatTabel] | None, weggevallen: int = 0) -> str:
    """De tabellen uit het gesprek voor de rapportprompt, als markdown zoals in de chat, in de volgorde van het rapport.

    None: de gebruiker koos geen tabellen; dan komt er geen sectie."""
    if tabellen is None:
        return ""
    if tabellen:
        inhoud = "\n\n".join(f"### Tabel {i}\n{t.tekst}" for i, t in enumerate(tabellen, 1))
    else:
        inhoud = "Geen: de gekozen tabellen kwamen niet door de controle. Het rapport heeft geen tabellen."
    if tabellen and weggevallen:
        inhoud += f"\n\n({weggevallen} gekozen tabel(len) kwam(en) niet door de controle en staan niet in het rapport.)"
    return f"""

## Vaste tabellen

{inhoud}
"""
