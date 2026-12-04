"""Een DUO-plaatsnaam in de vorm voor het scherm (core/plaatsnaam.py)."""

import pytest

from core.plaatsnaam import plaatsnaam


@pytest.mark.parametrize(
    ("duo", "scherm"),
    [
        ("'S-GRAVENHAGE", "'s-Gravenhage"),
        ("S GRAVENHAGE", "'s-Gravenhage"),
        ("'S-HERTOGENBOSCH", "'s-Hertogenbosch"),
        ("VELP GLD", "Velp"),
        ("HENGELO OV", "Hengelo"),
        ("BERGEN NH", "Bergen"),
        ("ETTEN-LEUR", "Etten-Leur"),
        ("ALPHEN AAN DEN RIJN", "Alphen aan den Rijn"),
        ("CAPELLE AAN DEN IJSSEL", "Capelle aan den IJssel"),
        ("IJSSELSTEIN", "IJsselstein"),
        ("DEN HAAG", "Den Haag"),
        ("UTRECHT", "Utrecht"),
        ("SNEEK", "Sneek"),
        ("", ""),
    ],
)
def test_plaatsnaam(duo, scherm):
    assert plaatsnaam(duo) == scherm


def test_een_provinciecode_alleen_is_geen_achtervoegsel():
    assert plaatsnaam("GR") == "Gr"
