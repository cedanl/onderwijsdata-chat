# Foutmeldingen buiten SDP

Een verkenning: hoe een installatie van de app buiten SDP (een instelling die de app zelf draait, een laptop, een
eigen cluster) fouten kan melden aan de GlitchTip van CEDA, wat daarbij meegaat en wat nooit, en welke tags elke
installatie zet. De pagina beschrijft de app zoals hij nu is (`core/foutmelding.py`); wat daarvoor nog code vraagt,
staat onder [Vervolg](#vervolg). Op SDP zelf: zie "Foutmeldingen naar GlitchTip" in `docs/operatie.md` in de
repository. De volledige lijst van wat een melding bevat, staat in `docs/privacy.md` ("Het logboek") in de repository.

## In het kort

| Vraag | Antwoord |
| --- | --- |
| Wat stuurt de installatie? | Alleen uitzonderingen en `logger.error`-regels uit de eigen code, opnieuw opgebouwd uit een vaste lijst velden |
| Netwerk | Alleen uitgaand HTTPS naar de GlitchTip-host; geen inkomend verkeer |
| Aan | Met `GLITCHTIP_DSN` en een `APP_ENV` anders dan `local` |
| Uit | Standaard: zonder `GLITCHTIP_DSN`, of met `APP_ENV=local`, start er niets en gaat er niets weg |
| GlitchTip onbereikbaar | De app werkt gewoon; meldingen gaan verloren, het stoppen wacht hooguit `_STOPTIJD` (1 s) |
| Vraagtekst | Gaat nu niet mee, ook niet gemaskeerd (zie [Vervolg](#vervolg)) |

## Netwerk

De SDK (`sentry-sdk`) stuurt elke melding met een HTTPS-verzoek naar de host in de DSN. Een installatie buiten SDP
heeft daarvoor alleen **uitgaand** verkeer naar die host nodig, op poort 443; GlitchTip maakt zelf nooit verbinding
met de installatie, dus er hoeft geen poort open en er is geen inkomend verkeer.

Is de host onbereikbaar (geen egress, een firewall, GlitchTip ligt plat), dan gaan de meldingen verloren. De app
merkt er niets van: elke stap van het melden vangt zijn eigen fouten af, en bij het stoppen wacht de SDK hooguit
`_STOPTIJD` seconden (nu 1) op wat nog in de wachtrij staat. Een verzoek of chatbeurt wacht nooit op GlitchTip.

## De DSN

| Punt | Afspraak |
| --- | --- |
| Variabele | `GLITCHTIP_DSN`, gelezen bij de start van de app; een wijziging vraagt een herstart |
| Geheim | Ja. De DSN is de sleutel waarmee iedereen meldingen in het project kan zetten: in een secret of een omgevingsvariabele van de installatie, nooit in git, een image of een log (de app logt hem niet) |
| Project | Eén GlitchTip-project per installatie. Een gedeeld project kan, maar de installaties zijn dan alleen uit elkaar te houden met `environment` en `release` (zie [Tags per installatie](#tags-per-installatie)); een eigen project houdt ook de quota, meldingen en rechten apart |
| Uitgeven | CEDA (de beheerder van de GlitchTip) maakt het project aan en geeft de DSN aan de beheerder van de installatie, buiten een LLM-sessie en buiten de forge |
| Intrekken | CEDA trekt de sleutel van het project in GlitchTip in (of verwijdert het project). Meldingen met die DSN worden dan geweigerd; de installatie werkt gewoon door |

## Aan of uit per installatie

`start_foutmelding` zet het melden alleen aan als er een DSN is en `APP_ENV` niet `local` is. Anders importeert de app
de SDK niet eens, en bepaalt ze de omgeving niet.

| `GLITCHTIP_DSN` | `APP_ENV` | Melden |
| --- | --- | --- |
| niet gezet, leeg of alleen spaties | elke | uit |
| gezet | `local` | uit |
| gezet | een andere waarde uit `Config.OMGEVINGEN` | aan |
| gezet, maar ongeldig (of `sentry-sdk` ontbreekt) | elke behalve `local` | uit, met een waarschuwing in het log die de DSN niet noemt |

Uitzetten: haal `GLITCHTIP_DSN` weg (of maak hem leeg) en herstart de app. Tracing (`GLITCHTIP_TRACES_SAMPLE_RATE`,
standaard 0) staat los daarvan en werkt alleen als het melden aanstaat; buiten SDP is het advies hem op 0 te laten.

## Wat meegaat en wat nooit

Het uitgangspunt is besluit G1 van 14 december 2026: een melding helpt de fout te vinden, maar draagt geen gegevens
van de gebruiker of de data. De app bouwt elke melding opnieuw op uit een vaste lijst velden (`_alleen_toegestaan`, de
`before_send` van de SDK); wat niet in de lijst staat, of niet in de vaste vorm past, valt weg. Gaat er in die filter
iets mis, dan gaat de melding niet weg: bij twijfel niets.

| Gaat mee (nu) | Gaat nooit mee |
| --- | --- |
| Het type van de uitzondering en de keten van typen | De fouttekst (`value`) |
| De plaatsen in de code: module, functie, regel, een pad vanaf de map van de app | Een volledig pad, een thuismap of gebruikersnaam |
| Van een `logger.error`-regel uit de eigen code: het sjabloon (`"Tool %s faalde: %s"`) | De ingevulde waarden van een logregel, en de tekst van een regel uit een pakket |
| De naam van de data-tool (`query_data`) | Toolargumenten: SQL, een data-key, een celwaarde of rijen |
| Route-sjabloon, methode en status | De URL met waarden, query, body, cookies of headers |
| Model, duur, latentie en tokens in klassen | Exacte groottes en duur |
| `release`, `environment`, commit, installatiewijze, Python, OS, bibliotheekversies, CPU en geheugen in klassen, een run-id per proces | Omgevingsvariabelen, de servernaam |
| | De vraag of het antwoord, een gesprek, de prompt |
| | Gebruikers-ID, accountnaam, e-mail, IP-adres |
| | Breadcrumbs, lokale variabelen, broncode, en tags, contexts of extra's die niet uit de lijst komen |

**Wat G1 verder toestaat, en wat de app nu doet.** G1 laat twee dingen toe die de app nu **niet** meestuurt:

| G1 staat toe | Voorwaarde | Nu |
| --- | --- | --- |
| De vraagtekst, gemaskeerd | Alleen via een strikt naamfilter: bekende namen (tools, datasets, instellingen uit de catalogus) blijven staan, al het andere wordt vervangen; bij twijfel gaat er niets mee | Gaat niet mee, ook niet gemaskeerd |
| Een tool-skelet | Toolnamen, veldnamen en het fouttype, nooit waarden | Alleen de toolnaam en het fouttype; geen veldnamen |

Gebruikers-ID, IP-adres, SQL en rijen blijven ook onder G1 altijd weg. De tests in
`tests/test_foutmelding_buiten_sdp.py` pinnen deze stand: kanaries voor vraagtekst, e-mail, IP-adres, gebruikers-ID,
SQL, celwaarde en een pad met een gebruikersnaam komen niet in de envelop van een uitzondering, een logregel of een
toolfout, en een melding van een toolfout noemt de tool maar geen veldnamen.

## Logs of alleen uitzonderingen

**Besluit: alleen uitzonderingen en `logger.error`-regels uit de eigen code, met alleen het sjabloon.** Geen
info- of warning-regels, geen logbestanden, geen Sentry Logs en geen breadcrumbs.

Reden: een info- of warning-regel kan vrije tekst dragen (een vraag, een pad, een antwoord van een bron), en het
sjabloon alleen zegt bij die regels weinig. Een ERROR-regel is zeldzaam en wijst op een fout die gezocht moet worden;
het sjabloon plus de codeplaats is dan genoeg om haar te vinden. Logbestanden blijven bij de installatie zelf. Zo
staat het nu al ingesteld (`LoggingIntegration(level=None, event_level=logging.ERROR, breadcrumb_level=None)`); een
installatie buiten SDP krijgt dus geen andere instelling.

## Tags per installatie

| Veld | Waarde | Waar het vandaan komt |
| --- | --- | --- |
| `release` | `onderwijsdata-chat@` plus `app_versie(APP_VERSION)`; de versie na de `@` is gelijk aan `/version` | `APP_VERSION` als die gezet is; anders `<versie uit pyproject.toml>+dev.<korte commit>`, of `+dev` zonder git |
| `environment` | `APP_ENV` | een van `Config.OMGEVINGEN`: `development`, `test`, `playground`, `production`, `staging-otc`, `production-otc` (`local` meldt niet) |
| tag `installatie` | `kubernetes`, `docker`, `podman` of `geen-container` | bepaald uit de omgeving (`KUBERNETES_SERVICE_HOST`, `/.dockerenv`, `/run/.containerenv`); alleen of ze bestaan, nooit hun waarde |
| tag `commit` | de volledige commit | `GIT_COMMIT` uit de image-build, alleen als het een commit-hash is |

**Een installatie buiten SDP zet:** `APP_VERSION` op de versie die ze draait (de tag van de release, zoals het
Helm-chart doet), `APP_ENV` op een waarde uit de lijst die haar soort aangeeft (de OTC-omgevingen gebruiken
`staging-otc` en `production-otc`), en `GIT_COMMIT` als het image die meegeeft. Ontbreekt `APP_VERSION`, dan meldt ze
het ontwikkellabel (`onderwijsdata-chat@2.8.0+dev.5e29298b`): dat is nooit gelijk aan een release, dus zo'n melding
valt in GlitchTip direct op als "geen release".

**Naamgeving van releases: `<product>@<versie>`.** GlitchTip toont op de pagina Releases alleen de tekst van de
release. Daarom begint die met de naam van het product (`onderwijsdata-chat@3.1.0`), zodat versies van verschillende
producten in dezelfde GlitchTip niet door elkaar lopen. Andere producten van CEDA die aan GlitchTip melden volgen
dezelfde vorm. Oudere meldingen zonder productnaam (`3.0.0+dev.a35dd86f`) blijven als losse releases staan.

**Een installatie-naam.** Met één project per installatie is er geen naam nodig: het project is de installatie. Bij
een gedeeld project houden `environment` en `release` twee installaties met dezelfde omgeving en versie niet uit
elkaar, en `installatie` zegt alleen hoe de app draait, niet waar. Daarvoor is een eigen label nodig
(`INSTALLATIE_NAAM`); dat veld bestaat nu niet, en de filter laat een tag die niet in de lijst staat weg. Het staat
onder [Vervolg](#vervolg).

## Vervolg

Codewijzigingen die uit deze verkenning volgen. Geen van deze is gebouwd; tot dan geldt de tabel hierboven.

| Wijziging | Wat | Bestanden |
| --- | --- | --- |
| Gemaskeerde vraagtekst | De vraag door een strikt naamfilter: een allowlist van bekende tool-, dataset- en instellingsnamen blijft staan, al het andere wordt een vast teken; bij twijfel of een fout in het filter gaat de vraag niet mee. Een eigen schakelaar per installatie (standaard uit) | `core/foutmelding.py` (filter, nieuw veld in de allowlist), `config.py` (schakelaar), `routes/chat.py` (vraag in de context van `beurt`), `docs/privacy.md`, `docs/configuratie/index.md`, `tests/test_foutmelding_buiten_sdp.py` |
| Tool-skelet | Van een toolfout ook de namen van de argumentvelden (`data_key`, `sql`), uit het schema van de tool, nooit hun waarden | `core/foutmelding.py` (context `fout`), `tools/__init__.py` (dispatch geeft de veldnamen mee), `docs/privacy.md`, `tests/test_foutmelding_buiten_sdp.py` |
| Installatie-label | Een label per installatie (`INSTALLATIE_NAAM`) als tag, in de vaste vorm, voor een gedeeld project | `config.py`, `core/foutmelding.py` (`_TAGS`, `_omgeving`), `docs/configuratie/index.md`, `docs/privacy.md`, `tests/test_foutmelding_buiten_sdp.py` |

Elke wijziging past de test met de huidige stand aan (`test_huidige_stand_geen_vraagtekst_en_geen_veldnamen`) en
voegt kanaries toe voor wat het filter moet tegenhouden.
