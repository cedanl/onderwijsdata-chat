---
icon: lucide/life-buoy
---

# Problemen oplossen

| Wat je ziet | Wat het betekent | Wat je doet |
|---|---|---|
| "Je sessie is verlopen. Log opnieuw in." | Een sessie duurt 8 uur en wordt bij gebruik verlengd tot 24 uur na het inloggen. | Log opnieuw in. |
| "Te veel inlogpogingen. Probeer het over N seconden opnieuw." | Een limiet op inlogpogingen. | Wacht het aantal seconden dat de melding noemt. |
| "Te veel verzoeken in korte tijd. Probeer het over 10 minuten opnieuw." | Een limiet op het aantal vragen per tijd. | Wacht zo lang als de melding noemt: in minuten, of in seconden als het minder dan een minuut is. **Opnieuw** onder de melding werkt pas als die tijd voorbij is. |
| "De AI-dienst is even druk." | Het taalmodel achter de assistent krijgt nu te veel vragen van iedereen samen; het ligt niet aan jouw vragen. De assistent probeert het eerst zelf een paar keer opnieuw. | Wacht even en kies **Opnieuw**. |
| "Je hebt het budget voor vandaag bereikt." of "… voor deze maand bereikt." | Je hebt je vragen voor vandaag of deze maand opgebruikt. | Wacht tot het budget vernieuwt. Zie [Hoeveel vragen je kunt stellen](#hoeveel-vragen-je-kunt-stellen). |
| "Chat is vol (20 vragen). Begin een nieuw gesprek om door te gaan." | Een gesprek heeft hoogstens 20 vragen. | Begin een nieuw gesprek. |
| "Het is nu erg druk. Probeer het over een paar minuten opnieuw." | Er stellen nu veel mensen tegelijk een vraag, en je vraag kreeg niet op tijd een plaats. | Probeer het over een paar minuten opnieuw. |
| Een foutmelding in het antwoord, of een antwoord dat afbreekt | De vraag mislukte, bijvoorbeeld door het maximale aantal stappen of een limiet van het model. | Kies **Opnieuw**. Met **Geavanceerd** staat er ook "Opnieuw met" een ander model, en dat lukt vaak wel. |
| Een melding onder de navigatie over een bron | Een bron antwoordt niet. De assistent meet dat standaard elke 120 seconden. | Wacht en probeer het later opnieuw. Zie [Actualiteit van de bronnen](databronnen.md#hoe-actueel-zijn-de-cijfers). |
| "Eerste versie van dit antwoord is aangepast na controle" | De controle vond een fout in het eerste antwoord. | Lees het aangepaste antwoord en de regel "Let op". |
| "Zinnen met een getal dat niet in de opgehaalde data staat, zijn weggelaten." | De controle haalde een zin of tabelrij weg. | Vraag opnieuw als je de weggelaten gegevens nodig hebt. |
| "Deze cel is door de bron onderdrukt; terugrekenen doe ik niet." | De bron publiceert kleine aantallen niet. Het antwoord gaf een getal dat precies zo'n cel teruggeeft: een totaal min de zichtbare delen. Een gewone som per niveau, een niveaucode of een rekenstap als `axis=1` telt daarbij niet als totaal. | Dit is bedoeld en geen fout. Het antwoord noemt de zichtbare cellen en het totaal. |
| Een getal met "ten minste" of "≥" | Een som met een onderdrukte cel is een ondergrens. | Lees het als minimum. |
| Een download mislukt | De CSV-download lukte niet. | Kies "Vraag opnieuw stellen" (met **Geavanceerd**). |
| Een gesprek of rapport staat na het verwijderen weer in de lijst | De server kon de verwijdering niet verwerken. | Kies "Opnieuw proberen" in de melding. |
| De knoppen "Exporteer al mijn gegevens" en "Verwijder al mijn gegevens" ontbreken | Zonder eigen login ben je de gedeelde gebruiker `gast`. | Log in met een eigen account. |
| Het antwoord wijkt af van je eigen cijfers | DUO en CBS tellen hetzelfde met een andere definitie of peildatum, en een bestand telt soms personen en soms inschrijvingen. | Lees de regels onder het antwoord, en bij een vaste maat de regel "Ter controle". |

## Hoeveel vragen je kunt stellen

Elke vraag kost rekenwerk van het AI-model. Daarom heeft elk account een budget per dag en een budget per maand.

- **Per dag: ongeveer 150 vragen.** Dat is een gemiddelde over gewone en zware vragen samen. Een korte vraag over één cijfer kost weinig. Een zware vraag kost meer: veel bronnen, een analyse of een lange uitleg. Een rapport kost het meest. Hoeveel vragen je echt kunt stellen, hangt dus af van wat je vraagt.
- **Per maand: ongeveer 1.500 vragen.** Ook dit is een gemiddelde, met hetzelfde voorbehoud.
- **Wanneer het vernieuwt.** Het dagbudget is weer vol om 01:00 Nederlandse tijd, in de zomer om 02:00 (dan wisselt de dag in UTC). De melding noemt dat moment, bijvoorbeeld "Morgen om 01:00", of "Vandaag om 01:00" als je na middernacht maar vóór dat moment vraagt. Het maandbudget is weer vol op de 1e van de volgende maand. De melding noemt die datum.
- **Hoeveel je nog hebt.** De verbruiksmeter in de chat toont het percentage en ongeveer hoeveel vragen er nog in passen: op een computer onder het invoerveld, op een telefoon in het menu **⋯** onder **Verbruik**. Vanaf 80% staat er een waarschuwing boven het invoerveld. Zie [Hoe zie ik hoeveel vragen ik nog kan stellen?](faq.md#hoe-zie-ik-hoeveel-vragen-ik-nog-kan-stellen)
- **Je werk blijft staan.** Is je budget op, dan kun je even geen nieuwe vragen stellen. Je gesprekken en rapporten blijven gewoon staan en je kunt ze blijven lezen.
- **Berichtlimiet: 30 per 10 minuten.** Los van het budget kun je hoogstens 30 vragen in 10 minuten stellen. Een vraag, een formulierkeuze, een plan, een rapport en "Herhaal deze analyse" tellen mee; een dashboard niet. Daarboven zegt de melding hoe lang je moet wachten, in minuten (naar boven afgerond) of, onder een minuut, in seconden.
- **20 vragen per gesprek.** Een gesprek heeft hoogstens 20 vragen. Bij 20 staat er "Chat is vol". Begin dan een nieuw gesprek; het oude gesprek blijft staan.
- **Wachten op een plaats.** Stellen veel mensen tegelijk een vraag, dan wacht je vraag eerst op een plaats. Duurt dat te lang, dan staat er "Het is nu erg druk." Probeer het dan over een paar minuten opnieuw. Dit telt niet mee voor je budget.

Deze aantallen gelden voor de demo-omgeving (playground) en zijn afgerond: het budget (3 mln per dag, 30 mln per maand) gedeeld door 20.000 per gemiddelde vraag, dezelfde schatting als de verbruiksmeter. Ze kunnen veranderen.

## Als de assistent wordt bijgewerkt of even niet bereikbaar is

openEDUdata+ draait als één serverproces. Dat houdt de dienst eenvoudig, maar je kunt het als gebruiker merken.

- **Beschikbaarheid: best effort.** We streven ernaar dat de assistent bereikbaar is, maar er is geen afgesproken percentage en geen garantie. De assistent is in de demofase.
- **Updates komen wanneer ze nodig zijn.** Er zijn geen vaste onderhoudsvensters. Tijdens een update is de assistent even niet bereikbaar. Wat je dan ziet:
    - Een antwoord dat op dat moment wordt geschreven, breekt af met "Verbinding verbroken — antwoord onvolledig". Je gesprek en je rapporten blijven bewaard.
    - De getallen in zo'n afgebroken antwoord blijven "…": de getalcontrole heeft het antwoord nooit gezien. De melding zegt dan "Getallen niet getoond: dit antwoord is niet gecontroleerd." Met **Probeer opnieuw** krijg je een volledig, gecontroleerd antwoord. Dat geldt ook als je de pagina ververst of het tabblad sluit terwijl een antwoord nog binnenkomt (dan staat er "Gestopt omdat je wegging", want je stopte het zelf), als je zelf op **Stop** drukt, en als de tijdsgrens de vraag stopt: ook dan heeft de getalcontrole het antwoord niet gezien. Bij **Maak rapport** staat zo'n vraag in de lijst met "Antwoord gestopt, niet gecontroleerd".
    - Onder het invoerveld staat "De app wordt bijgewerkt. De verbinding komt vanzelf terug." De assistent verbindt zelf opnieuw zodra de nieuwe versie draait; je hoeft de pagina niet te verversen.
    - Is de verbinding terug, dan stel je de afgebroken vraag opnieuw met **Probeer opnieuw**.
    - Duurt het langer dan 12 minuten, dan staat er "Geen verbinding." met de knop **Opnieuw verbinden**.
- **Bij een storing van de server** start het platform de server vanzelf opnieuw. Tot die weer draait, is de assistent niet bereikbaar. Valt de server weg zonder netjes af te sluiten, dan staat er na een halve minuut "Geen verbinding." met de knop **Opnieuw verbinden**. Je hoeft er niet op te klikken: de assistent vraagt daarna elke 30 seconden of de server terug is en verbindt dan zelf. Een antwoord dat op dat moment werd geschreven, breekt af zoals bij een update.
- **Hoe we reageren.** Een storing die we zelf merken of die aan ons wordt gemeld, pakken we zo snel als het kan op. Er is geen afgesproken reactie- of hersteltijd en geen bereikbaarheidsdienst buiten werktijd.

## Een bron antwoordt niet

De assistent controleert regelmatig of CBS, DUO, RIO, UWV en de Onderwijsinspectie antwoorden. Antwoordt een bron niet, dan staat er bij het openen van de assistent een melding direct onder de navigatie, over de bovenkant van de pagina. Antwoorden alle bronnen, dan staat er niets. Een bron die niet antwoordt, blokkeert niets: de melding informeert alleen, en een vraag over een andere bron werkt gewoon.

Lost dit het niet op, of klopt de documentatie niet? [Open een issue](https://github.com/cedanl/onderwijsdata-chat/issues).
