---
icon: lucide/rocket
---

# Aan de slag als gebruiker

Deze pagina is voor wie de assistent gebruikt. Zelf draaien of installeren staat onder [Installatie voor ontwikkelaars](../aan-de-slag.md).

## Inloggen

Hoe je inlogt, hangt van de omgeving af:

- Met **SURF SRAM**: de assistent gebruikt je e-mailadres als accountnaam.
- Met een **gebruikersnaam en wachtwoord** die de beheerder van de omgeving heeft ingesteld.
- Zonder login (bijvoorbeeld bij een lokale installatie): iedereen is dan de gedeelde gebruiker `gast`. Gesprekken worden bewaard, maar allemaal onder die ene gebruiker.

Welke omgeving en welk account je krijgt, regelt de beheerder van jouw omgeving. Een sessie duurt 8 uur en wordt bij gebruik verlengd tot 24 uur na het inloggen. Is je sessie verlopen, dan staat er "Je sessie is verlopen. Log opnieuw in."

## Je eerste vraag

1. Typ je vraag in het invoerveld, in gewone taal.
2. Onder het antwoord staat welk model het schreef ("Antwoord van ..."); op de omgevingen van SURF is de AI-dienst
   Microsoft Azure AI Foundry.
3. Lees het antwoord en kijk onder het antwoord naar het blok **Bronnen**.
4. Stel een vervolgvraag in hetzelfde gesprek, of begin een nieuw gesprek.

Voer geen persoonsgegevens in. De assistent waarschuwt bij een BSN, e-mailadres of telefoonnummer, maar houdt je vraag niet tegen.

## Instellingen

Je opent **Instellingen** via je naam rechtsboven. Daar staat onder meer de schakelaar **Geavanceerd**. Hij is standaard uit. Aan geeft hij je erbij:

- de Python-code per stap in de kaart "Redenering";
- de technische key bij een getal met herkomst;
- de downloads "Download data als CSV" en "Download cijfers als CSV";
- de modelkiezer.

Ook je **instelling** en **functie** staan in Instellingen. De chat gebruikt ze voor voorbeeldvragen, dashboards en de vorm van een rapport.

Geavanceerd zet alleen iets erbij. De controles, waarschuwingen en bronnen staan er altijd. Het welkomstvenster opent na elke login zolang er geen profiel in deze browser staat. Uitloggen wist instelling en functie uit de browser; je gesprekken en rapporten blijven op de server. Het venster vraagt onder meer of je de code en de data achter een antwoord wilt zien; **Nee** is de standaard.

## Je gesprekken bewaren, exporteren en verwijderen

- Je gesprekken staan in de lijst links. Eerdere gesprekken vind je daar terug.
- Verwijderen kan per gesprek; je hebt 8 seconden voor "Ongedaan maken".
- Exporteren kan als Markdown, en met Geavanceerd ook als Jupyter-notebook.
- Al je gegevens exporteren of verwijderen doe je in Instellingen, met "Exporteer al mijn gegevens" en "Verwijder al mijn gegevens". Zonder eigen login kan dat niet.

## Verder

- [Wat kun je ermee](mogelijkheden.md)
- [Voorbeeldvragen](voorbeelden.md)
- [Veelgestelde vragen](faq.md) en [Problemen oplossen](problemen-oplossen.md)

In de app zelf staat een link **Hulp** naar de veelgestelde vragen: onderaan de startpagina, onder het invoerveld van de chat en, op een telefoon, in het menu en in het ⋯-menu van de chat. In een lege chat staat ook de regel "Hoe werkt het? Veelgestelde vragen". De links openen in een nieuw tabblad.
