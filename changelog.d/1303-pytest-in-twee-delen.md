### De testsuite loopt in CI in twee delen en meet de dekking alleen op main (#1303)
- Eén pytest-proces met alle ~9.700 tests piekte op 940 MB en werd op een volle runner OOMKilled. De suite draait nu in
  twee jobs (`pytest` en `pytest:2`, verdeeld door `scripts/pytest_shard.py`); een test bewaakt dat elk testbestand in
  precies één deel zit. `docker:docker-build` wacht op beide.
- De dekking (`--cov`) draait alleen nog in de pipeline van `main`; `coverage:combine` voegt de twee metingen samen en
  faalt onder `fail_under`. Een MR draait de tests zonder dekking.
