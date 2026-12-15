#!/usr/bin/env python
"""Toolevaluatie: de vragenset van tests/toolevaluatie direct en via MCP, met pass/fail per vraag en een totaal.

Gebruik:
    uv run --frozen --no-sync python scripts/meet_toolevaluatie.py                 # de vaste set
    uv run --frozen --no-sync python scripts/meet_toolevaluatie.py --vragen x.json # een andere set

Zonder netwerk, model of sleutels. Het script draait de meting als pytest-test (`tests/test_toolevaluatie.py`): daar
zetten de fixtures `gouden` en het netwerkblok de bevroren bronnen klaar, en die buiten pytest nabouwen zou een
tweede kopie van die opzet zijn. De test schrijft het rapport naar een tijdelijk bestand; dit script print het.
Exit 0 als elke vraag slaagt, anders 1.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.toolevaluatie import harnas

TEST = "tests/test_toolevaluatie.py::test_de_set_slaagt_direct_en_via_mcp"


def _argumenten(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--vragen", type=Path, help=f"een andere vragenset (standaard {harnas.VRAGEN.relative_to(ROOT)})"
    )
    return parser.parse_args(argv)


def uitslag(rapport: dict[str, Any] | None, *, pytest_code: int) -> int:
    """Print het rapport en geef de exit-code: 0 alleen als pytest slaagde en geen vraag afwijkt."""
    if rapport is None:
        print(f"De meting schreef geen rapport (pytest exit {pytest_code}); zie de uitvoer hierboven.")
        return 1
    print(harnas.rapport(rapport))
    return 0 if pytest_code == 0 and not rapport["afwijkend"] else 1


def main(argv: list[str] | None = None) -> int:
    args = _argumenten(argv)
    with tempfile.TemporaryDirectory(prefix="toolevaluatie-") as map_:
        uit = Path(map_) / "rapport.json"
        omgeving = os.environ | {"TOOLEVALUATIE_RAPPORT": str(uit)}
        if args.vragen:
            omgeving["TOOLEVALUATIE_VRAGEN"] = str(args.vragen.resolve())
        proces = subprocess.run(
            [sys.executable, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider", "--no-header"],
            cwd=ROOT,
            env=omgeving,
            capture_output=True,
            text=True,
            check=False,
        )
        rapport = json.loads(uit.read_text(encoding="utf-8")) if uit.exists() else None
    if rapport is None:
        print(proces.stdout[-4000:], proces.stderr[-2000:], sep="\n")
    return uitslag(rapport, pytest_code=proces.returncode)


if __name__ == "__main__":
    sys.exit(main())
