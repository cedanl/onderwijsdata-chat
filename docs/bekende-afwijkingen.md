---
icon: lucide/scale
---

# Bekende afwijkingen en bewuste keuzes

Deze pagina legt zes punten vast die bij elke controle opnieuw opvallen. Het zijn bewuste keuzes of verschillen met een
verklaring, geen gebreken. Wie ze tegenkomt, hoeft ze niet opnieuw te melden. Per punt staat wat er te zien is, waarom
het zo is en waar het in code of docs staat.

Vond je een geval dat hier **niet** staat, of klopt de uitleg bij jouw geval niet? Meld het dan als issue, met bewijs:
de vraag of pagina, wat je zag, wat je verwachtte, en de versie uit `/version`.

| Punt | Wat er te zien is | Reden en waar het staat |
|---|---|---|
| Twee vergelijkingskoppen op één dashboard | Het aantal vergelijkingsinstellingen verschilt per kop, bijvoorbeeld "47 andere instellingen" bij de regio en "44" bij het rendement. | Het zijn twee groepen: instellingen met een regioreeks en instellingen met minstens één rendementsverhouding. `peers_weggelaten` noemt per peer en jaar wie uitviel en waarom (`data/dashboard.py`, het rendement en de regioreeksen; [Dashboards](dashboards.md)). |
| Gediplomeerden hbo en wo stoppen een jaar eerder dan de ingeschrevenen | De diplomareeks loopt tot diplomajaar 2024, de ingeschrevenen tot 2025/26. | DUO publiceert `p04hogdipl` tot en met diplomajaar 2024. De kerncijferkaart zegt dat: "DUO publiceert de gediplomeerden tot en met diplomajaar 2024; de ingeschrevenen lopen door tot 2025/26." (`frontend/src/components/dashboards/shared/kpis.jsx`). Het bronblok van de dataset zelf noemt dit niet apart. |
| Aantal datasets in de widget en in de chat | De widget noemt bijvoorbeeld 16 datasets voor DUO, de chat 15. De som van de widget wijkt af van het aantal catalogusrecords. | De widget (`/api/catalog/counts`) telt `dataset_counts` plus de bronnen met een eigen tool (`via_tool_aantallen`, zoals de DUO-financiën); de chat noemt die apart (`via_eigen_tool`). Het aantal catalogusrecords is het totaal van de catalogus; de chat doorzoekt alleen CBS, DUO en RIO (`CHAT_BRONNEN`). Zie `catalogus_aantallen` en `catalogus_telling` in `tools/catalog.py`. |
| Sectorcijfer bij de financiële kengetallen | Het sectorcijfer wijkt af van de kolom "Vgl Grp" in het DUO-jaardocument. | De app rekent gewogen volgens de Inspectie, niet met de mediaan of het gemiddelde van de kengetallen zelf. Het label zegt "gewogen, Inspectie" (`financien-section.jsx`) en `data/dashboard_financien.py` beschrijft de methode. |
| Matchverhouding bij een kleine noemer | Een hoge verhouding, zoals Tilburg TECHNIEK met 52,15 bij 63 gediplomeerden, verschijnt toch in de grafiek. | Onder 30 gediplomeerden komt er geen verhouding, met de reden (`_MATCH_MIN_GEDIPLOMEERDEN` in `data/dashboard.py`). De staaf wordt afgekapt met de echte waarde in de tooltip, de waardetabel en een nota. De duiding zegt dat teller en noemer verschillende grootheden zijn. |
| Bronnen in het chatzoekprofiel | `CHAT_BRONNEN = ("CBS", "DUO", "RIO")` in `tools/catalog.py`. De chat geeft geen aantal erkende leerbedrijven. | De chat zoekt in CBS, DUO en RIO. ROA, UWV, UNL en LCSK lopen via een eigen tool; SBB blijft een interne hulpbron. Erkende leerbedrijven zijn geen bron, dus "geen passende dataset" is hier een bewuste lacune. |

Zie ook [Dashboards](dashboards.md) en de ontwikkelaarsnaslag `docs/databronnen.md` in de repository.
