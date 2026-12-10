### Rapport: een tabel uit het chatantwoord mag mee (#1535)
- In het rapportvenster staat onder elke vraag ook elke tabel uit het antwoord, met een vinkje ("Tabel: <kop>"). De
  samenvatting telt de tabellen mee. Bij Uitgebreid staan ze standaard aan, bij Kort uit; een eigen keuze blijft staan
  als je van vorm wisselt. Je kiest er hoogstens 4.
- De server leest de tabel uit het antwoord dat hij zelf schreef; na heropenen alleen uit een antwoord met bewaard bewijs.
  Elke cel gaat door dezelfde controles als de tekst van het rapport. Klopt één cel niet met de data, dan valt die tabel
  weg, met een vaste regel bij "Wat dit rapport niet beantwoordt"; het rapport komt er wel.
- Een gekozen tabel staat in het rapport, in Word en in Markdown met dezelfde rijen, kolommen en getallen als in de chat,
  ook "≥" en "ten minste". Het model schrijft er alleen een titel en een toelichting bij.
