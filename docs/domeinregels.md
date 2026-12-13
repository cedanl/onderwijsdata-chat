---
icon: lucide/scale
---

# Domeinregels

Sommige kennis over DUO-data staat niet in de data of in de metadata die de chat meekrijgt: −1 is
een onderdrukte cel en geen telwaarde, PROVINCIENAAM in de ho-bestanden is de vestiging en niet de
woonplaats, DT is deeltijd en niet duaal. Die regels staan in één bestand,
[`data/domeinregels.toml`](https://github.com/cedanl/onderwijsdata-chat/blob/main/data/domeinregels.toml).
De tools lezen het en dwingen de regels af in code, niet via een prompttekst.

Een regel toevoegen of wijzigen is een bewerking van dat bestand, geen Python. Elke regel heeft een
bron, en de tests lopen vanzelf over elke regel in het bestand.

## Wat de regels doen

| Regelsoort | Wat de tools ermee doen | Waar je het ziet |
|---|---|---|
| `[sentinel]` | Maken de waarden leeg in elke DUO-tabel die de chat laadt en melden hoeveel cellen dat waren; een totaal over zo'n cel heet een ondergrens. Een onderdrukte cel terugrekenen als totaal min de zichtbare delen weigeren `run_analysis` en `compute_kpi`, en het antwoord mag zo'n getal niet noemen (zie onder de tabel). | `get_duo_data`, `query_data`, het Telling-blok, het antwoord zelf (een totaal dat een ondergrens is krijgt "ten minste" in de kernzin en "≥" in de tabelcel), de voetnoot onder een tabel waarvan een lege cel een onderdrukte cel is (niet een combinatie zonder rij), de grafiek in de chat per punt (open marker of arcering, "ten minste" in de hover, "≥" in de tabel), de kolom `ondergrens` in de CSV, dashboards en code-snippets |
| `[opleidingsvorm]` | Geven de codes een definitie en een woord (VT → Voltijd), alleen bij de genoemde bestanden; de antwoordcontrole toetst "deeltijd (DU)" eraan. | kolomdefinitie in `get_duo_data`, grafieklabels, rapportdefinities |
| `[[kolomcorrectie]]` | Vervangen de definitie uit `onderwijsbronnen` van één kolom in de genoemde bestanden. | `get_duo_data`, `dataset_details`, `search_catalog` |
| `[[herkomst_is_vestiging]]` | Zetten een melding `niet_geschikt_voor` op de genoemde bestanden en herschrijven voorbeeldvragen die naar woonplaats vragen. | `dataset_details`, `search_catalog` |
| `[[jaarkolom]]` | Zeggen wat het jaar in een kolomnaam betekent, voor bestanden met het jaar in de kolom in plaats van een `JAAR`-kolom. Nu: de mbo-diplomakolommen `DIPMAN<j>` en `DIPVROUW<j>` van `gediplomeerde-mbo-studenten` zijn diplomajaar j met peildatum 1 oktober j: kolom 2025 is "diplomajaar 2025 (peildatum 1 oktober 2025)". Geen omrekening naar een studiejaar: DUO definieert alleen de peildatum. | `jaarkolommen` in `get_duo_data` en `dataset_details` (de betekenis, met de aanwijzing aan het model), de prompt, een jaarnoot in het Telling-blok bij data met zo'n kolom (per jaar van de geladen kolommen één zin voor de gebruiker met dat jaar ingevuld: "Kolom 2025 telt de mbo-diploma's van diplomajaar 2025 (peildatum 1 oktober 2025)."), en de bronregel: met een `peilmoment` noemt die de peildatum van het nieuwste geladen kolomjaar in plaats van de bestandsversie ("Gediplomeerde mbo-studenten, peildatum 1 oktober 2025"), ook in het manifest, onder `get_rendement_mbo` en in het bronblok van de dashboards |
| `[[telregel]]` | Zeggen wat één eenheid in een bestand is, voor bestanden waarvan de DUO-metadata geen teleenheid noemt (bijv. wat "een opleiding" is in `mbo_opleidingsaanbod`). Het CKAN-record wordt bij elke verversing overschreven; deze regel niet. Ook voor een CBS-tabel: wat de tabel telt en waar de reeks eindigt. Nu: de gearchiveerde vsv-tabellen `71291ned`-`71294ned` eindigen in 2017/'18 en tellen een andere populatie dan `85368NED`. Eén telregel per bestand of tabel. | het Telling-blok onder het antwoord (na `get_duo_data` of `get_cbs_data`; rust een getal van het antwoord op een stap, dan alleen de regels van die stappen), `telregels` in `get_duo_data` en `dataset_details` (DUO en CBS) |

`[soort]` komt precies één keer voor; `[[soort]]` is een lijst: elk blok met die kop is één regel.

**Mbo-diplomakolommen.** Kolom j (`DIPMAN<j>` + `DIPVROUW<j>`) is diplomajaar j, geteld op peildatum 1 oktober j.
DUO zegt niet welk studiejaar dat is, dus de app noemt kolom j overal "diplomajaar j (peildatum 1 oktober j)" en rekent
haar niet om naar een studiejaar, zoals bij het ho-`DIPLOMAJAAR`. Vraagt iemand naar de mbo-diploma's van een
studiejaar, dan zegt het antwoord dat DUO alleen het diplomajaar met de peildatum geeft, en kiest het model niet zelf
een kolom. Het dashboard Mijn instelling (mbo) en `get_rendement_mbo` labelen kolom j als diplomajaar j, en het
rendement deelt de eerstejaars van cohort c door kolom c + 3, de diploma's van drie jaar later.
`get_rendement_mbo` vraagt daarvoor dezelfde lader als het dashboard (`tests/test_mbo_diplomakolom.py`).

**Geen terugrekenen.** Een onderdrukte cel (DUO -1, ook een CBS-cel met '.') is vaak terug te rekenen: staat
het totaal in een totaalrij of in een totaalbestand, dan is totaal min de zichtbare delen precies de cel. Dat heet
differencing, en de bron onderdrukte de cel juist om dat kleine aantal (bij DUO 1 tot en met 4) niet te publiceren.
`tools/terugrekenen.py` zoekt per onderdrukte cel de rijen die alleen in één dimensie van haar verschillen en de
totalen die precies bij die groep horen, uit dezelfde tabel of uit een andere geladen tabel. Een uitkomst van
`run_analysis` (getal, tabel of grafiek) of `compute_kpi` die gelijk is aan zo'n reconstructie, geeft de vaste melding
"Deze cel is door de bron onderdrukt; terugrekenen doe ik niet." in plaats van het getal, en de antwoordcontrole
houdt een antwoord in dat het getal zelf uitrekent. Een verschil van twee totalen die allebei de cel bevatten, blijft
mogelijk: de cel valt daarin weg. De regel dekt één onderdrukte cel per groep; secundaire onderdrukking bij de bron
(meer cellen leeg maken zodat geen enkele terug te rekenen is) valt erbuiten. De zoektocht rekent per tabel één keer en
per unieke waarde, niet per cel, en draait in de antwoordcontrole in een thread: ook vijf grote DUO-jaarbestanden houden
de chat niet stil. Stopt de vraag of haalt ze haar tijdsgrens voordat de controle klaar is, dan geldt het antwoord als
niet gecontroleerd, met een melding; nooit als geslaagd.

## Velden

Elke regel heeft deze drie velden:

| Veld | Type | Wat erin hoort |
|---|---|---|
| `id` | tekst | Een korte naam, uniek in het bestand, bijv. `p04-diplomajaar`. Foutmeldingen en testnamen gebruiken hem. |
| `bron` | tekst, niet leeg | Waar de regel vandaan komt; zie [Wat hoort in `bron`](#wat-hoort-in-bron). |
| `gecontroleerd` | datum | De dag waarop je de regel tegen de bron hebt nagegaan, **zonder aanhalingstekens**: `2026-10-08`. |

Daarnaast per soort:

| Soort | Veld | Type | Betekenis |
|---|---|---|---|
| `sentinel` | `waarden` | lijst van gehele getallen | Celwaarden die een onderdrukte cel zijn, bijv. `[-1]`. |
| | `betekenis` | tekst | Wat zo'n cel is, zoals de tool-output en snippets het zeggen. |
| | `uitgezonderd_als_kolom_bevat` | lijst van teksten | Een kolom waarvan de naam een van deze delen bevat, blijft ongemaskeerd (daar kan −1 een echte waarde zijn), een lege CBS-cel telt er niet als onderdrukt, en `query_data` en `compute_kpi` weigeren er een som over. In hoofdletters. |
| `opleidingsvorm` | `datasets` | lijst van dataset-ID's | De bestanden waarvan de DUO-beschrijving de codes noemt. |
| | `codes` | tabel `CODE = "woord"` | Bijv. `{ VT = "voltijd", DT = "deeltijd", DU = "duaal" }`. Losse woorden, geen leestekens. |
| `kolomcorrectie` | `datasets` | lijst van dataset-ID's | De bestanden waarin de kolom deze betekenis heeft. |
| | `kolom` | tekst | De kolomnaam precies zoals in het bestand, bijv. `"TOTAAL MBO"`. |
| | `definitie` | tekst | De definitie die het model krijgt, in plaats van die uit `onderwijsbronnen`. |
| `herkomst_is_vestiging` | `datasets` | lijst van dataset-ID's | Bestanden waarvan de plaatskolommen de vestiging zijn. |
| | `melding` | tekst | Wat de catalogus als `niet_geschikt_voor` toont. |
| | `voorbeeldvragen` | tabel, optioneel | `"vraag uit de catalogus" = "herschreven vraag"`. |
| `telregel` | `datasets` | lijst van dataset-ID's | De bestanden waarvoor de regel geldt; een bestand staat in hoogstens één telregel. Een CBS-tabel in de spelling van de catalogus, bijv. `"71291ned"` of `"85368NED"`. |
| | `kolommen` | lijst van teksten | De kolommen die de regel noemt, precies zoals in het bestand; bij een CBS-tabel de sleutel van een meetwaarde of dimensie, bijv. `"AantalVsvErsOnderzoekspopulatie_2"`. De contracttest zoekt ze in de catalogus. |
| | `regel` | tekst | De regel zoals hij in het Telling-blok staat, in één zin, met de naam van het bestand. |
| `jaarkolom` | `datasets` | lijst van dataset-ID's | De bestanden met het jaar in de kolomnaam. |
| | `kolommen` | lijst van teksten | Kolompatronen met precies één `<j>` voor het jaar, bijv. `"DIPMAN<j>"`; de contracttest zoekt passende kolommen in de catalogus. |
| | `betekenis` | tekst | Wat kolom j is (bijv. diplomajaar j met peildatum 1 oktober j), in één zin, met een voorbeeld. Alleen wat de bron definieert: geen omrekening naar een studiejaar die de bron niet geeft. |
| | `gebruikerszin` | tekst | De zin die de gebruiker in het Telling-blok ziet, één per jaar van de geladen kolommen. `<j>` wordt het jaar van de kolom (2025); de zin noemt `<j>`, en een andere plaatshouder weigert het laden. Geen aanwijzing aan het model: die staat in `betekenis`. |
| | `peilmoment` | tekst, optioneel | Wat de bronregel noemt in plaats van de bestandsversie, met `<j>` het nieuwste geladen kolomjaar, bijv. `"peildatum 1 oktober <j>"`. Dezelfde controle als `gebruikerszin`: `<j>` verplicht, geen andere plaatshouder. Zonder dit veld, of zonder geladen kolom die op een patroon past, noemt de bronregel de versie van het bestand. |

Alle teksten behalve `bron` staan op één regel tussen `"…"`: wat je ziet is wat het model krijgt. Het
laden weigert daarin een regeleinde (ook `\n` of `"""…"""`), een tab en onzichtbare tekens. `betekenis`
komt namelijk ook in de Python-code van een snippet en in de CSV-export, waar een tweede regel code of een
formule zou worden. Een `bron` mag over meer regels lopen, tussen `"""…"""`. Commentaar begint met `#`.

## Een regel toevoegen

1. Maak een branch en open `data/domeinregels.toml`.
2. Voeg een blok toe, of kopieer een bestaand blok van dezelfde soort en pas het aan:

    ```toml
    [[kolomcorrectie]]
    id = "mbo-instroom-kolomnaam"
    datasets = ["instromende-mbo-studenten"]
    kolom = "KOLOMNAAM ZOALS IN HET BESTAND"
    definitie = "Wat de kolom in deze bestanden betekent, in één regel voor het model."
    bron = """
    DUO, Uitleg kolomnamen bij instromende studenten mbo: "…letterlijke passage…".
    Nagegaan in het bestand van 2025: …
    """
    gecontroleerd = 2026-10-14
    ```

3. Draai de tests, of laat CI ze draaien:

    ```bash
    uv run pytest tests/test_domeinregels.py tests/test_duo_correcties.py tests/test_mcp_server.py tests/retrieval_baseline -q
    ```

4. Een nieuwe of gewijzigde `[[kolomcorrectie]]` of `[[herkomst_is_vestiging]]` verandert de catalogus
   waartegen de retrieval-baseline is gemeten. Dan faalt `test_catalogus_is_de_gemeten_snapshot` tot je
   opnieuw meet (zonder netwerk of LLM):

    ```bash
    uv run python scripts/meet_retrieval.py --schrijf-baseline
    ```

    Controleer daarna de labels in `tests/retrieval_baseline/vragenset.json` en zet het bijgewerkte
    `tests/retrieval_baseline/baseline.json` in dezelfde MR. Weigert het script omdat een kritieke vraag nu
    faalt, dan verandert de regel de zoekresultaten: zie de release-eis in `tests/retrieval_baseline/README.md`.
    `[sentinel]`, `[opleidingsvorm]`, `[[telregel]]`, `[[jaarkolom]]` en een wijziging alleen in `bron` of `gecontroleerd` raken de catalogus
    niet.

5. Open een MR. Na de merge staat de regel op test met de gewone deploy van `main`; playground krijgt
   hem met de volgende promotie (`docs/promoten.md` in de repository). Het bestand zit in de image:
   er is geen manier om het in een draaiende omgeving te wijzigen.

Een nieuwe **soort** regel (bijvoorbeeld hernoemde onderdelen of naamconventies) kan niet alleen in het
bestand: die heeft ook code nodig die de regel afdwingt, en tests. Maak daarvoor een issue.

## Wat hoort in `bron`

Genoeg om de regel na te gaan zonder jou te vragen:

- de **letterlijke passage** uit de DUO-beschrijving of -documentatie, tussen aanhalingstekens, met het
  dataset-ID waar ze staat;
- of een **URL** naar de documentatie (duo.nl, onderwijsdata.duo.nl);
- of een **controle in de data**: welk bestand, wat je hebt geteld of vergeleken, en in welk jaar;
- en het **issuenummer** als een fout antwoord tot de regel leidde.

"Bekend", "zie code" of alleen een issuenummer is te weinig. Pas `gecontroleerd` aan als je de regel
opnieuw nagaat, ook als de tekst niet verandert.

## Welke tests meedraaien

`tests/test_domeinregels.py` leest het echte bestand en draait voor **elke regel** twee tests:

- **contract**: wat de regel noemt bestaat in de catalogus van `onderwijsbronnen`, binnen mbo/hbo/wo.
  Een kolomcorrectie: elke dataset staat erin en de kolom staat in `_kolommen` van die dataset. Hernoemt
  DUO een kolom, dan faalt deze test, in plaats van dat de correctie stil wegvalt. Herkomst: elke te
  herschrijven vraag stelt de catalogus nog. Opleidingsvorm: de DUO-beschrijving noemt OPLEIDINGSVORM en
  elke code met zijn woord ("VT voltijd"). Telregel: elke dataset staat erin, elke kolom uit `kolommen` staat
  in `_kolommen` van die dataset en de regel noemt hem; bij een gearchiveerde CBS-tabel noemt de regel ook haar laatste
  periode. Jaarkolom: elk patroon past op kolommen van de dataset en de
  DUO-beschrijving noemt "peildatum 1 oktober". Sentinel: een DUO-beschrijving zegt dat cellen "vervangen
  door ‘-1’" zijn. Daarnaast ligt `gecontroleerd` niet in de toekomst.
- **effect**: de regel is zichtbaar in de tools: in `column_definitions` en `dataset_details`
  (kolomcorrectie), `dataset_details` en `search_catalog` (herkomst), de kolomdefinitie en de
  grafieklabels (opleidingsvorm), `mask_sentinels` en de -1-melding (sentinel), `telregels` in
  `dataset_details` (telregel), `jaarkolommen` in `dataset_details`, de jaarnoot met de ingevulde `gebruikerszin` en het ingevulde
  `peilmoment` van de bronregel (jaarkolom).

Daarnaast controleert het laden zelf het schema; zie hieronder. `test_duo_correcties.py` loopt ook over
de kolomcorrecties; `test_duo_kolomdefinities.py` en `test_sentinel_masking.py` testen het gedrag van de
huidige regels.

CI draait de hele map `tests/`. Drie onderdelen daarvan raken een regel zonder hem bij naam te noemen:

- `tests/retrieval_baseline`: de catalogusdigest omvat de kolomcorrecties en de herkomstregels; zie stap 4
  van [Een regel toevoegen](#een-regel-toevoegen).
- `tests/test_catalog_gouden_set.py`: `search_catalog` zoekt ook in de voorbeeldvragen, dus een
  herschreven vraag kan de volgorde van de treffers verschuiven.
- `tests/test_mcp_server.py`: elke regel staat in de MCP-prompt `bronregels`, of met een reden in
  `BRONREGELS_UITGEZONDERD` (`mcp_server.py`). Een kolomcorrectie, herkomstregel, telregel of jaarkolom voor
  een bestand dat de MCP-datatools laden, komt er vanzelf in; een regel voor een ander bestand heeft die
  uitzondering nodig, anders faalt de test.

De tests tonen dat een regel toepasbaar is, niet dat hij klopt. Dat laatste is de bron en de review
van de MR.

## Als het bestand niet klopt

Het laden faalt dan, met een melding die de regel noemt:

```text
domeinregels.toml: regel 'p04-diplomajaar' (kolomcorrectie): 'bron' ontbreekt
domeinregels.toml: regel 'p04-diplomajaar' (kolomcorrectie): onbekende sleutel 'kollom' (typefout?); toegestaan: …
domeinregels.toml: regel 'p04-diplomajaar' (kolomcorrectie): 'gecontroleerd' moet een datum zijn zonder aanhalingstekens (2026-10-08), niet tekst
domeinregels.toml: regel 'duo-onderdrukte-cel' (sentinel): 'betekenis' moet op één regel staan, zonder regeleinde of onzichtbaar teken (U+000A)
domeinregels.toml: onbekende regelsoort 'kolomcorectie'; bekend: 'sentinel', 'opleidingsvorm', 'kolomcorrectie', 'herkomst_is_vestiging'
```

Geweigerd worden: een ontbrekend of leeg veld (`bron` en `id` inbegrepen), een dubbel `id`, een
onbekende sleutel, een verkeerd type, een lege lijst of tabel, een regeleinde, tab of onzichtbaar teken
in een andere tekst dan `bron`, een onbekende regelsoort, een ontbrekende `[sentinel]` of
`[opleidingsvorm]`, twee correcties op dezelfde kolom van een dataset en een dataset in twee
herkomstregels. Er is geen terugval op lege regels of standaardwaarden: de tests falen in CI, en
een image met zo'n bestand start niet.

## CBS: vaste standaardselectie (extranei)

Eén regel over CBS-data staat niet in `domeinregels.toml` maar in code,
[`tools/cbs_standaard.py`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tools/cbs_standaard.py):
een soort regel met maar één geval, en hij werkt op de selectie van het model, niet op een DUO-bestand.

In veertien mbo-tabellen van CBS heeft de dimensie `Leerweg` twee totalen: `A025290` "Totaal mbo (incl.
extranei)" en `A041867` "Totaal mbo (excl. extranei)". Het model koos daar per run een ander totaal, dus
dezelfde vraag gaf een ander getal (op 85569NED 157.450 of 155.270 mbo-instromers). Nu kiest de code:

| Tabellen | Dimensie | Standaard | Alleen als de gebruiker erom vraagt |
|---|---|---|---|
| 83850NED, 83851NED, 83852NED, 83895NED, 83896NED, 83897NED, 85352NED, 85353NED, 85354NED, 85355NED, 85356NED, 85357NED, 85569NED, 85574NED | `Leerweg` | `A025290` Totaal mbo (incl. extranei) | `A041867` Totaal mbo (excl. extranei) |

- Pint het model `Leerweg` op `A041867`, dan laadt `get_cbs_data` `A025290`. Het toolresultaat zegt dat in
  `standaardselectie`, en het recept, de snippet en de Uitgangspunt-regel tonen de telling die geladen is.
- De smallere telling blijft staan als een vraag in het gesprek extranei uitsluit: "zonder extranei",
  "excl. extranei", "exclusief extranei", "geen extranei", "extranei niet …", "bol en bbl". Een uitsluiting
  in een eerdere vraag geldt ook voor de vervolgvragen.
- Waar de code de smallere telling verving, laadt `get_cbs_data` hem in dezelfde CBS-aanroep mee (één aanroep met
  beide codes) en bewaart hem onder een eigen `data_key` in `alternatieve_telling`. De standaardtelling blijft
  het antwoord; het model noemt de telling zonder extranei alleen als de gebruiker erom vraagt, en dan gegrond met
  die `data_key`. Past de aanroep met twee totalen niet in een pagina, of weigert de bron hem, dan laadt
  `get_cbs_data` de standaard alleen en is er geen `alternatieve_telling`. Heeft het model de standaard zelf gekozen,
  dan is er niets vervangen en dus geen alternatief.
- Uitsplitsen (`*`), bol, bbl, extranei of meer codes tegelijk blijven zoals het model ze koos.
- Buiten de chat (MCP, evals) is er geen gesprek: daar geldt de code die de aanroeper koos.
- Andere tabellen kennen hooguit één van beide totalen (85701NED alleen excl., 85702NED alleen incl.), vaak in
  een andere dimensie, en hebben dus niets te kiezen. De lijst is op 21-10-2026 nagegaan tegen alle
  opvraagbare CBS-tabellen van de catalogus; `tests/test_cbs_standaard.py` controleert dat elke tabel uit de
  code hier staat.

## CBS: vmbo → mbo, één vaste bron

Dezelfde vraag "hoeveel leerlingen stromen van het vmbo door naar het mbo?" kreeg in verschillende runs een andere
bron: CBS 85569NED (83.020 in 2025/26) of DUO "Instromende mbo-studenten" (96.629 in 2025). Beide getallen klopten;
ze tellen iets anders. Nu kiest de code de bron: de vaste maat `doorstroom_vmbo_mbo` in
[`tools/maten.py`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tools/maten.py). Elk antwoord dat op die
maat rust, eindigt met een regel uit code, "**Bron en definitie:** …", die de gekozen bron en het alternatief elk met
hun definitie noemt (`agent/bronkeuze.py`).

**De beslissing is nog open.** Gebouwd is optie A (vaste bron CBS) met optie B (het alternatief als tekstregel), de
aanbeveling. Kiest de gebruiker anders, dan verandert alleen het recept `DOORSTROOM_VMBO_MBO`.

**Gekozen: CBS 85569NED**, per schooljaar, landelijk:

| Dimensie | Code |
|---|---|
| `MaatschappelijkePositie1JaarEerder` | `A041923` Vmbo-b/k 3-4 totaal + `A041922` Vmbo-g/t 3-4, opgeteld in code |
| `Leerweg` | de standaard van de tabel (hierboven): `A025290` incl. extranei, `A041867` als het gesprek extranei uitsluit |
| `Geslacht`, `Niveau`, `Sectorkamer`, `Persoonskenmerken` | het totaal (`T001038`, `T001336`, `T001637`, `T001638`) |

Waarom deze: de vraag gaat over leerlingen die doorstromen, de tabel heeft een gelijke reeks vanaf 2018/19 en de
eerdere rondes gebruikten haar. CBS telt mbo-instromers die een jaar eerder in vmbo-leerjaar 3-4 zaten, met of zonder
diploma. Beide codes zijn losse delen van het totaal instromers; het totaal `T001357` telt niet mee. CBS rondt af op
tientallen, dus de som van de twee kan tot 10 afwijken van een exacte telling. Ontbreekt een van de codes in een jaar,
dan krijgt dat jaar geen som.

**Alternatief: DUO `instromende-mbo-studenten`**, alleen als de gebruiker erom vraagt (via `get_duo_data`, met de
gewone gronding). Het recept nagerekend (22-10-2026, 96.629 voor 2025):

- het bestand "met soorten instroom";
- rijen met `VOOROPLEIDING VO` die "vmbo" bevat en niet "ongediplomeerd" (de gemengde leerweg telt mee);
- `INSTROOM MBO` = J en `AANTAL` > 0: de cellen met -1 (1 tot en met 4, onderdrukt) vallen weg;
- per `INSTROOM VO`: direct (diploma het jaar ervoor) en indirect (eerder diploma of een andere route), samen.

Het DUO-getal is een ondergrens: ongeveer 3.700 vmbo-cellen staan op -1. Het telt instromers met een vmbo-diploma;
CBS telt wie een jaar eerder in vmbo-leerjaar 3-4 zat. Daarom ligt het DUO-getal hoger (ongeveer 16%). Niet
nagegaan: de vergelijking met het getal op de DUO-website en andere jaren dan 2025.

`tests/test_doorstroom_vmbo_mbo.py` toetst de maat, de regel en deze sectie; `tests/test_maten_ijk.py` de live
waarden (83.020 incl. en 82.780 excl. extranei voor 2025/26).

## CBS: mbo-studenten landelijk, één vaste bron

"Hoeveel mbo-studenten waren er in 2024/25?" kreeg in één sessie (functionele test van 29-10-2026) twee getallen:
DUO 474.963 (de som van het bestand per sectorkamer, leerweg, niveau en woonprovincie) en CBS 475.460 (85354NED, incl.
extranei); een derde stap gaf hetzelfde CBS-getal uit 85353NED. Alle klopten bij hun eigen definitie, maar de bron koos
het model. Nu kiest de code: de vaste maat `mbo_studenten_landelijk` in
[`tools/maten.py`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tools/maten.py), met dezelfde regel
"**Bron en definitie:** …" onder het antwoord als bij vmbo → mbo (`agent/bronkeuze.py`).

**Gekozen: CBS 85354NED** ("Mbo; studenten naar niveau, leerweg, herkomst"), per studiejaar, landelijk:

| Dimensie | Code |
|---|---|
| `Leerweg` | vorm `alle`: de standaard van de tabel (hierboven), `A025290` incl. extranei of `A041867` als het gesprek extranei uitsluit; `bol`: `A041868`; `bbl`: `A025293` |
| `Geslacht`, `Niveau`, `Herkomstland`, `GeboortelandOuders` | het totaal (`T001038`, `T001336`, `T001040`, `T001638`) |

Waarom deze: de eerdere stappen gebruikten haar al, ze heeft een reeks vanaf 2011/12 en elke andere dimensie heeft
een totaal. 85353NED geeft hetzelfde totaal met regio en studierichting erbij; één vaste tabel betekent één tabellabel
in de bronregel. CBS rondt af op tientallen. Een instelling erbij is een fout die naar `mbo_studenten_instelling`
wijst; een uitsplitsing naar geslacht, niveau of herkomst is geen maat maar `get_cbs_data`.

**Alternatief: DUO `mbo-studenten-per-instelling`**, het bestand per instelling en leerweg, alleen als de gebruiker
erom vraagt. Het telt hoofdinschrijvingen op 1 oktober per instelling (bol, bbl en examendeelnemers); aantallen van 1
tot en met 4 staan op -1 en tellen niet mee, dus de som is een ondergrens. Het landelijke DUO-totaal hangt daardoor af
van het bestand (nagerekend op 29-10-2026, peildatum 1 oktober 2024):

| DUO-bestand | Som | Cellen op -1 |
|---|---|---|
| `mbo-studenten-per-instelling`, per instelling en leerweg | 476.079 | 4 |
| `mbo-studenten-per-instelling`, per instelling en sectorkamer | 476.063 | 10 |
| `mbo-studenten-per-sectorkamer-en-leerweg`, per sectorkamer, leerweg, niveau en woonprovincie | 474.963 | 574 |

Het alternatief is het eerste bestand: het onderdrukt de minste cellen en is het bestand van
`mbo_studenten_instelling`. Niet nagegaan: waar het verschil van ongeveer 600 tussen dat DUO-totaal en CBS vandaan komt.

`tests/test_mbo_studenten_landelijk.py` toetst de maat, de regel en deze sectie; `tests/test_maten_ijk.py` de live
waarden (475.460 incl. en 465.820 excl. extranei voor 2024/25).

## Andere definities per vaste maat

Bij een vaste maat (`get_maat`) rekent code het getal ook uit onder de gangbare andere definities en zet het in één
regel onder het antwoord, "**Andere definities:** …". Beide getallen kloppen bij hun eigen definitie; de regel
maakt de keuze zichtbaar in plaats van één getal met schijnzekerheid. De lijst staat in
[`tools/andere_definities.py`](https://github.com/cedanl/onderwijsdata-chat/blob/main/tools/andere_definities.py), per
maat hooguit drie, elk met een uitleg van één regel en een recept (de get_maat-argumenten die anders zijn):

| Maat | Andere definities | Recept |
|---|---|---|
| `ingeschreven_personen_ho` | inschrijvingen; alleen voltijd | `maat=inschrijvingen_ho`; `vorm=voltijd` |
| `inschrijvingen_ho` | personen; alleen voltijd | `maat=ingeschreven_personen_ho`; `vorm=voltijd` |
| `eerstejaars_ho` | alleen voltijd | `vorm=voltijd` |
| `deelnemers_ho_landelijk` | alleen voltijd | `vorm=voltijd` |
| `mbo_studenten_instelling` | zonder extranei (zonder de kolom `EX`) | `vorm=zonder_extranei` |
| `mbo_studenten_landelijk` | zonder extranei, of met extranei als het gesprek extranei uitsluit | `vorm=zonder_extranei` (`A041867`) of `vorm=met_extranei` (`A025290`) |
| `doorstroom_vmbo_mbo` | zonder extranei, of met extranei als het gesprek extranei uitsluit | idem, op `Leerweg` |

- Code rekent elk alternatief op dezelfde afbakening (instelling of sector) en voor het schooljaar van het hoofdgetal:
  het laatste jaar met een waarde. Een vorm-alternatief geldt alleen bij vorm `alle`; personen ↔ inschrijvingen houdt
  de vorm van het antwoord. Een alternatief dat gelijk is aan het recept van het antwoord valt weg.
- Wijkt een alternatief meer dan 1% af (`DREMPEL_PCT`), dan noemt de regel de getallen met het verschil in procenten:
  "in 2024/25 telt dit antwoord 475.460; zonder extranei 465.820 (-2,0%)". Anders de vaste zin "andere definities
  geven hetzelfde beeld", zonder getallen.
- `met_extranei` en `zonder_extranei` zijn interne vormen: het schema van `get_maat` noemt ze niet en het model krijgt
  een melding als het ze toch kiest. De telling in het antwoord volgt de standaard van de tabel en het gesprek.
- De regel staat er alleen als het antwoord het get_maat-totaal is: elke datastap van de beurt is een `get_maat` op
  één maat, dezelfde voorwaarde als het label "Vaste maat" (`agent/vaste_maat.py`). Zet het model naast `get_maat` een
  andere datastap, zoals `query_data` met alleen de masters, dan valt de regel weg: het getal dat de regel "telt dit
  antwoord" noemt, is dan het totaal en niet het getal van het antwoord.
- Geen alternatief bij geslacht per opleiding, en geen bij vrije `query_data`- of `run_analysis`-antwoorden.
- De tabel van een alternatief heeft onder het antwoord (met "Geavanceerd") haar eigen "Download data als CSV", met de
  andere definitie en dezelfde kop als elke CSV. Code legt er een recept van deze gebruiker voor vast, als controle
  gemarkeerd: de CSV werkt meteen, na heropenen en na een herstart, maar het is geen data van het gesprek. Een ander
  account krijgt op dezelfde key een 404.

`tests/test_andere_definities.py` faalt als een maat geen alternatief heeft, of een alternatief geen recept dat
`get_maat` kan plannen.

## Bronparen

Voor een deel van de maten tellen DUO en CBS hetzelfde, met een andere definitie of peildatum. Welke DUO-maat bij
welke CBS-maat hoort, is een gecureerde tabel: [`data/bronparen.toml`](https://github.com/cedanl/onderwijsdata-chat/blob/main/data/bronparen.toml)
. Het model koppelt nooit zelf, en geen toolargument kiest een paar: alleen de maat en het niveau van het
get_maat-resultaat tellen (`tools/bronparen.paar_voor`).

Per paar:

| Veld | Wat |
|---|---|
| `id`, `maat`, `niveau` | het paar haakt op een vaste maat op een niveau; nu alleen `landelijk` |
| `drempel_pct` | boven dit verschil (in % van het CBS-getal) zonder bekende reden: "verschil, reden niet vastgesteld" |
| `issue`, `vastgesteld` | waar en wanneer het paar is vastgesteld; zonder beide laadt het bestand niet |
| `waarneming` | de waarneming waaruit het paar kwam |
| `[paar.cbs]` | tabel en vaste codes |
| `[paar.duo]` | dataset, bestand (woorden in de titel), periodekolom, telkolommen en afbakening |
| `[[paar.reden]]` | per bekende reden de tekst en de bron; een reden zonder bron laadt niet |
| `[[paar.variant]]` | optioneel: een andere afbakening van het hoofdgetal, met de CBS-`codes` die anders zijn, de DUO-`kolommen` en de `afbakening` die daarbij horen |

Het enige paar nu is **mbo-studenten landelijk** (vastgesteld 25-11-2026): CBS 85354NED (incl. extranei, de
standaard van de tabel) tegenover DUO "Mbo-studenten per instelling", het bestand per instelling en leerweg van
`mbo_studenten_instelling`, opgeteld over alle instellingen. Dat bestand onderdrukt de minste cellen (zie de tabel
hierboven: 476.079 voor 2024, vier cellen op -1); het getal van de waarneming, 474.963, kwam uit het bestand per
sectorkamer. Bekende redenen: DUO laat aantallen van 1 tot en met 4 weg (een ondergrens) en CBS rondt af op tientallen.

Onder het antwoord: "**Ter controle:** DUO 'Mbo-studenten per instelling' telt in 2024/25 476.079 (…): 619 meer dan CBS
85354NED (475.460), +0,1%. Bekende redenen voor een verschil: …".

**De leerwegafbakening volgt het hoofdgetal.** Vraagt iemand naar "bol en bbl", dan laadt `get_maat` de standaard van
het gesprek: CBS Totaal mbo (excl. extranei), code A041867 (zie "CBS: vaste standaardselectie (extranei)"). De
kruiscontrole leest de geladen codes uit het resultaat (`recept.selectie`) en kiest de variant van het paar met
dezelfde afbakening: DUO telt dan BBL, BOLDT en BOLVT, zonder de examendeelnemers (EX). Voor 2024/25 is dat 466.168
tegen 465.820 (+0,07%); met EX tegen A041867 was het verschil 2,2%, en dat waren alleen de extranei. De regel noemt
de gekozen afbakening ("bol en bbl zonder examendeelnemers (extranei) …, zoals CBS Totaal mbo (excl. extranei)"). De
gewone vraag houdt A025290 en de DUO-som met EX (476.079 tegen 475.460, +0,13%). Laadt `get_maat` een code waarvoor
het paar geen variant heeft, dan vervalt de kruiscontrole: twee afbakeningen naast elkaar zijn geen controle. De
redenen gelden voor beide varianten: de DUO-ondergrens en de afronding van CBS. Het DUO-getal komt uit een eigen stap van code
(laden met `get_duo_data`, selecteren met `query_data`), met een citatie naar DUO en de dataset in de Bronnen. De regel
staat ook in het bewijs van de beurt, in de export van het gesprek en in het definitieblok van het rapport.

**Wat de kruiscontrole niet zegt.** Niet welk getal klopt: beide kloppen bij hun eigen definitie. Niet hoeveel elke
reden verklaart: de redenen zijn bekend, hun grootte bij dit paar niet (het verschil van ongeveer 600 is nog niet
verklaard, zie hierboven). Binnen de drempel betekent niet dat het verschil toeval is, en "reden niet vastgesteld" niet
dat er een fout is.

**Een paar toevoegen.** Alleen na een besluit van de gebruiker, met een bron per reden:

1. Zet een `[[paar]]` in `data/bronparen.toml` met een vaste maat uit `tools/maten.py`, het niveau, de drempel, het
   issue en de datum van vaststelling, en per kant de dataset en codes of kolommen.
2. Noem elke bekende reden met haar bron (de passage of het bestand waaruit ze volgt). Zonder bekende reden mag een paar
   ook: dan zegt de regel boven de drempel "verschil, reden niet vastgesteld".
3. Draai `tests/test_kruiscontrole.py`; een ongeldig paar laadt niet (`BronpaarFout`) en de test noemt het veld.
