### Vacatures: het antwoord zegt niet meer dat CBS afrondt op duizendtallen (#1443)
- `get_vacatures` vertelde het model dat CBS de openstaande vacatures "in duizendtallen" publiceert, waarna het
  antwoord soms zei dat CBS afrondt op duizendtallen. CBS 83599NED geeft duizendtallen met één decimaal (op
  honderdtallen: 0,2 is 200); de tooltekst en `docs/tools.md` noemen die precisie nu.
