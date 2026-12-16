---
icon: lucide/database
---

# Databronnen begrijpen

De assistent gebruikt alleen open of gelicentieerde bronnen. Per bron staat hier wat erin zit en waar je op let. Welke hulpmiddelen de assistent daarvoor gebruikt, staat in [Wat de assistent voor je opzoekt en uitrekent](tools.md).

| Bron | Wat zit erin | Waar je op let |
|---|---|---|
| **CBS** | 171 datasets met onderwijsstatistieken over mbo, hbo en wo: studenten, diploma's, voortijdig schoolverlaters en meer, uitgesplitst naar diverse dimensies. 26 tabellen komen uit CBS DataDerden (AZW) en gaan over opleidingen en vacatures in zorg en welzijn. [Catalogus CBS](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/) | De chat laadt geen tabellen over po of vo, en geen tabellen over alle onderwijssoorten zonder sectorselectie. Eén uitzondering: negen vo-tabellen als context bij vervolgonderwijs, zie [Waarom je soms vo-cijfers ziet](#waarom-je-soms-vo-cijfers-ziet). Een AZW-tabel dekt alleen zorg en welzijn, en haar AZW-regio's zijn geen arbeidsmarktregio's van UWV: dat staat in elke bronvermelding. |
| **RIO** | Register van onderwijsinstellingen en opleidingen, met sectorfilter op mbo/hbo/wo (8 resources). [Catalogus RIO](https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/) | Een live register: er is geen wijzigingsdatum per register. |
| **DUO** | 16 open datasets over mbo, hbo en wo: prognoses, diplomering, instroom, adressen; de dataset `voprognoses` over het vo is alleen vo-context. [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl) | DUO publiceert een aantal van 1 tot en met 4 niet (als -1). De assistent sluit zulke cellen uit; een som is dan een ondergrens. De studentenprognoses hbo en wo per instelling (tot 2039) zijn ramingen op basis van de Referentieramingen van OCW, geen tellingen: dat staat bij elk antwoord. |
| **ROA** | Arbeidsmarktprognoses per opleidingsniveau en -sector (AIS 2030, de nieuwste editie in de catalogus). | De schoolverlaters en de opleidingstypen alleen landelijk; de prognose ook per arbeidsmarktregio of provincie, per opleidingsniveau en per subsector (hbo, wo en mbo; voor het mbo ook per regio). Het mbo-opleidingstype geeft de chat alleen landelijk. Onder het antwoord staat welke cijfers landelijk zijn. |
| **Vacatures (CBS)** | 83599NED (openstaand, per provincie en bedrijfstak, per kwartaal) en 85081NED (ontstaan, per beroep, landelijk, per jaar). | Voorlopige kwartalen krijgen een regel "voorlopig cijfer". |
| **UWV** | Open Match vacatures, momentopname van mei 2023. | Een archief: UWV maakt de reeks niet meer. In de chat staat het resultaat met een archiefveld. |
| **Onderwijsinspectie** | Het oordeel over het bestuur van een mbo-instelling, maandelijks bijgewerkt. Voor het vo alleen per afdeling en alleen als context bij een vraag over vervolgonderwijs. | Het oordeel geldt voor het bestuur, niet voor een vestiging of opleiding. Voor het hoger onderwijs bestaat geen oordeel per bestuur. |
| **DUO, indicatoren mbo** | Jaarresultaat, diplomaresultaat en nieuwe voortijdig schoolverlaters per mbo-instelling, drie schooljaren, naast de vergelijkingsgroep. | Alleen mbo, en alleen de nieuwste editie; edities mengen geeft andere cijfers voor hetzelfde schooljaar. |
| **DUO, financiële verantwoording** | Solvabiliteit, liquiditeit, rentabiliteit en rijksbijdragen per bestuur van een mbo-, hbo- of wo-instelling, de laatste vijf verslagjaren. | Per bestuur, niet per instelling. Besturen die DUO aan po of vo toerekent, laadt de assistent niet. |
| **DUO, accreditatie** | De accreditatiedatums van hbo- en wo-opleidingen per instelling, dagelijks bijgewerkt. | Alleen datums. Het bevat geen oordeel van de NVAO en geen besluit of rapport. |
| **Wettelijk collegegeld** | Het wettelijk collegegeld per studiejaar uit de Regeling financiën hoger onderwijs. | Voor deeltijd en duaal een minimum en een maximum: de instelling kiest het bedrag. |
| **Universiteiten van Nederland (WOPI)** | Personeel in dienst van de universiteiten. | Alleen wo en alleen op de testomgeving; voor hbo en mbo bestaat geen open personeelsbestand per instelling. |
| **Studiekeuzedatabase (LCSK)** | Gelicentieerde data van het Landelijk Centrum Studiekeuze (studententevredenheid, doorstroom, numerus fixus, toelatingseisen), voor het dashboard Opleidingen en voor vragen in de chat, ook in combinatie met DUO-aantallen. | Geen open data; alleen hbo en wo, geen mbo. Alleen op omgevingen waar de sleutel staat (test en playground). |

