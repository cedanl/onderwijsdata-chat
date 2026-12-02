### Chart voorbereid op meer dan één pod (#1315, #1316)
- `sticky.cookie.enabled` zet een Traefik-sticky-cookie (`odc_affinity`) op de Service, zodat een gebruiker bij de pod
  blijft die zijn chat, CSV-download en dashboard-refresh kent.
- `podDisruptionBudget.enabled` rendert een PodDisruptionBudget (`minAvailable: 1`), alleen als `replicaCount` groter
  is dan 1.
- Beide staan standaard uit; geen omgeving verandert (ADR-012).
