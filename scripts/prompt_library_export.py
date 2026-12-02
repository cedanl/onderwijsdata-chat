"""Maakt het importbestand voor de Prompt Library uit data/prompt-library/vragen.json (#1047, B).

De library importeert JSON of CSV met vaste kolommen (ADR-018 in de library, `app/importing.py`) en maakt van elke rij
een concept van degene die importeert; een redacteur keurt het daarna goed. De prompttekst van elke rij is een invul-
sjabloon met velden `{{naam}}`. Elk sjabloon hoort bij een geteste vraag uit `tests/e2e/evaluations.json` (bekende
uitkomsten): ingevuld met zijn voorbeeldwaarden begint het met die vraag, anders weigert dit script het. De kolom `bron`
heeft de deep link van die geteste vraag (`/chat#vraag=…`, docs/api.md). De library toont de knop naar EDUdata pas als
alle velden zijn ingevuld (ADR-022).

    uv run python scripts/prompt_library_export.py --basis-url https://<omgeving> > vragen-aan-onderwijsdata.json

`--basis-url` is verplicht: de verzameling hoort naar één omgeving te wijzen, en welke dat is (productie is nog niet
live) is een besluit van de beheerder, niet van dit script. De kolom `getest_in` blijft leeg: de library kent "Getest in"
als gesloten lijst van AI-producten (ADR-008), en EDUdata staat daar niet op. De kolom `licentie` is CC BY 4.0: de
vragen en hun toelichting vallen onder die licentie (besluit van 19-11-2026). De library kent een gesloten lijst
licenties; de waarde moet er exact in staan, anders weigert de import het hele bestand.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
VRAGEN = ROOT / "data" / "prompt-library" / "vragen.json"
EVALUATIES = ROOT / "tests" / "e2e" / "evaluations.json"

# De grens van de deep link (frontend/src/voorgevuldeVraag.js), en van de kolom `bron` in de library.
MAX_VRAAG = 500
MAX_BRON = 500

# De licentie van de vragen en hun toelichting. Exact een waarde uit de gesloten lijst van de library
# (`COPYRIGHT` in app/suggestions.py daar).
LICENTIE = "CC BY 4.0"


def evaluatievragen() -> dict[str, str]:
    """label → vraagtekst, uit de evaluatieset."""
    data = json.loads(EVALUATIES.read_text(encoding="utf-8"))
    return {e["label"]: e["message"] for e in data["evaluations"]}


def deep_link(basis_url: str, vraag: str) -> str:
    """`https://<omgeving>/chat#vraag=<vraag>`, de stabiele interface uit docs/api.md."""
    deel = urlsplit(basis_url)
    if deel.scheme != "https" or not deel.netloc or deel.path not in ("", "/") or deel.query or deel.fragment:
        raise ValueError(f"--basis-url moet er zo uitzien: https://<omgeving> (kreeg {basis_url!r})")
    return f"{deel.scheme}://{deel.netloc}/chat#vraag={quote(vraag, safe='')}"


VELD = re.compile(r"\{\{([^}\n]{1,60})\}\}")


def invullen(tekst: str, waarden: dict[str, str]) -> str:
    """Vul de invulvelden `{{naam}}` van een sjabloon in; een veld zonder waarde is een fout."""
    velden = set(VELD.findall(tekst))
    if velden != set(waarden):
        raise ValueError(f"de velden {sorted(velden)} en de voorbeeldwaarden {sorted(waarden)} komen niet overeen")
    return VELD.sub(lambda m: waarden[m.group(1)], tekst)


def rijen(basis_url: str) -> list[dict[str, str]]:
    """De rijen van het importbestand, in de kolomnamen van de library."""
    vragen = evaluatievragen()
    uit: list[dict[str, str]] = []
    for item in json.loads(VRAGEN.read_text(encoding="utf-8"))["sjablonen"]:
        label = item["eval"]
        if label not in vragen:
            raise ValueError(f"{label!r} staat niet in tests/e2e/evaluations.json")
        getest = vragen[label]
        if len(getest) > MAX_VRAAG or "\n" in getest:
            raise ValueError(f"{label!r}: een deep link neemt één regel van hoogstens {MAX_VRAAG} tekens")
        try:
            ingevuld = invullen(item["prompttekst"], item["voorbeeld"])
        except ValueError as exc:
            raise ValueError(f"{label!r}: {exc}") from exc
        if not ingevuld.startswith(getest):
            raise ValueError(
                f"{label!r}: het sjabloon, ingevuld met de voorbeeldwaarden, begint niet met de geteste vraag "
                f"{getest!r} (kreeg {ingevuld!r})"
            )
        # De deep link opent de geteste vraag zelf: een sjabloon met openstaande velden opent de chat niet.
        bron = f"EDUdata, sjabloon bij een geteste vraag uit de evaluatieset. Open in EDUdata: {deep_link(basis_url, getest)}"
        if len(bron) > MAX_BRON:
            raise ValueError(f"{label!r}: de bron is {len(bron)} tekens, de library neemt er {MAX_BRON}")
        sectoren = "; ".join(f"sector:{s}" for s in item["sectoren"].split(";"))
        uit.append(
            {
                "titel": item["titel"],
                "samenvatting": item["samenvatting"],
                "prompttekst": item["prompttekst"],
                "taal": "nl",
                "tips": item["tips"],
                "waarom_dit_werkt": item["waarom_dit_werkt"],
                "bron": bron,
                "licentie": LICENTIE,
                "labels": f"{sectoren}; tag:onderwijsdata; tag:EDUdata; tag:data",
            }
        )
    return uit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--basis-url", required=True, help="https://<omgeving> van EDUdata, zonder pad")
    args = ap.parse_args(argv)
    try:
        uit = rijen(args.basis_url)
    except ValueError as exc:
        print(f"fout: {exc}", file=sys.stderr)
        return 1
    json.dump(uit, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
