"""De datum van vandaag in Nederlandse tijd.

De pod draait in UTC: `date.today()` gaf tussen 00:00 en 01:00 (winter) of 02:00 (zomer) Nederlandse tijd de datum
van gisteren, in het rapport, het manifest en de peildatum van RIO. `vandaag_nl` rekent de klok om naar
`Europe/Amsterdam`. De tijdzonedata komt uit het systeem (`/usr/share/zoneinfo`, het pakket tzdata van het
python-slim-image); het Dockerfile controleert bij de build dat de zone laadt.

Tests zetten de klok vast met `nu`, of met `monkeypatch.setattr(core.tijd, "_nu", ...)` voor aanroepen dieper in de code.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

NL = ZoneInfo("Europe/Amsterdam")


def _nu() -> datetime:
    return datetime.now(UTC)


def vandaag_nl(nu: datetime | None = None) -> date:
    """De datum van vandaag in Nederland; `nu` (met tijdzone, anders UTC) zet de klok vast."""
    moment = nu or _nu()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(NL).date()
