### Chat: vier kleine fouten uit de weekend-audit van 11 december hersteld (#1606, #1599, #1592, #1593)
- Een studiecode uit de keuzemelding van `get_studiekeuze` blijft een code: "Communicatie (Associate degree, 80035)"
  werd "80.035", alsof het een aantal was. Een aantal 80035 uit de data van dezelfde beurt krijgt nog de punt.
- De noot "Niet beschikbaar: in het DUO-bestand staat hier -1" staat niet meer onder een tabel waarvan het streepje een
  combinatie zonder rij is (Flevoland en Drenthe hebben geen wo-rij: geen universiteit), ook niet als de selectie
  elders een -1 heeft. De noot hangt aan het streepje zelf: de rij en de kolom ervan wijzen een onderdrukte cel aan.
  Een echte onderdrukte cel krijgt de noot nog wel.
- `get_rio_instelling` geeft ook bij mbo-vestigingen een plaats: zonder plaats in de naam ("Stichting Albeda") komt ze
  uit het formele instellingsadres in RIO ("VLAARDINGEN" wordt "Vlaardingen"). De plaats achter de puntkomma in de
  naam gaat voor (Aeres: Ede, Dronten, Almere, Wageningen, Nijmegen).
- De bronregel van een DUO-bestand noemt geen versiedatum meer die ouder is dan de data: is de wijzigdatum van het
  pakket (`metadata_modified`) later dan die van het bestand (`last_modified`), dan is die de versie.
  Gediplomeerde mbo-studenten heette "versie van 05-02-2025" bij de kolommen 2025; nu "versie van 02-02-2026". Het
  bronblok van de dashboards volgt dezelfde regel.
