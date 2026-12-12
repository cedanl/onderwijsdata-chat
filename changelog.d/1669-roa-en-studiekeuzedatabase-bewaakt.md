### Bronstatus: ROA en de Studiekeuzedatabase worden ook bewaakt (#1669)
- De bronstatus kijkt nu ook of ROA (de API van DataverseNL) en de Studiekeuzedatabase antwoorden. Valt een van beide
  uit, dan staat er een melding boven de pagina, zoals bij CBS, DUO, RIO, UWV en de inspectie, en zegt `/bronnen`
  "niet bereikbaar" in plaats van "onbekend".
- De Studiekeuzedatabase alleen waar haar sleutel staat (test en playground); de sleutel gaat als bearer-kop mee en
  staat nooit in een URL, log of melding. Zonder sleutel wordt ze niet geprobeerd.
