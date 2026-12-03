### Harbor-onderhoud kan als dry-run draaien (#1357)
- Job `harbor:onderhoud` kent `HARBOR_DRYRUN=1` (schema- of pipelinevariabele): dan draait alleen `opruimen` zonder
  `--uitvoeren` en daarna `status`, en wordt er niets verwijderd. `scripts/harbor_onderhoud.py` dwingt de dry-run
  zelf ook af, ook met `--uitvoeren`. De eerste run na het aanzetten van het nachtelijke schema hoort een dry-run te zijn.
- Agents.md noemde robots die niet bestaan (`+ci-opruimen`, `+beheer`). De tekst verwijst nu naar
  `HARBOR_ROBOT_USER`/`HARBOR_ROBOT_PASSWORD` (de robot `+server`) en heeft een tabel met de benodigde Harbor-rechten.
