### Beveiliging: run_analysis uit te zetten, en de sandbox onderzocht
- Met `RUN_ANALYSIS_ENABLED=false` staat `run_analysis` niet in de toolset en noemt de systeemprompt de tool niet; een
  aanroep, ook een rapportfiguur uit een script, krijgt een vaste weigering zonder kindproces (metric
  `edudata_sandbox_runs_total{outcome="weigering"}`). Standaard aan; met de vlag aan blijven toolset, prompt en
  prompthash gelijk. Wie instellingsdata aanzet, zet de vlag uit of laat de scripts in een aparte runner draaien.
- Nieuwe tests proberen vanuit het kindproces geheimen van de server te lezen (omgeving, `/proc`) en iets naar buiten
  te sturen (netwerk, DNS, processen, schrijven). Geen geheim uit de omgeving kwam terug. Wel lazen lxml en tokenizers
  een bestand buiten de afscherming om, en maakte `_posixshmem` een bestand in `/dev/shm`: die bibliotheken (en zmq en
  watchfiles) zijn in het kindproces niet meer te importeren.
- Nieuw ontwerpdocument "Isolatie van run_analysis": bedreigingsmodel, de uitkomst van de tests, een aparte
  runner-container (schets in `docs/schetsen/runner/`, niet in gebruik) en een beoordeling van gVisor.
