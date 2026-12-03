### Een eval voor een vage maatvraag: "Wat is het rendement van onze instelling?" (#1331)
- Nieuwe eval `scope-rendement-formulier`: bij een vraag naar rendement zonder instelling, onderwijsniveau, definitie
  of periode moet het model een formulier voorleggen (`formulier_voorleggen`) en mag het geen data laden
  (`get_duo_data`, `get_cbs_data` of `get_maat`). Zelf een keuze aannemen en een getal ophalen laat de eval falen.
- Of onderwijsniveau en definitie in het formulier staan, toetst de eval niet: het evaluatieformaat vergelijkt een
  lijst in de argumenten strikt en de vragen van het formulier zijn vrije tekst.
- Geen kritieke eval: de kritieke set blijft gelijk.
