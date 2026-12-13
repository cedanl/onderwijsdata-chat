"""De vaste dashboards in één lijst (#1681): routes/instellingen.py maakt er de eindpunten /api/dashboard/<naam> van en
core/dashboard_opwarmen.py warmt ze op. Tot #1681 hield elk van die twee een eigen lijst bij.

Per dashboard de naam van het eindpunt, de lader en, als die er is, de omgevingsregel van de bron: de naam van een
functie in tools/beschikbaarheid.py. Staat die regel uit, dan bestaat het eindpunt niet (404) en wordt het niet
opgewarmd. Routes en opwarmen lezen de lijst en de regel bij elke aanroep, zodat een test ze kan vervangen.

`wis_caches` leegt de caches van de dashboardladers (de DUO-bestanden in `duo_bronnen`), voor tests/conftest.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import tools.beschikbaarheid as beschikbaarheid

from . import arbeidsmarktmatch, duo_bronnen, financien, nationaal, opleidingen, personeel, regio, rendement


@dataclass(frozen=True)
class Dashboard:
    naam: str  # het eindpunt: /api/dashboard/<naam>
    lader: Callable[[str], dict]
    bron: str | None = None  # de regel in tools/beschikbaarheid.py die aan moet staan; None: altijd

    @property
    def regel(self) -> Callable[[], bool] | None:
        """De omgevingsregel van de bron, nu opgezocht; None als het dashboard er geen heeft."""
        return getattr(beschikbaarheid, self.bron) if self.bron else None

    def aan(self) -> bool:
        return self.regel is None or self.regel()


# In de volgorde van de eindpunten in docs/api.md en docs/dashboards.md.
DASHBOARDS: tuple[Dashboard, ...] = (
    Dashboard("regio", regio.load_dashboard_regio),
    Dashboard("nationaal", nationaal.load_dashboard_nationaal),
    Dashboard("rendement", rendement.load_dashboard_rendement),
    Dashboard("arbeidsmarktmatch", arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch),
    Dashboard("financien", financien.load_dashboard_financien, "financien"),
    Dashboard("personeel", personeel.load_dashboard_personeel, "wo_personeel"),
    Dashboard("opleidingen", opleidingen.load_dashboard_opleidingen, "studiekeuze"),
)


def dashboard(naam: str) -> Dashboard:
    """Het dashboard met deze naam uit `DASHBOARDS`; een naam die er niet in staat, is een fout in de code."""
    return next(d for d in DASHBOARDS if d.naam == naam)


def caches() -> tuple:
    """De caches van de dashboardladers, met naam: tests/test_dashboard_register.py houdt de lijst compleet."""
    return duo_bronnen.CACHES


def wis_caches() -> None:
    for cache in caches():
        cache.cache_clear()
