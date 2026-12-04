---
icon: lucide/life-buoy
---

# Problemen oplossen

| Wat je ziet | Wat het betekent | Wat je doet |
|---|---|---|
| "Je sessie is verlopen. Log opnieuw in." | Een sessie duurt 8 uur en wordt bij gebruik verlengd tot 24 uur na het inloggen. | Log opnieuw in. |
| "Te veel inlogpogingen. Probeer het over N seconden opnieuw." | Een limiet op inlogpogingen. | Wacht het aantal seconden dat de melding noemt. |
| "Te veel verzoeken in korte tijd. Probeer het over N seconden opnieuw." | Een limiet op het aantal vragen per tijd. | Wacht het aantal seconden dat de melding noemt. |
| Een foutmelding in het antwoord, of een antwoord dat afbreekt | De vraag mislukte, bijvoorbeeld door het maximale aantal stappen of een limiet van het model. | Kies **Opnieuw**. Met **Geavanceerd** staat er ook "Opnieuw met" een ander model, en dat lukt vaak wel. |
| Een melding boven de pagina over een bron | Een bron antwoordt niet. De assistent meet dat standaard elke 120 seconden. | Wacht en probeer het later opnieuw. Zie [Actualiteit van de bronnen](databronnen.md#hoe-actueel-zijn-de-cijfers). |
| "Eerste versie van dit antwoord is aangepast na controle" | De controle vond een fout in het eerste antwoord. | Lees het aangepaste antwoord en de regel "Let op". |
| "Zinnen met een getal dat niet in de opgehaalde data staat, zijn weggelaten." | De controle haalde een zin of tabelrij weg. | Vraag opnieuw als je de weggelaten gegevens nodig hebt. |
| "Deze cel is door de bron onderdrukt; terugrekenen geven we niet." | De bron publiceert kleine aantallen niet. | Dit is bedoeld en geen fout. |
| Een getal met "ten minste" of "≥" | Een som met een onderdrukte cel is een ondergrens. | Lees het als minimum. |
| Een download mislukt | De CSV-download lukte niet. | Kies "Vraag opnieuw stellen" (met **Geavanceerd**). |
| Een gesprek of rapport staat na het verwijderen weer in de lijst | De server kon de verwijdering niet verwerken. | Kies "Opnieuw proberen" in de melding. |
| De knoppen "Exporteer al mijn gegevens" en "Verwijder al mijn gegevens" ontbreken | Zonder eigen login ben je de gedeelde gebruiker `gast`. | Log in met een eigen account. |
| Het antwoord wijkt af van je eigen cijfers | DUO en CBS tellen hetzelfde met een andere definitie of peildatum, en een bestand telt soms personen en soms inschrijvingen. | Lees de regels onder het antwoord, en bij een vaste maat de regel "Ter controle". |

## Als de assistent wordt bijgewerkt of even niet bereikbaar is

openEDUdata+ draait als één serverproces. Dat houdt de dienst eenvoudig, maar je kunt het als gebruiker merken.

- **Beschikbaarheid: best effort.** We streven ernaar dat de assistent bereikbaar is, maar er is geen afgesproken percentage en geen garantie. De assistent is in de demofase.
- **Updates komen wanneer ze nodig zijn.** Er zijn geen vaste onderhoudsvensters. Tijdens een update is de assistent even niet bereikbaar. Wat je dan ziet:
    - Een antwoord dat op dat moment wordt geschreven, breekt af met "Verbinding verbroken — antwoord onvolledig". Je gesprek en je rapporten blijven bewaard.
    - De getallen in zo'n afgebroken antwoord blijven "…": de getalcontrole heeft het antwoord nooit gezien. De melding zegt dan "Getallen niet getoond: dit antwoord is niet gecontroleerd." Met **Probeer opnieuw** krijg je een volledig, gecontroleerd antwoord. Dat geldt ook als je de pagina ververst terwijl een antwoord nog binnenkomt.
    - Onder het invoerveld staat "De app wordt bijgewerkt. De verbinding komt vanzelf terug." De assistent verbindt zelf opnieuw zodra de nieuwe versie draait; je hoeft de pagina niet te verversen.
    - Is de verbinding terug, dan stel je de afgebroken vraag opnieuw met **Probeer opnieuw**.
    - Duurt het langer dan 12 minuten, dan staat er "Geen verbinding." met de knop **Opnieuw verbinden**.
- **Bij een storing van de server** start het platform de server vanzelf opnieuw. Tot die weer draait, is de assistent niet bereikbaar. Valt de server weg zonder netjes af te sluiten, dan staat er na een halve minuut "Geen verbinding." met de knop **Opnieuw verbinden**. Je hoeft er niet op te klikken: de assistent vraagt daarna elke 30 seconden of de server terug is en verbindt dan zelf. Een antwoord dat op dat moment werd geschreven, breekt af zoals bij een update.
- **Hoe we reageren.** Een storing die we zelf merken of die aan ons wordt gemeld, pakken we zo snel als het kan op. Er is geen afgesproken reactie- of hersteltijd en geen bereikbaarheidsdienst buiten werktijd.

## Een bron antwoordt niet

De assistent controleert regelmatig of CBS, DUO, RIO, UWV en de Onderwijsinspectie antwoorden. Antwoordt een bron niet, dan staat er bij het openen van de assistent een melding boven de pagina. Antwoorden alle bronnen, dan staat er niets. Een bron die niet antwoordt, blokkeert niets: de melding informeert alleen, en een vraag over een andere bron werkt gewoon.

Lost dit het niet op, of klopt de documentatie niet? [Open een issue](https://github.com/cedanl/onderwijsdata-chat/issues).
