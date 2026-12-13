"""De CBS-vacatures (83599NED) per provincie voor de dashboards Mijn instelling en Arbeidsmarkt (#1225)."""

from __future__ import annotations

from .. import arbeidsmarkt, vacatures_cbs
from . import lading

_ONDERDEEL_VACATURES = lading.Onderdeel("Vacatures (CBS)", "CBS")


def vacatures_stand(provincie: str) -> vacatures_cbs.Provinciestand | None:
    """De CBS-vacatures (83599NED) in de provincie; None als CBS niet laadde (het gat staat in `niet_beschikbaar`) of de
    provincie niet kent."""
    try:
        return vacatures_cbs.stand(provincie)
    except Exception as e:
        lading.niet_beschikbaar(e, "cbs: vacatures voor %s niet beschikbaar", provincie, onderdeel=_ONDERDEEL_VACATURES)
        return None


def vacatureaanbod(provincie: str) -> dict:
    """Het vacatureaanbod in de provincie (#1225): per SBI-sectie de openstaande vacatures in het laatste kwartaal van
    CBS 83599NED, aflopend, met de periode en of CBS haar voorlopig noemt.

    - `totaal`: alle economische activiteiten (A-U); None als CBS er geen cijfer heeft, nooit 0.
    - `bedrijfstakken`: "C Industrie" → aantal; een sectie zonder cijfer staat in `geen_gegevens`, niet als 0.
    - `peildatum_ouderdom_maanden` en `verouderd`: hoe oud het kwartaal is (de laatste dag ervan), met dezelfde grens als
      tot #1225 de UWV-stand (`arbeidsmarkt.ouderdom`); een kwartaalcijfer is jong, maar een tabel die CBS niet meer
      bijwerkt, krijgt zo dezelfde waarschuwing.
    """
    stand = vacatures_stand(provincie)
    if not stand:
        return {}
    met_cijfer = sorted(
        (s for s in stand.secties if s.laatste.vacatures is not None), key=lambda s: -(s.laatste.vacatures or 0)
    )
    return {
        "bron": "CBS",
        "dataset": vacatures_cbs.DATASET,
        "provincie": stand.provincie,
        "periode": stand.laatste.titel,
        "voorlopig": stand.laatste.voorlopig,
        "totaal": stand.totaal.laatste.vacatures,
        "bedrijfstakken": {s.label: s.laatste.vacatures for s in met_cijfer},
        "geen_gegevens": [s.label for s in stand.secties if s.laatste.vacatures is None],
        **arbeidsmarkt.ouderdom(vacatures_cbs.kwartaal_einde(stand.laatste.code)),
    }
