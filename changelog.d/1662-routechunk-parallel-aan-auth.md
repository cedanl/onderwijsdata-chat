### Laden: de chat opent sneller bij een koude lading (#1662)
- Bij het openen van `/chat` (en `/dashboards`, `/rapporten`, `/bronnen`) haalt de browser het deel van de app voor die
  pagina meteen op, naast de inlogcontrole, in plaats van erna. Met een bewaarde sessie gaan de statuscheck en het
  ophalen van de gebruiker ook tegelijk weg, in plaats van na elkaar.
- Wat de inlogcontrole beslist, blijft hetzelfde: zonder geldige sessie volgt het loginscherm, en een geweigerd token
  beëindigt de sessie zoals voorheen. De andere pagina's blijven buiten de eerste lading.
