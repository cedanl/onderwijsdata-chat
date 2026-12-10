"""Controles op een gegenereerd rapport vóór het de gebruiker bereikt (#175).

Het rapport is door een model geschreven. Of dat klopt met zijn eigen data en
grafieken, is met code te controleren, voor elk model gelijk:
- het rapport heeft inhoud: reikwijdte, conclusie en een getal of grafiek (#189);
- elk groot getal in de tekst komt uit de data van het rapport;
- elk percentage dat het model schreef ook, als waarde of fractie, bijvoorbeeld uit compute_kpi (#872);
- de tekst claimt geen afwezigheid van data naast een gevulde grafiek;
- opleidingsvorm en dataset-ID in de tekst kloppen met de bron (#196);
- een getal staat bij het jaar en de instelling van zijn eigen rij (#197);
- een oorzaak rust op een eigen bron of staat er als niet vast te stellen (#225);
- de modeltekst spreekt de lezer aan met je, niet met u (#536);
- de tekst wijst niet naar het gesprek en noemt geen grafieksoort die het rapport niet heeft (#994).

Een tabel uit het gesprek (#1535) is modeltekst uit de chat: vóór ze in het rapport komt, gaat elke cel door dezelfde
controles (`tabelproblemen`): de getallen, de percentages, de tabelbinding en de rijbinding, tegen het bewijs van de
gekozen beurten. De titel en de toelichting die het rapportmodel bij een tabel schrijft, toetsen de gewone controles.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from agent.aanspreekcontrole import overgebleven_u_vorm
from agent.beweringen import ongedekte_oorzaak
from agent.binding import verkeerd_gebonden
from agent.dimensielabels import verkeerde_dimensielabels
from agent.figuurverwijzing import gesprek_als_vindplaats, verkeerde_figuurverwijzing
from agent.grounding import unsourced_numbers, unsourced_percentages
from agent.kenmerken import verkeerde_kenmerken
from agent.kpi_periode import verkeerde_kpi_periodes
from agent.labels import (
    onbekende_datasets,
    ongebruikte_bronnen,
    verkeerde_opleidingsvormen,
)
from agent.probleem import Probleem, hard, veilig
from agent.tabelbinding import verkeerde_tabeljaren
from tools.getal import nl_getal

if TYPE_CHECKING:
    from agent.report import ReportSpec

# Vaste lijst: een model dat "geen data" schrijft naast een grafiek met waarden
# spreekt zichzelf tegen (live-audit 5: "bevat geen rijen met ... 25DW").
_ABSENCE = re.compile(
    r"\b(?:bevat |zijn |er zijn )?geen (?:rijen|data|gegevens|cijfers)\b"
    r"|\bkunnen geen\b.{0,60}\bworden gepresenteerd\b",
    re.IGNORECASE,
)


# "resource 3" zegt een lezer niets: de naam van het bestand staat in de bronvermelding (#329).
_RESOURCE_VERWIJZING = re.compile(r"\bresource\s*\d+\b", re.IGNORECASE)

# Een getal dat geen jaartal is: "2021" alleen is een periode, geen bevinding.
_FINDING_NUMBER = re.compile(r"\b(?!(?:19|20)\d{2}\b)\d+")


def _claims(spec: ReportSpec) -> list[str]:
    """De beweringen van het rapport; beantwoordt_niet noemt legitiem wat ontbreekt."""
    return [
        spec.conclusie,
        *spec.beantwoordt,
        *(v.get("toelichting", "") for v in spec.visualisaties),
        *(t.get("toelichting", "") for t in spec.tabellen),
    ]


def _titels(spec: ReportSpec) -> list[str]:
    """De titels die het model bij de figuren en de tabellen uit het gesprek schreef."""
    return [*(v.get("titel", "") for v in spec.visualisaties), *(t.get("titel", "") for t in spec.tabellen)]


def _modeltekst(spec: ReportSpec) -> str:
    """Wat het model schreef: reikwijdte, titels van figuren en tabellen, toelichting en conclusie."""
    return "\n".join([*spec.beantwoordt_niet, *_titels(spec), *_claims(spec)])


def _beschrijving(spec: ReportSpec) -> str:
    """Wat het model over de figuren en de bevindingen schreef; beantwoordt_niet mag een ontbrekende kaart noemen."""
    return "\n".join([*_titels(spec), *_claims(spec)])


def _all_text(spec: ReportSpec) -> str:
    """Alle tekst behalve de titel en de onderzoeksvraag (die komen van de gebruiker, #416) en de bronnen (#48)."""
    definities = (f"{d.get('begrip', '')} {d.get('definitie', '')}" for d in spec.definities)
    return "\n".join([*definities, _modeltekst(spec)])


def _has_values(figure_json: str) -> bool:
    traces = json.loads(figure_json).get("data", [])
    # Een sankey heeft zijn aantallen in link.value (#995).
    return any(len(t.get("y") or t.get("values") or (t.get("link") or {}).get("value") or []) > 0 for t in traces)


def ontbrekende_onderdelen(spec: ReportSpec) -> list[str]:
    """Wat een rapport minimaal nodig heeft.

    Zonder geldige JSON van het model blijft er een schil over met alleen vraag en
    bron (#189). De getalcontrole laat die door: zonder getallen is er niets te
    controleren.
    """
    missing = []
    if not spec.conclusie.strip():
        missing.append("Het rapport heeft geen conclusie.")
    if not (spec.beantwoordt or spec.beantwoordt_niet):
        missing.append("Het rapport heeft geen reikwijdte (beantwoordt / beantwoordt_niet).")
    if not spec.visualisaties and not any(_FINDING_NUMBER.search(c or "") for c in _claims(spec)):
        missing.append("Het rapport bevat geen getal of grafiek uit de data.")
    return missing


def ongedekte_getallen(text: str, sources: list[str]) -> list[str]:
    """De grote getallen in de tekst die niet in de data van het rapport staan, in één melding."""
    unsourced = unsourced_numbers(text, sources)
    if not unsourced:
        return []
    getallen = ", ".join(nl_getal(int(n)) for n in sorted(unsourced, key=int))
    return [f"Deze getallen staan niet in de opgehaalde data: {getallen}."]


def ongedekte_percentages(text: str, sources: list[str]) -> list[Probleem]:
    """De percentages in de tekst die niet in de data van het rapport staan, in één melding (#872).

    Dezelfde regel als in de chat (agent/grounding.py): een groeicijfer of verschil rekent compute_kpi uit.
    """
    ongedekt = unsourced_percentages(text, sources)
    if not ongedekt:
        return []
    return [
        Probleem(
            f"Deze percentages staan niet in de opgehaalde data: {', '.join(ongedekt)}.",
            "Reken een groeicijfer of verschil uit met compute_kpi en neem de waarde letterlijk over.",
        )
    ]


def afwezigheid_naast_grafiek(spec: ReportSpec, figures_json: list[str]) -> list[str]:
    """Een bewering dat er geen data is, terwijl een grafiek van het rapport waarden heeft."""
    if not any(_has_values(f) for f in figures_json):
        return []
    for claim in _claims(spec):
        if match := _ABSENCE.search(claim or ""):
            return [f"De tekst zegt '{match.group(0)}', maar de grafiek in het rapport bevat wel waarden."]
    return []


def resource_verwijzing(text: str) -> list[Probleem]:
    """Een verwijzing als 'resource 3', die een lezer niets zegt (#329)."""
    if match := _RESOURCE_VERWIJZING.search(text):
        return [
            Probleem(
                f"De tekst verwijst naar '{match.group(0)}', dat een lezer niets zegt.",
                "Noem het bestand bij zijn titel of laat de verwijzing weg.",
            )
        ]
    return []


def tabelproblemen(tabel: str, sources: list[str]) -> list[str]:
    """Wat een tabel uit het gesprek tegenspreekt aan het bewijs van het rapport; leeg als elke cel klopt (#1535).

    `tabel` is de markdown van de tabel zoals de server haar in de chat schreef. Dezelfde controles als op de tekst van
    het rapport, op elke cel: getallen en percentages die niet in de data staan, een decimaal bij het verkeerde
    schooljaar (tabelbinding) en een getal bij een andere rij (rijbinding). Ook een zachte melding telt: een tabel komt
    alleen ongewijzigd in het rapport, of niet.
    """
    problems: list[str] = [*veilig(ongedekte_getallen, tabel, sources)]
    problems += veilig(ongedekte_percentages, tabel, sources)
    problems += veilig(verkeerde_tabeljaren, [tabel], sources)
    problems += veilig(verkeerd_gebonden, tabel, sources)
    return problems


def report_problems(spec: ReportSpec, figures_json: list[str], sources: list[str]) -> list[str]:
    """Wat ontbreekt en wat de tekst tegenspreekt aan de data; leeg als het klopt.

    `sources` zijn de toolresultaten en de datasetcontext van deze rapportrun. Elke controle loopt
    via `veilig`: die geeft haar naam mee voor het log (CH-01), en een controle die faalt, vervangt
    het rapport niet (#392).
    """
    text = _all_text(spec)
    # Hard (#207): een leeg rapport, of een getal of feit dat niet bij de data hoort.
    problems: list[str] = [*hard(veilig(ontbrekende_onderdelen, spec))]
    problems += hard(veilig(ongedekte_getallen, text, sources))
    # Alleen wat het model schreef: de definities citeren de bron (#422), daar rekent het model niets.
    problems += hard(veilig(ongedekte_percentages, _modeltekst(spec), sources))
    problems += hard(veilig(afwezigheid_naast_grafiek, spec, figures_json))
    # Een rapport staat op zichzelf (#994): geen gesprek als vindplaats, geen figuur die er niet in staat.
    problems += hard(veilig(gesprek_als_vindplaats, _modeltekst(spec)))
    problems += hard(veilig(verkeerde_figuurverwijzing, _beschrijving(spec), figures_json))
    problems += veilig(resource_verwijzing, text)
    problems += veilig(verkeerde_opleidingsvormen, text, sources)
    problems += veilig(verkeerde_dimensielabels, text, sources)
    problems += veilig(onbekende_datasets, text, "\n".join(sources))
    problems += veilig(ongebruikte_bronnen, text, sources)
    problems += veilig(verkeerd_gebonden, text, sources)
    problems += hard(veilig(verkeerde_kenmerken, text, sources))
    problems += hard(veilig(verkeerde_kpi_periodes, text, sources))
    problems += veilig(ongedekte_oorzaak, "\n\n".join(_claims(spec)), sources)
    # Niet op de definities: die citeren de bron (#422).
    problems += veilig(overgebleven_u_vorm, _modeltekst(spec))
    return problems
