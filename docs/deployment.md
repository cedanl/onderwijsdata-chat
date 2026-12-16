---
icon: lucide/cloud-upload
---

# Uitrol naar SDP

Deployment-procedure voor onderwijsdata-chat op de SDP-tenant, voor bevoegde beheerders met toegang tot de tenant, de platformdocumentatie en het secretsbeheer; met alleen de publieke repository is ze niet af te ronden. Voor lokaal gebruik: [Installatie voor ontwikkelaars](aan-de-slag.md). Een andere productieomgeving vraagt eigen inrichting van database, OIDC, TLS, secrets en back-up en herstel.

## Prerequisites

- GitLab repository: `surf-internal/npuls/ceda/onderwijsdata-chat`
- SDP tenant: `services-onderwijsdata-chat` namespace
- CloudNativePG PostgreSQL cluster
- SRAM OIDC credentials (SURF Research Access Management)
- Modelsleutel (Azure AI Foundry en/of Willma)
- age-key for SOPS encryption

## Deployment Stages

### 1. Tenant Provisioning (SDP Team)

Tenant moet aangevraagd worden via Backstage:
- Department: NPULS - CEDA
- Service phase: Pilot/PoC
- Sizing: S
- Components: PostgreSQL (CloudNativePG)
- Namespace: `services-onderwijsdata-chat`

Output: Flux config in `kubernetes-clusters` repository

### 2. Database

Het platform levert per tenant een PostgreSQL-database; de verbindings-URI staat in de secret `onderwijsdata-chat-app` (key `uri`) en wordt als `POSTGRES_URI` aan de app doorgegeven (zie `manifests/<omgeving>/values.yaml`).

De app maakt de tabellen zelf aan bij de start (`persistence/db.py`, `CREATE TABLE IF NOT EXISTS`). Er is geen handmatige stap nodig.

`scripts/db-init.sql` is alleen bedoeld voor een zelf beheerde PostgreSQL-server waar de database en de applicatiegebruiker nog niet bestaan.

### 3. Secrets Configuration

Secrets zijn SOPS-encrypted. Dit doet de developer, buiten een LLM-sessie (Agents.md, "Secrets & Security"). Per
omgeving, hier development:

```bash
cp manifests/development/secret.yaml.example manifests/development/secret_orig.yaml
# vul de waarden in secret_orig.yaml in met een editor (het bestand staat in .gitignore)
cp manifests/development/secret_orig.yaml manifests/development/secret.yaml
sops encrypt --in-place manifests/development/secret.yaml   # .sops.yaml matcht alleen secret.yaml
git add manifests/development/secret.yaml
```

