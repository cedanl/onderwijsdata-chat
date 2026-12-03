### Chat: een leeg afgebroken antwoord blijft staan, met "Probeer opnieuw" (#1354)
- Viel de verbinding weg voordat een antwoord iets liet zien, bijvoorbeeld bij een herhaalde vraag om een
  visualisatie, dan stond er live wel "Verbinding verbroken — antwoord onvolledig", maar na herladen of heropenen was
  het antwoord weg, met de knop "Probeer opnieuw". Nu komt zo'n leeg afgebroken antwoord terug met de regel en de knop,
  die de vraag ervoor opnieuw stuurt. Ook een afgerond antwoord zonder tekst blijft staan, met "Geen antwoord
  ontvangen — stuur je vraag opnieuw".
- Aan de serverkant sluit een beurt zonder tekst, grafiek of formulier altijd af met een Nederlandse melding, ook bij
  een tweede gelijke grafiekvraag waarop het model leeg of zonder grafiek antwoordt; de regel eronder zegt dan dat de
  grafiek ontbreekt. Een beurt die de gebruiker zelf stopte, houdt haar eigen regel.
