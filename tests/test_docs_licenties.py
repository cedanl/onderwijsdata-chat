"""Elke bron in docs/databronnen.md noemt haar licentie, of zegt dat die onbekend is.

Een `##`-sectie met een rij `| Toegang |` beschrijft een bron. Zo'n sectie heeft een rij of regel met "Licentie", of
noemt een licentienaam (CC0, CC BY, leveringsvoorwaarden); een licentie in de rij Toegang telt ook. Een sectie die
bewust geen licentie noemt, staat met reden in UITZONDERINGEN.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATABRONNEN = ROOT / "docs" / "databronnen.md"

# Een rij of regel met het woord Licentie (tabelrij, vet of cursief label), of een licentienaam.
LICENTIE = re.compile(
    r"^\| Licentie \||\*\*Licentie|\*Licentie|\bCC0\b|\bCC BY\b|[Ll]everingsvoorwaarden", re.MULTILINE
)

# Sectiekop (zonder "## ") -> reden waarom de sectie geen licentie hoeft te noemen.
UITZONDERINGEN: dict[str, str] = {}


def _bronsecties() -> dict[str, str]:
    tekst = DATABRONNEN.read_text(encoding="utf-8")
    delen = re.split(r"^## (.+)$", tekst, flags=re.MULTILINE)
    secties = dict(zip(delen[1::2], delen[2::2], strict=True))
    return {kop: inhoud for kop, inhoud in secties.items() if re.search(r"^\| Toegang \|", inhoud, re.MULTILINE)}


def test_er_zijn_bronsecties():
    assert len(_bronsecties()) >= 10, "de test herkent geen bronsecties meer: hij bewaakt dan niets"


def test_elke_bronsectie_noemt_een_licentie():
    zonder = [
        kop for kop, inhoud in _bronsecties().items() if kop not in UITZONDERINGEN and not LICENTIE.search(inhoud)
    ]
    assert not zonder, f"docs/databronnen.md: deze bronnen noemen geen licentie (of 'onbekend'): {zonder}"


def test_uitzonderingen_bestaan_nog():
    verouderd = [kop for kop in UITZONDERINGEN if kop not in _bronsecties()]
    assert not verouderd, f"uitzondering voor een sectie die er niet (meer) is: {verouderd}"


def test_roa_heeft_licentierij_met_doi():
    roa = next(inhoud for kop, inhoud in _bronsecties().items() if kop.startswith("ROA"))
    assert "| Licentie | CC BY 4.0 (DataverseNL, doi:10.34894/DVQTOG) |" in roa
