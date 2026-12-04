"""Het pakket onderwijsbronnen draagt dezelfde licentie als de repo: EUPL-1.2, zoals LICENSE en CITATION.cff.

De metadata zei MIT terwijl de meegeleverde LICENSE de EUPL-1.2 is; pip, PyPI-spiegels en licentiescanners lezen de
metadata. Deze tests vergelijken pyproject.toml met CITATION.cff en bouwen het wiel om te zien wat er werkelijk in
METADATA staat.
"""

import re
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAKKET = ROOT / "packages" / "onderwijsbronnen"


def _pyproject() -> dict:
    return tomllib.loads((PAKKET / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def _citation_licentie() -> str:
    m = re.search(r"^license:\s*[\"']?([^\"'\s]+)", (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.MULTILINE)
    assert m, "CITATION.cff heeft geen license-regel"
    return m.group(1)


def test_pakketlicentie_is_dezelfde_als_in_citation_cff():
    licentie = _pyproject()["license"]
    assert isinstance(licentie, str), f"license moet een SPDX-expressie zijn (PEP 639), geen tabel: {licentie!r}"
    assert licentie == _citation_licentie()


def test_pakket_levert_zijn_licentietekst_mee():
    bestanden = _pyproject()["license-files"]
    assert bestanden == ["LICENSE"]
    assert "EUROPEAN UNION PUBLIC LICENCE v. 1.2" in (PAKKET / "LICENSE").read_text(encoding="utf-8")


def test_gebouwd_wiel_heeft_eupl_en_geen_mit(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv ontbreekt: het wiel kan hier niet gebouwd worden")
    subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(tmp_path), str(PAKKET)], check=True, capture_output=True, timeout=300
    )
    (wiel,) = tmp_path.glob("onderwijsbronnen-*.whl")
    with zipfile.ZipFile(wiel) as zf:
        naam = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
        metadata = zf.read(naam).decode("utf-8")
        assert any(n.endswith(".dist-info/licenses/LICENSE") for n in zf.namelist())
    kop = metadata.split("\n\n", 1)[0].splitlines()
    assert "License-Expression: EUPL-1.2" in kop
    assert not [r for r in kop if "MIT" in r], [r for r in kop if "MIT" in r]
