### Chat: de kwaliteitsafspraken mbo 2024-2027 van DUO per instelling (#1674)
- Nieuwe tool `get_kwaliteitsafspraken_mbo`: de indicatoren uit het bestand van DUO voor de kwaliteitsafspraken mbo
  (levering 2026, peildatum 1 oktober 2025, gepubliceerd 4 juni 2026) voor één mbo-instelling: voortijdig
  schoolverlaten per leerweg en niveau, studiesucces in het hbo van mbo-4-doorstromers, werk verwant aan de opleiding,
  arbeidsmarktrendement, startersresultaat en practoraten. Elke indicator heeft haar definitie (teller, noemer,
  cohort, peiljaar) en herkomst; het antwoord noemt de bron, de levering en de peildatum.
- Onderdrukte cellen (`<5`, `verborgen`, en een percentage dat CBS/OCW op 0 zette omdat het op minder dan 10 personen
  rust) blijven onderdrukt: geen 0, en ze tellen nergens mee. Het antwoord zegt dat cellen onderdrukt zijn.
- Het vsv-cijfer volgt de definitie van DUO en wijkt af van het vsv-cijfer van CBS; de tool zet die kanttekening erbij.
- Alleen mbo: een hbo- of wo-instelling krijgt een weigering. De JOB-monitor in hetzelfde bestand wordt niet gelezen
  (hergebruik is niet bevestigd). De bron-ping meldt een nieuwe levering, zodat de kopregels worden nagelopen.
