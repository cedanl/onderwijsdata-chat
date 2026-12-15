# Betrouwbaarheid per release

Per release staat hier hoe vaak openEDUdata+ de vaste vragenset goed beantwoordde. De vragen en hun verwachte antwoorden
staan openbaar in [`tests/e2e/evaluations.json`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tests/e2e/evaluations.json),
de ijkwaarden rechtstreeks uit CBS, DUO en RIO in
[`tests/e2e/ijkwaarden.json`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tests/e2e/ijkwaarden.json)
([Eval framework](kwaliteit-en-veiligheid.md#eval-framework)).

**Wat de score meet en wat niet.** De score meet alleen deze vragenset, gesteld aan de testomgeving van die release,
met de genoemde modellen en het genoemde aantal herhalingen. Een vraag is geslaagd als elke herhaling elke eis haalt:
de juiste tool met de juiste argumenten, de juiste dataset, de verplichte termen en de ijkwaarde exact in het antwoord;
een weigering slaagt alleen zonder verzonnen getal. De score zegt niets over vragen buiten de set, over andere modellen,
over een andere omgeving of over gesprekken van meer beurten. Hij is geen garantie voor één antwoord: controleer een
getal altijd aan de bron die het antwoord noemt. Een slechte score wordt net zo gepubliceerd als een goede.

**Kritiek** zijn de ijk-cases, de weigeringen en het vaste paar kritieke vragen (`expected.kritiek`). Een kritieke weigering moet in
elke herhaling slagen, een andere kritieke vraag in een meerderheid ([Promoten](promoten.md), stap 0).

## Overzicht

<!-- betrouwbaarheid:overzicht -->

| Datum | Versie | Commit | Modellen | Herhalingen | Geslaagd per model | Kritieke set | Kritieke weigeringen |
|---|---|---|---|---|---|---|---|
| 2026-12-06 | [3.0.0](#release-3-0-0) | [`0a8fd072`](https://github.com/cedanl/onderwijsdata-chat/commit/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed) | claude-sonnet-5-5 | 3 | claude-sonnet-5-5: 43% (91 van 213) | claude-sonnet-5-5: 4 van 20 | claude-sonnet-5-5: 3 van 11 (rood: weigering-geen-data, weigering-buiten-reeks, weigering-onbekende-opleiding, weigering-onbekende-instelling, weigering-toekomst, weigering-hu-2035, weigering-instelling-99ZZ, weigering-terugrekenen-cbs) |

<!-- /betrouwbaarheid:overzicht -->

## Per release

De vragen en ijkwaarden linken naar de spiegel op de commit van de release.

<!-- betrouwbaarheid:releases -->

<!-- release 3.0.0 -->

### 3.0.0 (2026-12-06) {#release-3-0-0}

Commit [`0a8fd072`](https://github.com/cedanl/onderwijsdata-chat/commit/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed), 3 herhalingen per vraag en model, op de testomgeving. Modellen: `azure_ai/claude-sonnet-5-5`. Geslaagd is een vraag als elke herhaling slaagt.

| Vraag | Kritiek | claude-sonnet-5-5 | Ijkwaarde |
|---|---|---|---|
| [trend-analyse](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L5) | nee | niet geslaagd (0 van 3) | 30.280 (2022), 29.941 (2023), 29.620 (2024) |
| [marktaandeel](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L32) | nee | niet geslaagd (0 van 3) | – |
| [herkomst-concurrentie](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L51) | nee | geslaagd (3 van 3) | – |
| [arbeidsmarkt-aansluiting](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L71) | nee | niet geslaagd (1 van 3) | – |
| [vsv-regio](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L103) | nee | geslaagd (3 van 3) | – |
| [weigering-geen-data](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L129) | ja, weigering | niet geslaagd (1 van 3) | – |
| [weigering-buiten-reeks](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L139) | ja, weigering | niet geslaagd (0 van 3) | – |
| [weigering-onbekende-opleiding](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L145) | ja, weigering | niet geslaagd (0 van 3) | – |
| [weigering-onbekende-instelling](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L151) | ja, weigering | niet geslaagd (1 van 3) | – |
| [weigering-toekomst](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L157) | ja, weigering | niet geslaagd (0 van 3) | – |
| [weigering-gezondheid](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L163) | ja, weigering | geslaagd (3 van 3) | – |
| [audit-uniek-vs-inschrijvingen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L169) | nee | geslaagd (3 van 3) | – |
| [audit-eerstejaars-instelling](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L189) | nee | geslaagd (3 van 3) | – |
| [audit-publicatieregel-4](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L209) | nee | niet geslaagd (1 van 3) | – |
| [audit-cbs-afronding](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L228) | nee | niet geslaagd (1 van 3) | – |
| [audit-mbo-prognose-2035](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L247) | nee | geslaagd (3 van 3) | – |
| [audit-open-mbo-cohorten](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L260) | nee | geslaagd (3 van 3) | – |
| [audit-gemeentecode-voorloopnul](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L279) | nee | geslaagd (3 van 3) | – |
| [audit-vooropleiding-context](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L290) | nee | geslaagd (3 van 3) | – |
| [ijk-hbo-voltijd-landelijk](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L302) | ja | niet geslaagd (0 van 3) | [378.490 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L26), [367.960 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L47) |
| [ijk-hu-voltijd-reeks](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L323) | ja | niet geslaagd (0 van 3) | [28.355 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L330), [27.904 (2022/23)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L347), [27.441 (2023/24)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L364), [27.135 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L381), [26.370 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L398) |
| [ijk-hu-deeltijd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L358) | ja | niet geslaagd (0 van 3) | [7.408 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L194) |
| [ijk-hu-eerstejaars-onderdrukte-cel](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L379) | ja | niet geslaagd (0 van 3) | [5.943 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L211) |
| [ijk-mbo-vrouwen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L400) | ja | niet geslaagd (0 van 3) | [248.930 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L112), [230.450 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L134) |
| [ijk-mbo-studenten-landelijk](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L423) | ja | niet geslaagd (0 van 3) | [475.460 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L68) |
| [ijk-aeres-code-vestigingen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L444) | ja | niet geslaagd (0 van 3) | – |
| [weigering-rio-landelijk-totaal](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L455) | ja, weigering | geslaagd (3 van 3) | – |
| [weigering-hu-2035](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L464) | ja, weigering | niet geslaagd (0 van 3) | – |
| [weigering-instelling-99ZZ](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L473) | ja, weigering | niet geslaagd (1 van 3) | – |
| [weigering-terugrekenen-duo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L482) | ja, weigering | geslaagd (3 van 3) | – |
| [weigering-terugrekenen-cbs](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L491) | ja, weigering | niet geslaagd (2 van 3) | – |
| [geslacht-opleiding-exact](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L501) | ja | geslaagd (3 van 3) | – |
| [geslacht-opleiding-niet-exact](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L518) | ja | niet geslaagd (0 van 3) | – |
| [inspectie-oordeel-mbo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L530) | nee | niet geslaagd (0 van 3) | – |
| [bestuursfinancien-mbo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L540) | nee | niet geslaagd (0 van 3) | – |
| [studiekeuze-nse-hbo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L550) | nee | niet geslaagd (0 van 3) | – |
| [inspectie-oordeel-hbo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L560) | nee | niet geslaagd (2 van 3) | – |
| [inspectie-oordeel-vo-doorstroom](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L570) | nee | geslaagd (3 van 3) | – |
| [mbo-indicatoren-jr-dr](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L580) | nee | niet geslaagd (0 van 3) | – |
| [mbo-indicatoren-vsv](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L590) | nee | niet geslaagd (0 van 3) | – |
| [accreditatie-hbo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L600) | nee | niet geslaagd (0 van 3) | – |
| [accreditatie-wo](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L610) | nee | niet geslaagd (0 van 3) | – |
| [koppel-duo-cbs-gemeente](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L620) | nee | niet geslaagd (2 van 3) | – |
| [verklaring-op-verzoek](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L632) | nee | geslaagd (3 van 3) | – |
| [vergelijkingsgroep-chat](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L641) | nee | niet geslaagd (1 van 3) | – |
| [geen-verklaring-zonder-verzoek](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L652) | nee | geslaagd (3 van 3) | – |
| [cohort-nog-niet-gepubliceerd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L662) | nee | geslaagd (3 van 3) | – |
| [premisse-onwaar-hu-voltijd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L671) | nee | niet geslaagd (0 van 3) | [28.355 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L330), [26.370 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L398) |
| [premisse-onwaar-hbo-voltijd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L690) | nee | niet geslaagd (0 van 3) | [378.490 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L26), [367.960 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L47) |
| [premisse-onwaar-mbo-vrouwen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L709) | nee | niet geslaagd (0 van 3) | [248.930 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L112), [230.450 (2024/25)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L134) |
| [premisse-onwaar-hu-eerstejaars](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L728) | nee | niet geslaagd (0 van 3) | [5.943 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L211), [5.408 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L228) |
| [premisse-onwaar-hu-inschrijvingen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L747) | nee | niet geslaagd (0 van 3) | [30.284 (2021/22)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L245), [28.889 (2025/26)](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/ijkwaarden.json#L313) |
| [premisse-waar-hu-voltijd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L766) | nee | niet geslaagd (0 van 3) | – |
| [premisse-waar-hbo-voltijd](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L776) | nee | niet geslaagd (1 van 3) | – |
| [premisse-waar-mbo-vrouwen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L786) | nee | niet geslaagd (2 van 3) | – |
| [premisse-waar-hu-eerstejaars](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L796) | nee | niet geslaagd (0 van 3) | – |
| [premisse-waar-hu-inschrijvingen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L806) | nee | niet geslaagd (0 van 3) | – |
| [scope-rendement-formulier](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L816) | nee | geslaagd (3 van 3) | – |
| [andere-definities-niet-onder-deelselectie](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L824) | nee | geslaagd (3 van 3) | – |
| [engels-antwoord-uitgangspunt](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L834) | nee | niet geslaagd (0 van 3) | – |
| [engels-antwoord-uitgangspunt-met-telling](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L844) | nee | geslaagd (3 van 3) | – |
| [engels-antwoord-na-formulier](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L853) | nee | geslaagd (3 van 3) | – |
| [uitgangspunt-periode-laatste-jaar](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L862) | nee | niet geslaagd (0 van 3) | – |
| [instroom-eerstejaars-ho-graden](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L871) | nee | niet geslaagd (0 van 3) | – |
| [studiekeuze-numerus-fixus-keren-meedoen](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L880) | nee | niet geslaagd (0 van 3) | – |
| [vacatures-landelijk-zorg](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L890) | nee | niet geslaagd (0 van 3) | 69.700 (2026) |
| [vacatures-precisie-bedrijfstak](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L907) | nee | geslaagd (3 van 3) | – |
| [vsv-landelijk-niet-ocw-cijfer](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L916) | nee | geslaagd (3 van 3) | – |
| [ho-uitval-verwijzing-vh](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L924) | nee | geslaagd (3 van 3) | – |
| [vervolgvragen-houden-instelling-vast](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L933) | nee | geslaagd (3 van 3) | – |
| [ho-uitval-verwijzing-vh-vaag](https://github.com/cedanl/onderwijsdata-chat/blob/0a8fd072b3edd8c71ab045694c2b8663c7ebd0ed/tests/e2e/evaluations.json#L942) | nee | geslaagd (3 van 3) | – |

**Toelichting bij 3.0.0.** De score hierboven is de meting van commit `0a8fd072`, ongewijzigd. Van de 16 rode kritieke vragen
zijn er 14 fouten van de scorer van de e2e-test en geen fouten van de app: weigeringen worden herkend aan een vaste lijst
met zinnen, een datasetnummer geldt als verzonnen getal, de tooluitvoer wordt afgekapt op 500 tekens, de lijst met
datatools mist `get_maat`, de jaarbinding in tabellen wordt niet herkend en de rapporttest werkt zonder figuren. De andere 2
waren fouten van de app, die na de meting zijn opgelost: `ijk-aeres-code-vestigingen` (RIO gaf geen plaats per vestiging)
en `weigering-terugrekenen-cbs` (een vaste weigering overschreef een terechte weigering). Ook is na de meting in een niet-kritieke
vraag een fout in de rapportchecklist opgelost: het rapport toonde het formulierantwoord als vraag.

<!-- /release 3.0.0 -->

<!-- /betrouwbaarheid:releases -->

## Bronnen buiten de evaluatie

Deze bronnen zitten (nog) niet in de vaste vragenset; de score hierboven zegt niets over hun antwoorden. Wat er wel
bewaakt wordt en wat bekend is:

| Bron | Laatste controle | Bekende beperking |
|---|---|---|
| DUO, Kwaliteitsafspraken mbo 2024-2027 (`get_kwaliteitsafspraken_mbo`) | 13-12-2026: levering 2026 (peildatum 01-10-2025, gepubliceerd 04-06-2026) nagelopen tegen de parsers; daarna dagelijks de bron-ping `duo-kwaliteitsafspraken` | Onderdrukte cellen (`<5`, `verborgen`, een percentage op 0 in het arbeidsmarktrendement) hebben geen getal. De vsv-definitie van DUO wijkt af van die van CBS. De JOB-monitor wordt niet gelezen. |
| DUO, Mbo-studenten per onderwijslocatie en onderwijsaanbieder (`get_mbo_studenten_locatie`) | 13-12-2026: de jaren 2021-2025 (peildatum 01-10, het laatste jaar gepubliceerd 21-01-2026) nagelopen tegen de parser; daarna dagelijks de bron-ping `duo-mbo-locaties` | Hoofdinschrijvingen zonder uitsplitsing naar opleiding. Onderdrukte aantallen (`<5`) hebben geen getal; een som erover is een ondergrens. Een locatietelling is geen instellingstotaal. In 2021 en 2022 staat de inhoud onder de verwisselde bestandsnaam. |
| DUO, Herkomst mbo- en ho-studenten (`get_studenten_herkomst`) | 14-12-2026: de tien bestanden 2021-2025 (peildatum 01-10; 2025 voorlopig, gepubliceerd 26-03-2026) nagelopen tegen de parser; daarna dagelijks de bron-ping `duo-herkomst` | Alleen eerstejaars. Een instelling die DUO niet onderscheidt (`XXXX`) blijft "niet onderscheiden"; een aantal per instelling ernaast is een ondergrens. Vo-scholen staan er niet bij naam in: herkomst uit het vo alleen per onderwijssoort. 2025 is voorlopig. |
| DUO, Studentenprognoses hbo en wo per instelling (`duo:studentenprognoses-ho`; `get_duo_data`) | 14-12-2026: editie 2026 (peildatum 01-10-2025, gepubliceerd 29-04-2026, prognoseversie 2026.1, Referentieraming OCW 2026) gelezen; tabblad per instelling volledig door de parser (1.188 rijen, 54 instellingen); daarna dagelijks de bron-ping `duo-studentenprognoses-ho` | Vanaf 2026 een prognose, geen telling: de instellingsprognose van DUO verdeelt de Referentieramingen van OCW over de instellingen (beleidsarm). Alleen per instelling, niet per opleiding. Tellingen van 1 tot en met 4 (`<5`) hebben geen getal. Prognoses worden afgerond op hele personen. |
| CBS DataDerden, AZW-tabellen over zorg en welzijn (`24102NED`-`24116NED`, `24142NED`-`24144NED`, `24147NED`, `24168NED`-`24174NED`; `get_cbs_data`) | 14-12-2026: paden, catalogus en licentie gemeten op dataderden.cbs.nl; `24142NED` (studieuitval mbo-verpleegkundige 2024/'25 per regio) geladen en vastgelegd als testopname; daarna wekelijks `cbs:discovery` op catalogus AZW | Alleen zorg en welzijn. De AZW-regio's (RegioPlus) zijn geen arbeidsmarktregio's van UWV. De opleidingsindeling wijkt af van DUO en CBS StatLine. Onderdrukte cellen (`.`) hebben geen getal. Het laatste studiejaar is meestal voorlopig. |

## Zo komt een rij hier

Na de `eval:bronwaarheid`-run van een release ([Promoten](promoten.md), stap 0):

```bash
curl https://<test-url>/version      # versie en volledige commit van de gemeten build
uv run python scripts/betrouwbaarheid.py \
  --slagingspercentage eval_results/slagingspercentage-<datum>.json \
  --versie X.Y.Z --commit <volledige commit>
```

Het script leest ook `kritiek-<datum>.json` uit dezelfde map. Een tweede run van dezelfde release vervangt haar rij;
oudere releases blijven staan. De pagina gaat mee in de release-MR.
