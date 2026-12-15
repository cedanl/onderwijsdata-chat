"""Het niveaubestand wo naast de gouden bronnen: gedeeld door de toolevaluatie en de tests van de MCP-datatools.

De bevroren DUO-bestanden van de fixture `gouden` hebben geen niveaubestand per opleiding (DUO p01hoinges bestand 5).
Dit kleine bestand in die vorm staat ernaast, zodat een vraag per opleiding en een onderdrukte cel (-1) zonder netwerk
te beantwoorden zijn.
"""

import pandas as pd

UU, ROC = "Universiteit Utrecht", "ROC Mondriaan"
_KOLOMMEN = [
    "STUDIEJAAR", "PROVINCIENAAM", "GEMEENTENUMMER", "GEMEENTENAAM", "SOORT_INSTELLING", "TYPE_HOGER_ONDERWIJS",
    "INSTELLINGSCODE_ACTUEEL", "INSTELLINGSNAAM_ACTUEEL", "ONDERDEEL", "SUBONDERDEEL", "OPLEIDINGSCODE_ACTUEEL",
    "OPLEIDINGSNAAM_ACTUEEL", "AANTAL_INGESCHREVENEN",
]  # fmt: skip
_B_RECHT, _M_RECHT, _GENEESKUNDE = (
    ("50400", "B Rechtsgeleerdheid"),
    ("60400", "M Rechtsgeleerdheid"),
    ("56551", "B Geneeskunde"),
)


def _rij(jaar, opleiding, aantal, onderdeel="RECHT", instelling=("21PD", UU)):
    return (jaar, "Utrecht", "0344", "Utrecht", "reguliere inst.", "bachelor", *instelling, onderdeel, "n.v.t.",
            *opleiding, aantal)  # fmt: skip


# B Rechtsgeleerdheid van de UU: 2021 één rij; 2022 twee rijen (1250 + 30); 2023 een onderdrukte cel naast 1300.
# Dezelfde opleiding bij een andere instelling telt niet mee.
NIVEAU_WO = pd.DataFrame(
    [
        _rij(2021, _B_RECHT, 1200),
        _rij(2021, _M_RECHT, 400),
        _rij(2021, _GENEESKUNDE, 1800, onderdeel="GEZONDHEIDSZORG"),
        _rij(2022, _B_RECHT, 1250),
        _rij(2022, _B_RECHT, 30, onderdeel="TAAL_EN_CULTUUR"),
        _rij(2023, _B_RECHT, 1300),
        _rij(2023, _B_RECHT, -1, onderdeel="TAAL_EN_CULTUUR"),
        _rij(2023, _B_RECHT, 999, instelling=("21PK", "Universiteit van Amsterdam")),
    ],
    columns=_KOLOMMEN,
)


def zet_niveaubestand(monkeypatch) -> None:
    """`duo.load` geeft voor p01hoinges bestand 5 het niveaubestand; de rest laadt zoals het al deed (de fixture
    `gouden`)."""
    from onderwijsbronnen import duo

    eerder = duo.load

    def load(dataset_id: str, resource: int = 0, **kwargs) -> pd.DataFrame:
        if (dataset_id, resource) == ("p01hoinges", 5):
            df = NIVEAU_WO.copy()
            # Zoals riodata: de herkomst van het bestand, waar de versie in het bewijs uit komt.
            df.attrs["bron"] = {"dataset_id": dataset_id, "last_modified": "2026-04-08T12:55:00"}
            return df
        return eerder(dataset_id, resource, **kwargs)

    monkeypatch.setattr(duo, "load", load)
