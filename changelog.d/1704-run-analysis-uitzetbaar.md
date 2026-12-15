### Beveiliging: run_analysis uit te zetten, en de sandbox onderzocht
- Met `RUN_ANALYSIS_ENABLED=false` staat `run_analysis` niet in de toolset en noemt de systeemprompt de tool niet; een
  aanroep, ook een rapportfiguur uit een script, krijgt een vaste weigering zonder kindproces (metric
  `edudata_sandbox_runs_total{outcome="weigering"}`). Standaard aan; met de vlag aan blijven toolset, prompt en
  prompthash gelijk. Wie instellingsdata aanzet, zet de vlag uit of laat de scripts in een aparte runner draaien.
- Nieuwe tests proberen vanuit het kindproces geheimen van de server te lezen (omgeving, `/proc`), iets naar buiten
  te sturen (netwerk, DNS, processen, schrijven) en de server te raken. Langs `os.environ` en `/proc` kwam geen geheim
  terug. Wel kwamen lxml, tokenizers, libc via cffi, Tcl, een subinterpreter en `sys.remote_exec` om de afscherming
  heen, konden `pidfd_send_signal`, `prlimit`, `setpriority` en `sched_setaffinity` een proces van dezelfde gebruiker
  stoppen of verzwakken, en maakten `_posixshmem`, `os.mknod` en `os.mkfifo` een bestand buiten de werkmap. Die wegen
  zijn dicht, per soort: het kindproces importeert alleen nog van een vaste lijst (pandas, numpy, plotly, hun
  afhankelijkheden en een paar rekenmodules), en elke functie die een ander proces aanwijst, weigert. Wat daardoor niet
  meer werkt in een script: `df.style`, `df.plot` en `figure.to_html()`. De afscherming blijft geen grens: een script
  dat de eerste controle omzeilt, kan de tweede uitzetten; een aparte runner is de oplossing.
- Nieuw ontwerpdocument "Isolatie van run_analysis": bedreigingsmodel, de uitkomst van de tests, een aparte
  runner-container (schets in `docs/schetsen/runner/`, niet in gebruik) en een beoordeling van gVisor.