## Wat "een opleiding" is in het mbo-opleidingsaanbod

In het mbo-opleidingsaanbod (`mbo_opleidingsaanbod`) telt de assistent een opleiding als één crebo (`ERKENDEOPLEIDINGSCODE`) van het type mbo-kwalificatie, met het niveau uit `MBONIVEAU`. Een rij in het bestand is één aangeboden opleiding op één locatie in één leerweg; tel je namen, dan krijg je een ander getal. Die regel staat onder het antwoord in het blok **Telling**.

## Wat "gearchiveerd" betekent

Een gearchiveerde CBS-tabel is een tabel die CBS niet meer bijwerkt. De assistent zet er dan "gearchiveerd" en de laatste periode bij, bijvoorbeeld "gearchiveerd, laatste periode 2016/'17". Het vacature-archief van UWV (peildatum 16-05-2023) heet zo omdat UWV de reeks niet meer bijwerkt.

## Waarom je soms vo-cijfers ziet

De chat werkt voor mbo, hbo en wo. Daarop is één uitzondering: negen CBS-tabellen en één DUO-dataset over het vo geven context bij een vraag over vervolgonderwijs, bijvoorbeeld wie vanuit het vo naar het mbo, hbo of wo doorstroomt. Die tabellen verschijnen alleen als vo-context.

## Voortijdig schoolverlaten en uitval

- **Landelijk vsv-cijfer (CBS 85368NED):** jongeren die het onderwijs verlaten zonder startkwalificatie, per schooljaar. Dat is niet het cijfer nieuwe vsv'ers dat OCW/DUO publiceert: OCW/DUO telt een andere definitie en populatie (bekostigd onderwijs, DUO-registratie, een leeftijdsgrens), en dat cijfer ligt lager. Het resultaat van de assistent zegt dat ook.
- **Uitval in het hbo en wo:** de assistent heeft daar geen uitvalcijfer voor. De CBS-cohorttabellen tellen "uit het hbo op peilmoment": wie naar het wo overstapt telt mee, het gaat om alle hbo-starters (ook Ad en deeltijd) en het laatste cohort is 2022. De Vereniging Hogescholen telt uitval uit het hoger onderwijs bij voltijd bachelors. De assistent rekent dus geen eigen percentage uit en verwijst naar de Factsheet Studiesucces van de Vereniging Hogescholen.

## Studiekeuzedatabase: hoe de assistent selecteert en sorteert

De leveringsvoorwaarden van het Landelijk Centrum Studiekeuze (LCSK, versie 25.1, artikel 5) vragen dat wie uit de data een selectie of rangorde maakt, publiek uitlegt hoe. Dit is die uitleg. De assistent kiest alleen welk overzicht en welke filters bij je vraag passen; selecteren, sorteren, afronden en het landelijke cijfer doet de code, en de assistent neemt de getallen letterlijk over.

