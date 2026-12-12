### Formulieren: "mbo-4", "mbo4" en "mbo-niveau 4" tellen als mbo-niveau (#1609)
- De vaste formulieren van prognose, diploma's en uitval lazen alleen "mbo 4" met spatie als niveau. "Hoeveel mbo-4
  gediplomeerden Horeca…" kreeg "Welk mbo-niveau? Alle niveaus samen", "Hoeveel mbo4 gediplomeerden Horeca…" kreeg
  "Diploma's in welk onderwijs? Hoger onderwijs" en "Hoeveel mbo-4 studenten vallen uit?" kreeg "Heel het mbo samen".
  Nu geven alle schrijfwijzen dezelfde vragen als "mbo 4".
- Eén gedeelde regex voor het mbo-niveau (`MBO_NIVEAU` in `agent/telprofielen/bepaald.py`); "mbo4" telt ook als
  mbo-woord voor de sector. "Niveau 4%" is een getal, geen niveau.
