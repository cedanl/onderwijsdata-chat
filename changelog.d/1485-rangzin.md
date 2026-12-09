### Chat: een rangzin die de eigen berekening tegenspreekt, wordt gemeld (#1485)
- De controle op tellingen leest ook rangzinnen: "Hogeschool Utrecht staat op de vierde plaats van 17", "5e van de 17",
  "plaats 5 van 17" en "drie hogescholen hebben meer eerstejaars dan Hogeschool Utrecht". Ze rekent de plaats na tegen
  de ene tabel in het antwoord of de opgehaalde data van de beurt (van groot naar klein, zonder totaalrij), of anders
  tegen de ene rang uit een eigen berekening (`rang_hu: 5`).
- Klopt de zin niet, dan krijgt het model één herkansing met de juiste plaats; blijft hij, dan staat de melding onder
  het antwoord. Bij twijfel (geen of meer passende rijen, twee maten, een totaal dat niet past, een ontkenning, vraag,
  benadering of plaats van onderen) geen melding.
