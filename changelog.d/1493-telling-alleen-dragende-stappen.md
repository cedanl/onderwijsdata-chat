### Herleidbaarheid: het Telling-blok noemt alleen de stappen waarop de getallen rusten (#1493)
- Liep in een beurt een vaste maat met een bestandskeuze per jaar (`get_maat`), maar kwamen de getallen van het
  antwoord uit `query_data` op één DUO-bestand, dan noemde het Telling-blok toch "bestand per schooljaar" van de vaste
  maat. Dat sprak het Uitgangspunt (één bestand) tegen. De telregels in het blok komen nu alleen van de stappen waarin
  een getal van het antwoord staat; noemt het antwoord een getal uit de vaste maat, dan blijft de regel staan.
- Rust geen getal van het antwoord op een stap, dan noemt het blok zoals voorheen de regels van alle stappen. De
  Ondergrens-regels volgen al de getallen van het antwoord (#414) en zijn niet veranderd.
