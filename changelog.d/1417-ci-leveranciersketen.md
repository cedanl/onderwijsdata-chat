### CI: geen genegeerde CVE's meer, helm:package op de SDP-component, CI-tools gepind (#1417, #1418, #1419)
- `audit:python` negeert geen filelock-CVE's meer: filelock staat sinds 09-11 op 4.x en `pip-audit` vindt zonder
  uitzonderingen niets. SECURITY.md S12 zegt dat, met datum en commit van de controle (#1417).
- `helm:package` komt uit de SDP-component `helm-package@0.9.16`, net als `helm:lint` en `helm:publish`: dezelfde
  chart-testing-image via de SURF-proxy, gevolgd door Renovate. De verouderde lokale kopie
  `.gitlab/helm-package.yaml` (chart-testing v3.11.0 rechtstreeks van quay.io) is weg (#1418).
- uv, PyYAML en coverage in CI staan op een vaste versie (`UV_VERSIE`, `PYYAML_VERSIE`, `COVERAGE_VERSIE`) die Renovate
  volgt via een customManager in `renovate.json`; uv in CI is dezelfde als in de Dockerfile en gaat in één Renovate-MR
  mee omhoog. `tests/test_ci_pins.py` bewaakt dit (#1419).
