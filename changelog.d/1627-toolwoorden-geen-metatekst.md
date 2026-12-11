### Chat: "vergelijkingsgroep" en "relatie" trekken een antwoord niet meer in (#1627)
- Twee tools heten gewoon Nederlands: `vergelijkingsgroep` en `relatie`. De controle op interne tekst zocht elke
  toolnaam als heel woord, en trok zo elk antwoord in met "de vergelijkingsgroep" of "een causale relatie". Op "Wat kan
  ik hier allemaal vragen?" volgde zo de melding dat de vraag buiten het domein viel. Die twee namen tellen nu alleen als
  code (in backticks of met een haakje erachter); elke toolnaam met een underscore blijft overal een treffer.
