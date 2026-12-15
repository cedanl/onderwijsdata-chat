### Beveiliging: run_analysis uit te zetten, en de sandbox onderzocht
- Met `RUN_ANALYSIS_ENABLED=false` staat `run_analysis` niet in de toolset en noemt de systeemprompt de tool niet; een
  aanroep, ook een rapportfiguur uit een script, krijgt een vaste weigering zonder kindproces (metric
  `edudata_sandbox_runs_total{outcome="weigering"}`). Standaard aan; met de vlag aan blijven toolset, prompt en
  prompthash gelijk. Wie instellingsdata aanzet, zet de vlag uit of laat de scripts in een aparte runner draaien.
- Nieuwe tests proberen vanuit het kindproces geheimen van de server te lezen (omgeving, `/proc`) en iets naar buiten
  te sturen (netwerk, DNS, processen, schrijven). Langs `os.environ` en `/proc` kwam geen geheim terug. Wel kwamen
  lxml, tokenizers, libc via cffi, een subinterpreter en `sys.remote_exec` om de afscherming heen, en maakten
  `_posixshmem`, `os.mknod` en `os.mkfifo` een bestand buiten de werkmap. Die wegen zijn dicht: het kindproces importeert
  alleen nog de stdlib en wat het al laadde (pandas, numpy, plotly en hun afhankelijkheden). De afscherming blijft geen
  grens: een script dat de eerste controle omzeilt, kan de tweede uitzetten.
- Nieuw ontwerpdocument "Isolatie van run_analysis": bedreigingsmodel, de uitkomst van de tests, een aparte
  runner-container (schets in `docs/schetsen/runner/`, niet in gebruik) en een beoordeling van gVisor.
