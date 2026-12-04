### Chat: geen onjuiste instroomdefinitie meer in prompt en DUO-glossary (#1427)
- Het **Definities**-voorbeeld in de systeemprompt noemde instroom "eerstejaars inschrijvingen: studenten die voor het
  eerst staan ingeschreven in een opleiding of instelling". Dat spreekt DUO en CBS tegen: eerstejaars zijn personen
  die voor het eerst in het hoger onderwijs staan ingeschreven. Het voorbeeld houdt alleen de regel over
  gediplomeerden; het model neemt de `definitie` uit het schema over.
- `DUO_COLUMN_GLOSSARY` heeft geen `INSTROOM` meer: geen DUO-bestand heeft die kolom.
- De bronnenpagina noemt bij de categorie Instroom "Eerstejaars (voor het eerst in het hoger onderwijs)".
