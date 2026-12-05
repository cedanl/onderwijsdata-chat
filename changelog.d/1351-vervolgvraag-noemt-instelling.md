### Vervolgvragen laten de instelling van het antwoord niet meer stil los (#1351)
- Bij een antwoord over één instelling noemt elke vervolgknop die instelling, of zegt hij zelf dat hij verbreedt
  ("landelijk", "alle instellingen", "in Nederland"). Een knop zonder een van beide krijgt de instelling erin ("Wat is
  de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?"); noemt hij een andere instelling, dan valt hij af.
- De LLM-eval kent een assertie op de vervolgknoppen (`expected.vervolgvragen`), met een case voor profiel Albeda.
