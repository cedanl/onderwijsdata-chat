---
icon: lucide/house
---

# openEDUdata+

**Stel vragen over open Nederlandse onderwijsdata via een AI-assistent.**

<video src="assets/demo.mp4" controls width="100%" title="Demo van openEDUdata+: een vraag stellen en het antwoord met bronnen lezen" aria-describedby="demo-tekst"></video>

<p id="demo-tekst"><strong>Wat de video laat zien (ongeveer twee minuten, zonder gesproken tekst):</strong> iemand vraagt wat het verschil in uitstroom is tussen mannen en vrouwen in het wo. De assistent stelt eerst een verduidelijkingsvraag (gediplomeerden of uitvallers, een trend of één jaar) en zoekt dan de dataset met gediplomeerden op. De stappen staan in beeld: de catalogus doorzoeken, de data laden en filteren, tellen per jaar en een grafiek maken. Het antwoord noemt wat opvalt, een mogelijke verklaring en de bron. Daarna volgt een vervolgvraag naar het verschil per studierichting, met een lijst en een korte conclusie. Deze beschrijving is het tekstalternatief; er zijn geen ondertitels.</p>

openEDUdata+ is een AI-assistent voor open Nederlandse onderwijsdata. Je stelt een vraag in gewone taal. De assistent haalt de data op uit open bronnen, een taalmodel formuleert het antwoord en code controleert de getallen tegen de opgehaalde data. Je hoeft niet te programmeren en je hoeft niets te downloaden.

## Wie zit erachter

Het project is van CEDA (Centrum Educatieve Data Analyse), onderdeel van [Npuls](https://npuls.nl/).

---

## Waar begin je?

| Je wilt | Ga naar |
|---------|---------|
| Weten wat dit is en voor wie | [Over openEDUdata+](product/over.md) |
| Zien wat je ermee kunt | [Wat kun je ermee](product/mogelijkheden.md) en [Voorbeeldvragen](product/voorbeelden.md) |
| Zelf beginnen | [Aan de slag als gebruiker](product/aan-de-slag.md) |
| Weten waar de cijfers vandaan komen | [Databronnen begrijpen](product/databronnen.md) |
| Een vraag of een probleem hebben | [Veelgestelde vragen](product/faq.md) en [Problemen oplossen](product/problemen-oplossen.md) |
| De assistent zelf draaien of koppelen | [Installatie voor ontwikkelaars](aan-de-slag.md), [API](api.md) |
| De assistent beheren | [Configuratie](configuratie/index.md) en [Hosting](hosting.md) |

De menubalk volgt dezelfde indeling: **Product & gebruik** en **Techniek & beheer**.

## Wat kun je ermee?

- **Vragen in gewone taal** — "Hoeveel studenten zijn er ingeschreven in het wo in 2023?" of "Vergelijk mbo-diplomering tussen regio's"
- **Interactieve grafieken en kaarten** — de assistent maakt automatisch Plotly-visualisaties en choropleth-kaarten op basis van je vraag
- **Dashboards** — vaste dashboards per instelling, waar de omgeving ze aanzet: drie (Mijn instelling, Arbeidsmarkt, Landelijk), en waar de Studiekeuzedatabase aan staat vier, met Opleidingen
- **Reproduceerbare code** — met de instelling "Geavanceerd" staat bij de datastappen een Python-snippet waarmee je de analyse lokaal kunt herhalen; niet elke stap heeft er een (het doorzoeken van de catalogus bijvoorbeeld niet)
- **Sandbox-analyse** — voer pandas/numpy-code uit op opgehaalde data via de ingebouwde `run_analysis`-tool
- **Meerdere databronnen combineren** — CBS-statistieken, RIO-registers en DUO-datasets in één gesprek

## Databronnen

| Bron | Inhoud | Catalogus |
|------|--------|-----------|
| **CBS** | 171 datasets met onderwijsstatistieken over mbo, hbo en wo; negen daarvan gaan over het vo, alleen als vo-context voor vervolgonderwijs, en twee over vacatures: 83599NED (openstaand, per provincie en bedrijfstak, per kwartaal; in de chat via `get_vacatures`, ook in de dashboards) en 85081NED (ontstaan, per beroep, landelijk, per jaar; via `get_ontstane_vacatures`). 26 tabellen komen uit CBS DataDerden (AZW): instroom, deelnemers, diploma's, rendement en uitval van mbo-, hbo- en wo-opleidingen in zorg en welzijn, en de vacatures in zorg en welzijn naar gevraagd onderwijsniveau | [catalogus/cbs](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/) |
| **RIO** | Register van onderwijsinstellingen en opleidingen, met sectorfilter op mbo/hbo/wo (8 resources) | [catalogus/rio](https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/) |
| **DUO** | 15 open datasets over mbo, hbo en wo: prognoses, diplomering, instroom, adressen; één daarvan (`voprognoses`) is alleen vo-context voor vervolgonderwijs | [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl) |
| **ROA** | Arbeidsmarkt-prognoses per opleidingsniveau en -sector (AIS 2030, de nieuwste editie in de catalogus, met de schoolverlatersinformatie SIS); in de chat via `get_roa_benchmark` en in de dashboards | — |
| **UWV** | Open match vacatures (momentopname mei 2023, UWV maakt de reeks niet meer); in de chat alleen als archief via `get_uwv_vacatures`, de actuele vacatures komen van CBS | — |

## Snel aan de slag

```bash
cp .env.example .env
# Vul je API key in .env in
uv sync
(cd frontend && npm ci)   # Node.js 24 of hoger
make dev
```

Zie [Installatie voor ontwikkelaars](aan-de-slag.md) voor gedetailleerde installatie-instructies en [Configuratie](configuratie/index.md) voor alle instellingen.

---

Dit project is onderdeel van de [CEDA](https://github.com/cedanl) organisatie.

--8<-- "docs/.versie.md"
[Een fout gevonden? Open een issue.](https://github.com/cedanl/onderwijsdata-chat/issues)
