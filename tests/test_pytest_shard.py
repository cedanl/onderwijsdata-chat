"""De CI draait de tests in delen (scripts/pytest_shard.py); een bestand dat in geen deel valt, draait nergens."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("pytest_shard", ROOT / "scripts" / "pytest_shard.py")
assert _spec is not None and _spec.loader is not None
shard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shard)


@pytest.mark.parametrize("aantal", [1, 2, 3])
def test_elk_testbestand_zit_in_precies_een_deel(aantal):
    alle = shard.testbestanden()
    delen = [shard.deel(n, aantal) for n in range(1, aantal + 1)]

    gedeeld = [pad for deel in delen for pad in deel]
    assert sorted(gedeeld) == alle
    assert len(set(gedeeld)) == len(gedeeld)


def test_de_delen_zijn_ongeveer_even_groot():
    een, twee = shard.deel(1, 2), shard.deel(2, 2)

    assert abs(len(een) - len(twee)) <= 1


def test_een_deel_buiten_het_bereik_is_een_fout():
    with pytest.raises(ValueError):
        shard.deel(3, 2)
