"""Zoek een interne fout op onder haar fout-ID (#1305): `python -m persistence.interne_fout <fout-ID>`.

Het ID staat in de melding die de gebruiker zag ("Er ging intern iets mis (fout-ID …)"). Ook als het log van de pod
weg is, staan hier nog 30 dagen het tijdstip, waar de fout viel, het type met het kenmerk van de tekst, de plaats in de
code en de versie (`core/errors.py`, `persistence/db.py`). Exitcode 0 als het ID er is, 1 als het er niet (meer) is.
"""

import argparse
import sys
from datetime import UTC, datetime

from persistence import db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m persistence.interne_fout", description=__doc__.splitlines()[0])
    parser.add_argument("fout_id", help="het fout-ID uit de melding, 8 tekens")
    fout_id = parser.parse_args(argv).fout_id.strip().lower()
    rij = db.interne_fout(fout_id)
    if rij is None:
        print(f"Geen interne fout {fout_id} bewaard (ouder dan {db.INTERNE_FOUTEN_DAGEN} dagen, of nooit).")
        return 1
    tijd = datetime.fromtimestamp(rij["tijd"], UTC).isoformat(timespec="seconds")
    print(f"fout-ID  {rij['fout_id']}\ntijd     {tijd}\nwaar     {rij['waar']}\nkenmerk  {rij['kenmerk']}")
    print(f"versie   {rij['versie']}\nplek     " + "\n         ".join((rij["plek"] or "(onbekend)").split(" < ")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
