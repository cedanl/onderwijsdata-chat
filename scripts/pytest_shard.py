#!/usr/bin/env python
"""Verdeelt de testbestanden van tests/ over M CI-jobs: één deel per aanroep, een pad per regel.

Eén pytest-proces met alle ~9.700 tests piekte op 940 MB (gemeten 30-11-2026) en werd op een volle runner OOMKilled.
Met twee delen draait elk proces de helft. De verdeling is afwisselend over de gesorteerde lijst (bestand i hoort bij
deel i mod M), zodat een rij bij elkaar horende bestanden niet in één deel belandt. `tests/test_pytest_shard.py`
bewaakt dat elk testbestand in precies één deel zit.

Gebruik: pytest $(python scripts/pytest_shard.py 1 2) -q
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def testbestanden() -> list[str]:
    """Alle testbestanden die pytest onder tests/ verzamelt, gesorteerd en relatief aan de repo."""
    return sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").rglob("test_*.py"))


def deel(nummer: int, aantal: int) -> list[str]:
    """Deel `nummer` (1..aantal) van de testbestanden."""
    if not 1 <= nummer <= aantal:
        raise ValueError(f"deel {nummer} van {aantal} bestaat niet")
    return [pad for i, pad in enumerate(testbestanden()) if i % aantal == nummer - 1]


if __name__ == "__main__":
    nummer, aantal = (int(a) for a in sys.argv[1:3])
    print("\n".join(deel(nummer, aantal)))
