### Na "verwijder al mijn gegevens" blijft een pseudoniem staan, geen kale hash (#1350)
- De rij in `revoked_users` die na het verwijderen alle sessies van het account intrekt, staat nu onder een pseudoniem
  van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`), net als in `tokengebruik`. Een kale
  SHA-256 van een e-mailadres was met één gok terug te rekenen.
- Een rij in de oude vorm blijft gelden tot hij verloopt (hoogstens een dag): sessies die al waren ingetrokken, blijven
  ingetrokken.
- De privacypagina, `docs/privacy.md`, `SECURITY.md`, het incidentdraaiboek en de uitleg bij `CHAT_SECRET` noemen het
  pseudoniem in plaats van een hash of controlecode.
