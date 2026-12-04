### Configuratiedocs: wachtwoordsessie met SRAM (#1408)
- `docs/configuratie/index.md` zei dat wachtwoordlogin nooit ververst. Dat hangt af van `OIDC_PROVIDER`: met SRAM
  wordt ook een wachtwoordsessie verlengd tot `SESSION_MAX_HOURS`. Alleen zonder `OIDC_PROVIDER` moet een
  wachtwoordgebruiker na `SESSION_TTL_HOURS` opnieuw inloggen.