- **Selectie:** een opleiding komt in het antwoord als ze past bij alle filters uit je vraag: instelling, opleiding, hbo of wo, graad, voltijd/deeltijd/duaal, plaats en numerus fixus. Een opleidingsnaam wordt de landelijke studie waar hij bij hoort, zodat alle aanbieders meedoen, ook als een instelling de opleiding anders noemt ("Verpleegkunde" en "Opleiding tot Verpleegkundige" zijn dezelfde studie). Het antwoord zegt hoeveel opleidingen op de naam alleen pasten van het totaal. Dat geldt in elk overzicht, ook bij numerus fixus, toelating en de cijfers van één studie. Passen er meer studies of instellingen bij een naam, dan vraagt de assistent welke je bedoelt. Vindt een overzicht niets bij een naam die wel bij een studie hoort, dan zegt de assistent dat de opleiding bestaat en alleen dit overzicht niets gaf. Er wordt geen opleiding weggelaten om haar cijfers en niets geschat of aangevuld.
- **Volgorde:** standaard op naam: geen rangorde. Alleen als je erom vraagt, sorteert de assistent op één cijfer, het studentenoordeel (NSE) of de doorstroom naar jaar 2, met de vaste toelichting dat dit een rangorde op één cijfer is en geen oordeel over de kwaliteit van een opleiding. Het aantal respondenten hoort alleen bij het studentenoordeel; het zegt niets over de omvang van een cohort of de zekerheid van doorstroom en rendement. Een staafgrafiek van deze cijfers staat in dezelfde volgorde als de tabel, niet op waarde; een opleiding zonder cijfer staat erin als lege staaf.
- **Vergelijken:** wil je een opleiding naast andere aanbieders zien, dan zet de assistent alle aanbieders van dezelfde studie op naam onder elkaar: per opleiding het eigen cijfer naast het landelijke cijfer van LCSK, met het aantal aanbieders en hoeveel daarvan een cijfer hebben. Zonder rang, top-lijst of eigen gemiddelde.
- **Geen eigen rangorde:** de assistent maakt van deze cijfers geen eigen rangorde, top-lijst of gemiddelde. Rekent hij in een eigen berekening toch zo'n volgorde of gemiddelde uit, dan krijgt hij een vaste melding dat hij die niet als rangorde mag presenteren.
- **Afronding:** studentenoordelen op twee decimalen, percentages op één decimaal. Een leeg veld blijft leeg: de assistent noemt dan geen getal, ook geen 0.
- **Bronvermelding:** onder elk antwoord staat de verplichte vermelding van LCSK met het versienummer van de data en het jaar van de NSE.

## Hoe actueel zijn de cijfers?

- Onder elk antwoord staat het blok **Bronnen**. Een CBS-regel noemt de dag waarop CBS de tabel het laatst bijwerkte en de dag waarop de assistent hem ophaalde.
- De pagina **Actualiteit van de bronnen** (`/bronnen`, link onderaan de startpagina) toont per bron en dataset de laatste periode of editie, de laatste wijziging en of het cijfer voorlopig of definitief is. Die datums zijn de stand van de catalogus van de app, niet live bij de bron opgevraagd: per dataset staat erbij wanneer de catalogus hem het laatst controleerde ("Gecontroleerd op"), per bron de oudste controle. De assistent rekent zelf geen verwachte datum uit: noemt de bron er geen, dan staat er "onbekend". Bronnen die in deze omgeving uit staan, staan er niet.
- Gearchiveerde CBS-tabellen staan niet in die lijst: ze krijgen geen nieuwe cijfers meer, maar de assistent kan ze nog wel laden. Datasets die de assistent alleen via een eigen tool opvraagt (zoals de DUO-financiën) staan er ook niet in. Onder de lijst staat per bron hoeveel het er zijn; samen met de lijst is dat het aantal datasets op de startpagina.
- Een opgehaalde tabel en de CBS-metadata gelden 24 uur.

