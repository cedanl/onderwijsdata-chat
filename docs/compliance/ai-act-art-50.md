---
icon: lucide/scale
---

# AI Act art. 50: AI-melding en markering

Wat openEDUdata+ doet voor de transparantieplichten van artikel 50 van de AI-verordening, en waarom zo. Status: besluit
van december 2026, met een open punt onderaan.

## Wat artikel 50 vraagt

| Lid | Plicht | Voor wie |
|---|---|---|
| 1 | Wie rechtstreeks met een AI-systeem praat, weet dat. Niet nodig als het voor een redelijk geïnformeerde gebruiker al duidelijk is. | De aanbieder van het systeem |
| 2 | Tekst, beeld, audio of video die een AI-systeem genereert, is in een machine-leesbaar formaat gemarkeerd en als kunstmatig gegenereerd herkenbaar. | De aanbieder van het systeem |

De aanbieder is hier de partij die openEDUdata+ aanbiedt. Wie markeert, is dus de app zelf: de server voor de chat-API, de
MCP-server, de CSV en het Word-document, en de frontend van dezelfde release voor de HTML- en de Markdown-export van een
rapport, want die bestanden maakt de browser.

## Wat de app doet

### Lid 1: de melding

In een lege chat, vóór de eerste vraag, staat onder de welkomsttekst: "Je praat met een AI-assistent. Een AI-model
schrijft de antwoorden: controleer ze aan de bronnen." Dat geldt op elk scherm, ook op een telefoon. De regel onder het
invoerveld staat op een smal scherm niet; de melding hangt daar niet van af. De tekst staat als `AI_MELDING` in
`frontend/src/constants.js`.

Onder elk antwoord van het model staat al welk model het schreef ("Antwoord van ..."), en een rapport noemt de
AI-assistent in zijn auteursregel.

### Lid 2: de markering

Het veld heet overal `ai_generated` (`core/ai_markering.py`, in de frontend `AI_VELD`).

| Kanaal | Markering | Waarde |
|---|---|---|
| Chat (WebSocket `/api/chat`) | Veld `ai_generated` op `message_start`, `message_end` en `report_ready` | `true` voor een antwoord van het model en voor een rapport. `false` voor een tekst die helemaal uit code komt: een vast antwoord (scope-uitleg, weigering, vo-school), een ingehouden, leeg of door de provider geweigerd antwoord, en "Ik kwam niet tot een antwoord". De `text_delta`'s horen bij het bericht dat `message_start` opende. |
| HTML-rapport | `<meta name="generator" content="openEDUdata+ (AI-assistent)">` en `<meta name="ai-generated" content="true">` in de head, plus de zichtbare auteursregel "Opgesteld met openEDUdata+ (AI-assistent)" | Altijd: de tekst van een rapport schrijft het model |
| Markdown-export van een rapport | Eerste regel `<!-- ai_generated: true; generator: openEDUdata+ (AI-assistent) -->`, plus de auteursregel onder de titel | Altijd |
| Word-document van een rapport | Documenteigenschappen `keywords` = `ai-generated` en `comments` met de zin dat een AI-model de tekst schreef, plus de auteursregel in de metaregel onder de titel (ook bij een ouder rapport zonder auteursregel) | Altijd |
| CSV-export van een tabel (`/api/data/csv`) | Laatste `#`-regel van de kop: `# ai_generated: false (...)` | Altijd `false`: de tabel komt uit de bron, berekend door de server |
| MCP-server (stdio en `/mcp`) | Veld `ai_generated` in elke envelope, naast `bewijs` en `vervolg` | Altijd `false`: de server roept geen model aan. Het model van de MCP-client schrijft het antwoord; die client markeert zijn eigen tekst |
| Dashboards | Geen markering | Uitzondering, zie hieronder |
| REST-API voor gesprekken en werkboeken | Geen veld | Uitzondering, zie hieronder |

## Alleen modeltekst, niet de getallen van de server

De keuze is conservatief: de app markeert alleen tekst die het model schreef. Een getal of tabel die de server uit de
bron haalt of berekent, is geen gegenereerde content in de zin van lid 2; een tekst die helemaal uit code komt ook niet.
Waar een kanaal nooit modeltekst bevat (CSV, MCP), zegt de markering dat expliciet met `false`, zodat een lezer of
programma het verschil ziet tussen "geen modeltekst" en "niet gemarkeerd".

Een antwoord van het model bevat ook regels uit code (de telling, het uitgangspunt, de bronregel). Het hele bericht krijgt
dan `true`: het bevat modeltekst.

### Dashboards

De dashboards (mijn instelling, arbeidsmarkt, landelijk) tonen getallen uit de bron en zinnen uit code, met dezelfde
rekenregels als de tegels; er komt geen taalmodel aan te pas ([Dashboards](../dashboards.md)). Ze krijgen dus geen
markering. Komt er ooit modeltekst in een dashboard, dan krijgt die de markering zoals in de chat.

### REST-API voor gesprekken en werkboeken

`GET /api/conversations/{id}` en `GET /api/workbooks/{id}` geven terug wat de client bewaarde. De server kan per bericht
niet instaan voor wie de tekst schreef: de client stuurt hem. `role: "assistant"` zegt al welke berichten van de
assistent komen, en een bewaard rapport draagt zijn markering in zijn eigen HTML. Zie [API](../api.md#ai-markering).

## Bronnen

- Verordening (EU) 2024/1689 (AI-verordening), artikel 50 lid 1 en lid 2, en overwegingen 132 tot en met 134.
- Richtsnoeren van de Europese Commissie over de transparantieplichten van artikel 50 (20 juli 2026).
- Code of Practice over het markeren en labelen van AI-gegenereerde content (10 juni 2026).

## Open punt

De richtsnoeren en de Code of Practice zijn bij dit besluit niet opnieuw nagelezen. Te bevestigen door de eigenaar:

- de reikwijdte: alleen modeltekst, niet de getallen van de server;
- wie markeert: de app voor elk kanaal, en voor MCP de client;
- de definitieve bronverwijzing, en of een markering in de metadata (veld, meta-tag, documenteigenschap) volstaat
  of dat de Code of Practice meer vraagt, zoals een watermerk in de tekst zelf.