De app leest uit de secret `onderwijsdata-chat-secrets` de sleutels die `manifests/<omgeving>/values.yaml` met
`secretKeyRef` noemt: overal `CHAT_SECRET`, `CHAT_USERS`, `WILLMA_API_KEY`, `AZURE_AI_API_KEY` en `AZURE_AI_API_BASE`;
op test en playground ook `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` en `STUDIEKEUZEDATABASE_API_KEY` (bearer-sleutel van
de Studiekeuzedatabase, `optional`). Op test noemen de values ook `LOG_HASH_SECRET`, als `optional`: die sleutel staat
nu niet in de secret van test (06-11-2026). Zonder dat geheim is de hash in logregels een kale, afgekapte SHA-256 in
plaats van een HMAC, en staat er geen gebruikerspseudoniem in het log (`gebruiker=-`; `docs/configuratie/index.md`,
`core/logging_util.py`). Op test en playground ook `MCP_API_KEYS`, `optional`, uit het eigen secret `onderwijsdata-chat-mcp` (niet uit git en niet van Flux:
zonder die sleutel bestaat `/mcp` niet; het aanmaken staat bij de env in `manifests/test/values.yaml` en
`manifests/playground/values.yaml`). De MCP-extensie die die sleutel gebruikt, beheert de beheerder in SURF AI Chat
(aichat.surf.nl/extensions, met SURF-VPN en de SURF-login), buiten een LLM-sessie; zie
[Operatie](operatie.md#secrets). De waarde staat nergens in de repo.
Op test ook `GLITCHTIP_DSN`, `optional`: zonder die sleutel staat het melden van fouten aan GlitchTip uit, en zo staat
het daar nu. Playground leest `GLITCHTIP_DSN`, `optional`, uit het eigen secret `onderwijsdata-chat-glitchtip` (niet
uit git en niet van Flux, zoals `onderwijsdata-chat-mcp`): daar staat het aan zodra de beheerder dat secret
heeft aangemaakt (aanzetten: [Operatie](operatie.md#foutmeldingen-naar-glitchtip)). Test en playground zetten daarnaast
`GLITCHTIP_TRACES_SAMPLE_RATE` op `0.1`, als gewone waarde en niet uit de secret: tracing, dat alleen met een DSN iets
doet ([Operatie](operatie.md#tracing-performance)).
De overige waarden zetten is beheer via SOPS, zoals hierboven. `POSTGRES_URI`
komt uit de secret `onderwijsdata-chat-app` van het platform (zie hierboven).

### 4. GitLab CI/CD Variables

Set in GitLab project settings:

- `SOPS_AGE_KEY` (Protected, Masked)
  - Decryption key for SOPS secrets
  - Generated: `age-keygen`

- `HARBOR_HOST` (Protected)
  - `cr.surf.nl`

- `HARBOR_PROJECT` (Protected)
  - `ceda-onderwijsdata-chat`

### 5. Release & Deploy

De volledige releaseprocedure staat in [Promoten naar playground](promoten.md); de ladder en het runbook in
[Operatie](operatie.md). Kort:

```bash
# GitLab is canoniek. Tag kaal, zonder v, op een groene main-commit:
git tag X.Y.Z <main-sha> && git push origin X.Y.Z
# De tag-pipeline publiceert alleen de chart en spiegelt de tag naar GitHub; hij deployt niets.
uv run python scripts/promotie.py promote --version X.Y.Z   # op chore/promote-playground, dan een MR
```

- **test** volgt elke merge naar `main` (open chartrange); `kubernetes:verify-up` controleert de uitrol.
- **playground** beweegt alleen via de promotie-MR die de pin in `manifests/playground/helmrelease.yaml` zet.
- **production** heeft geen CI-pad: `.gitlab-ci.yml` zet nergens `ENVIRONMENT_CLUSTER=production`, en de omgeving is
  nog niet uitrolbaar.

## Verification

After deployment:

```bash
# Check Flux HelmRelease
kubectl get helmrelease -n services-onderwijsdata-chat

# Check Helm release status
helm list -n services-onderwijsdata-chat

# Check pod status
kubectl get pods -n services-onderwijsdata-chat

# Check ingress
kubectl get ingress -n services-onderwijsdata-chat

# Readiness (database en modelsleutel) en versie
curl https://onderwijsdata-chat.test.sdp.surf.nl/ready
curl https://onderwijsdata-chat.test.sdp.surf.nl/version

# Check logs
kubectl logs -n services-onderwijsdata-chat deploy/fn-onderwijsdata-chat --tail=100
```

## Troubleshooting

### HelmRelease not reconciling

```bash
# Check status
kubectl describe helmrelease onderwijsdata-chat -n services-onderwijsdata-chat

# Check Flux logs
kubectl logs -n flux-system deploy/helm-controller | grep onderwijsdata-chat

# Force reconciliation
kubectl annotate helmrelease onderwijsdata-chat \
  reconcile.fluxcd.io/requestedAt="$(date +%s)" \
  -n services-onderwijsdata-chat --overwrite
```

### Pod failing to start

```bash
# Check events
kubectl describe pod -n services-onderwijsdata-chat -l app.kubernetes.io/name=onderwijsdata-chat

# Check resource limits
kubectl top node
kubectl top pod -n services-onderwijsdata-chat

# Check secrets
kubectl get secret onderwijsdata-chat-secrets -n services-onderwijsdata-chat -o yaml
```

### Database connection issues

```bash
# Test connection from pod
kubectl exec -it <pod-name> -n services-onderwijsdata-chat -- \
  psql -U onderwijsdata_chat -d onderwijsdata_chat -h onderwijsdata-chat-rw

# Check network policy
kubectl get networkpolicy -n services-onderwijsdata-chat
```

## Environment-specific Notes

Alle omgevingen gebruiken `traefik-external` en draaien één pod zonder HPA; resources, quotum en toegang per
omgeving staan in [Operatie](operatie.md#per-omgeving).

**Ook productie draait één pod** (ADR-011). Waarom: de opgehaalde data en de gelijktijdigheidstellers
leven in het geheugen van het proces, dus een tweede pod zou ze niet kennen; de SRAM-gebruikersinfo staat in
Postgres (`oidc_gebruikers`). Wat dat betekent: elke uitrol
of herstart is een korte onderbreking (lopende antwoorden breken af, de frontend verbindt vanzelf opnieuw), en de
gelijktijdigheidstellers tellen per proces en beginnen na een herstart op nul (de tijdslimieten voor login, berichten,
feedback en `/mcp` staan in Postgres). Zet geen `replicaCount` boven 1 en
geen HPA; opschalen is vervolgwerk. Wat gebruikers bij een uitrol of storing zien, staat in
[Operatie](operatie.md#beschikbaarheid).

## Maintenance

### Update dependencies

Renovate stelt dependency-updates voor als MR (Dependency Dashboard). Met de hand:

```bash
uv lock --upgrade-package <pakket>          # Python
cd frontend && npm install <pakket>@<versie> # frontend
```

Daarna een gewone MR; een release volgt [Promoten naar playground](promoten.md).

Het bronpakket `onderwijsbronnen` (eerder `onderwijsdata` en `riodata`) heeft geen pin meer om te bumpen: het staat in `packages/` en een
wijziging daar gaat mee in dezelfde MR als de chatwijziging. Wijzigt een pakket zijn afhankelijkheden, draai dan
`uv lock` en commit `uv.lock` mee.

### Backup PostgreSQL

Back-ups regelt het platform (SDP). Met de kubeconfig van het team zijn ze niet te zien: `kubectl get backups` en
`scheduledbackups` geven *Forbidden* in `services-onderwijsdata-chat`. Schema, retentie, hersteltest en RPO/RTO zijn
nog niet vastgelegd.

```bash
# Handmatige dump, alleen als je bij de databasepod kunt (niet geverifieerd met de team-kubeconfig)
kubectl exec -it onderwijsdata-chat-rw-0 -n services-onderwijsdata-chat -- \
  pg_dump -U onderwijsdata_chat onderwijsdata_chat > backup.sql
```

## References

- SDP Platform Documentation (intern bij SURF; toegang via je SURF-account)
- [Flux CD Documentation](https://fluxcd.io/docs/)
- [CloudNativePG](https://cloudnative-pg.io/)
- [Helm Documentation](https://helm.sh/docs/)
