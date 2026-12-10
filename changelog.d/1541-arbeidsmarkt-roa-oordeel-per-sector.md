### Dashboards: Arbeidsmarkt toont het oordeel van ROA per sector, geen eigen label (#1541)
- Het dashboard Arbeidsmarkt en zijn galerijkaart leiden geen eigen oordeel per sector meer af: de labels Schaarste,
  Evenwicht en Overaanbod, de grafiek "Aansluiting per sector" en de drempel zijn weg. Bovenaan staat nu
  "Arbeidsmarktperspectief tot 2030 per sector (ROA)": de ITA-typering 2030 van ROA per opleidingssector en
  -subsector (mbo: Mbo2-4, hbo en wo: bachelor en master), voor de arbeidsmarktregio van de instelling en landelijk.
  Heeft ROA daar geen cijfer per sector, dan toont de tabel de provincie of alleen Nederland en zegt ze dat.
- De payload van `/api/dashboard/arbeidsmarktmatch` heeft geen `match_score`, `match_verhouding`, `match_weggelaten`
  en `match_duiding` meer; nieuw zijn `roa_per_sector`, `aanbod_vraag_duiding` (de feiten achter de grafiek
  gediplomeerden en vacatures per sector) en `gedeelde_bedrijfstakken`. De route blijft dezelfde.
- "Gediplomeerden en vacatures per sector" blijft met dezelfde waarden; de waardentabel noemt bij een gedeelde
  bedrijfstak het deel ("G Handel: de helft, gedeeld met ...").
