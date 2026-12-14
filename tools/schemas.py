from typing import Any

from core.config import RIO_PAGE_SIZE
from data.arbeidsmarkt import SECTOR_CLUSTER_MAP, roa_bestand, roa_sis
from data.roa_koppeling import ONDERDELEN as ROA_ONDERDELEN

from . import beschikbaarheid

# De editie en het SIS-jaar van het ROA-bestand dat de app laadt, uit het schema in de catalogus (#1091).
_ROA_BESTAND = roa_bestand()
_ROA_EDITIE = f"editie {_ROA_BESTAND.editie}"
_ROA_SIS = roa_sis(_ROA_BESTAND.themas) or "SIS"

# ── Tool name constants ──────────────────────────────────────────────
TOOL_SEARCH_CATALOG = "search_catalog"
TOOL_GET_MAAT = "get_maat"
TOOL_VERGELIJKINGSGROEP = "vergelijkingsgroep"
TOOL_DATASET_DETAILS = "dataset_details"
TOOL_DATASET_COUNTS = "dataset_counts"
TOOL_DATASET_PROFIEL = "dataset_profiel"
TOOL_RELATIE = "relatie"
TOOL_KOPPEL_DATA = "koppel_data"
# De halt-tool voor het formulier van het model; het schema staat in agent/modelformulier.py, niet in TOOL_SCHEMAS.
TOOL_FORMULIER_VOORLEGGEN = "formulier_voorleggen"
TOOL_GET_CBS_DATA = "get_cbs_data"
TOOL_GET_CBS_DIMENSION = "get_cbs_dimension"
TOOL_GET_RIO_DATA = "get_rio_data"
TOOL_GET_RIO_INSTELLING = "get_rio_instelling"
TOOL_GET_DUO_DATA = "get_duo_data"
TOOL_QUERY_DATA = "query_data"
TOOL_CREATE_PLOT = "create_plot"
TOOL_CREATE_CHOROPLETH_MAP = "create_choropleth_map"
TOOL_RUN_ANALYSIS = "run_analysis"
TOOL_COMPUTE_KPI = "compute_kpi"
TOOL_GET_UWV_VACATURES = "get_uwv_vacatures"
TOOL_GET_VACATURES = "get_vacatures"
TOOL_GET_ONTSTANE_VACATURES = "get_ontstane_vacatures"
TOOL_GET_ROA_BENCHMARK = "get_roa_benchmark"
TOOL_GET_INSPECTIEOORDEEL = "get_inspectieoordeel"
TOOL_GET_INSPECTIEOORDEEL_VO = "get_inspectieoordeel_vo"
TOOL_GET_MBO_INDICATOREN = "get_mbo_indicatoren"
TOOL_GET_RENDEMENT_MBO = "get_rendement_mbo"
TOOL_GET_KWALITEITSAFSPRAKEN_MBO = "get_kwaliteitsafspraken_mbo"
TOOL_GET_MBO_STUDENTEN_LOCATIE = "get_mbo_studenten_locatie"
TOOL_GET_STUDENTEN_HERKOMST = "get_studenten_herkomst"
TOOL_GET_ACCREDITATIE = "get_accreditatie"
TOOL_GET_COLLEGEGELD = "get_collegegeld"
TOOL_GET_WO_PERSONEEL = "get_wo_personeel"
TOOL_GET_BESTUURSFINANCIEN = "get_bestuursfinancien"
TOOL_GET_STUDIEKEUZE = "get_studiekeuze"

# Een eigen vergelijkingsgroep komt van het model (#1267): hoogstens zoveel namen of codes, elk hoogstens zo lang. Het
# schema vraagt het; tools/vergelijkingsgroep.py kapt zelf af, want het model kan het schema negeren.
MAX_EIGEN_GROEP = 25
MAX_NAAM_TEKENS = 120

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_MAAT,
            "description": (
                "Vaste maat uit een vast recept: jij kiest de maat en de afbakening, de code kiest dataset, bestand "
                "en codes. Gebruik dit vóór search_catalog voor een telling van studenten, inschrijvingen of "
                "eerstejaars per hbo/wo-instelling, mbo-studenten per instelling, ingeschrevenen hbo/wo landelijk, "
                "mbo-studenten landelijk (mbo_studenten_landelijk: CBS 85354NED, het totaal of bol/bbl; zonder "
                "instelling of sector; naar geslacht, niveau of herkomst is get_cbs_data), "
                "of doorstroom vmbo → mbo landelijk (doorstroom_vmbo_mbo: CBS 85569NED, mbo-instromers uit "
                "vmbo-leerjaar 3-4; zonder instelling of sector). "
                "'Studenten' is ingeschreven_personen_ho (personen); inschrijvingen_ho alleen als de gebruiker om "
                "inschrijvingen vraagt. Bij mbo_studenten_landelijk en doorstroom_vmbo_mbo zet de app de bron, de "
                "definitie en het DUO-alternatief zelf onder het antwoord; de DUO-telling (Mbo-studenten per "
                "instelling, of Instromende mbo-studenten met een vmbo-diploma) alleen als de gebruiker erom vraagt, "
                "via get_duo_data. Geslacht per opleiding bij een hbo/wo-instelling: "
                "opleiding_naar_geslacht. Geeft een data_key met één rij per studiejaar (bij geslacht per opleiding "
                "één per studiejaar en geslacht), de teldefinitie en het recept; "
                "query_data, compute_kpi en create_plot werken er gewoon mee. Een onbekende instelling of maat is "
                "een fout, geen gok."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "maat": {
                        "type": "string",
                        "enum": [
                            "ingeschreven_personen_ho",
                            "inschrijvingen_ho",
                            "eerstejaars_ho",
                            "deelnemers_ho_landelijk",
                            "mbo_studenten_instelling",
                            "mbo_studenten_landelijk",
                            "doorstroom_vmbo_mbo",
                        ],
                        "description": "De maat; zie de beschrijving van de tool.",
                    },
                    "instelling": {
                        "type": "string",
                        "description": "Officiële naam of alias van de instelling (hbo, wo of mbo); niet bij een landelijke maat.",
                    },
                    "sector": {
                        "type": "string",
                        "enum": ["hbo", "wo"],
                        "description": "Alleen bij deelnemers_ho_landelijk: hbo of wo.",
                    },
                    "vorm": {
                        "type": "string",
                        "enum": ["alle", "voltijd", "deeltijd", "duaal", "bol", "bbl"],
                        "description": "Opleidingsvorm (ho) of leerweg (mbo); standaard alle.",
                    },
                    "schooljaren": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Schooljaren als 2024/25 (of het startjaar 2024); weglaten voor alle beschikbare.",
                    },
                    "opleiding_naar_geslacht": {
                        "type": "string",
                        "description": (
                            "Alleen voor de verdeling naar geslacht (man/vrouw) van één opleiding bij één hbo/wo-"
                            "instelling: haar naam of CROHO-code, met ingeschreven_personen_ho, eerstejaars_ho of "
                            "inschrijvingen_ho en zonder vorm. DUO heeft geslacht niet per opleiding; de code geeft de "
                            "verdeling alleen in de jaren waarin ze exact af te leiden is, en anders de reden. Leid "
                            "haar nooit zelf af uit het geslachtsbestand."
                        ),
                    },
                },
                "required": ["maat"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_VERGELIJKINGSGROEP,
            "description": (
                "De vergelijkingsgroep van een instelling, dezelfde als op het dashboard Mijn instelling: instellingen "
                "van hetzelfde type, van ten minste 10% van de eigen omvang, in de smalste regio met ten minste drie "
                "(arbeidsmarktregio, provincie, landelijk), met het peergemiddelde van de ingeschrevenen per jaar. "
                "Gebruik dit als de gebruiker vergelijkt met 'vergelijkbare instellingen', 'peers', 'de "
                "vergelijkingsgroep' of 'instellingen zoals wij': kies de peers nooit zelf. Wil de gebruiker een eigen "
                "groep, geef die dan in eigen_groep; het antwoord zegt dan dat het niet de dashboardgroep is. De app zet "
                "de zin over de groep zelf onder het antwoord."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "description": "Officiële naam of alias van de instelling (hbo, wo of mbo), bijvoorbeeld de profielinstelling.",
                    },
                    "eigen_groep": {
                        "type": "array",
                        "maxItems": MAX_EIGEN_GROEP,
                        "items": {"type": "string", "maxLength": MAX_NAAM_TEKENS},
                        "description": "Alleen als de gebruiker zelf instellingen noemt: hun namen of codes.",
                    },
                },
                "required": ["instelling"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_SEARCH_CATALOG,
            "description": (
                "Zoek in de CBS-, RIO- en DUO-catalogus naar relevante datasets. De catalogus bevat CBS statistieken, "
                "RIO registers én DUO open data (prognoses, diplomering, instroom, etc.). Het antwoord is altijd JSON "
                "met een `status` (candidates, no_match, needs_clarification, out_of_scope, metadata_unknown, "
                "source_unavailable of tool_error), de `kandidaten` (elk met `dataset_id` en `geraakt`), een `melding` "
                "en een `vervolgstap`. Lees eerst de status."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "2 tot 4 losse Nederlandse trefwoorden, ook bij een vraag in een andere taal (de catalogus is "
                            "Nederlandstalig; 'university students' vindt niets). GEEN volzin en GEEN vraagteken. Laat "
                            "instellingsnamen, plaatsnamen en jaartallen weg: daar wordt niet op gefilterd. "
                            "Goed: 'ingeschrevenen wo opleidingsvorm'. Fout: 'Hoeveel voltijdstudenten heeft de VU?'"
                        ),
                    },
                    "top_n": {"type": "integer", "description": "Maximaal aantal resultaten (standaard: 15)"},
                    "geo_niveau": {
                        "type": "string",
                        "enum": ["gemeente", "provincie", "corop", "landelijk", "landsdeel"],
                        "description": "Filter: geef alleen datasets terug die dit geografisch niveau ondersteunen. Gebruik bij regionale vragen.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_DATASET_DETAILS,
            "description": (
                "Haal gedetailleerde kolominformatie op voor één specifieke dataset uit de catalogus. "
                "Gebruik dit nadat search_catalog kandidaten heeft opgeleverd, om te controleren "
                "welke kolommen, dimensiewaarden en types beschikbaar zijn vóór het laden van data."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "dataset_id": {
                        "type": "string",
                        "description": "Dataset-ID uit `dataset_id` van een kandidaat in search_catalog: CBS (bijv. '85423NED'), DUO (bijv. 'instromende-mbo-studenten') of RIO (bijv. 'onderwijslocaties')",
                    },
                },
                "required": ["dataset_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_DATASET_COUNTS,
            "description": (
                "Aantal datasets per bron (CBS, DUO, RIO) dat hier te raadplegen is. Gebruik dit voor een vraag "
                "naar hoeveel datasets er zijn, niet het aantal zoekresultaten."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_CBS_DATA,
            "description": (
                "Haal een CBS dataset op via een selectie: jij kiest per dimensie een code, de server bouwt "
                "de bronfilter. Elke dimensie van de tabel moet gekozen zijn (een code, of '*' om uit te "
                "splitsen) en de periode benoemd; een onvolledige selectie wordt geweigerd. Retourneert "
                "kolomschema, voorbeeldwaarden en data_key — gebruik daarna query_data om gefilterde rijen "
                "op te halen. De kolom Periodestatus geeft per rij de officiële CBS-status "
                "(Definitief/Voorlopig/...); noem de status alleen op basis daarvan."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "dataset_id": {"type": "string", "description": "CBS dataset ID, bijv. '85423NED'"},
                    "selectie": {
                        "type": "object",
                        "description": (
                            "De selectie. 'dimensies': per dimensie een code uit get_cbs_dimension, een lijst "
                            "codes, of '*' om uit te splitsen. 'periode': lijst van schooljaren of "
                            "periodecodes, {'van': …, 'tot': …} als bereik, of '*'. 'onderwerpen': optioneel, "
                            "alleen deze kolomsleutels. 'sector': optioneel, 'mbo', 'hbo' of 'wo', de sector waarvoor "
                            "je de tabel bevraagt; een code van een andere sector wordt dan geweigerd. Bijv. "
                            '{"dimensies": {"Geslacht": "T001038", "Opleidingsfase": "*"}, '
                            '"periode": ["2024/25"]}'
                        ),
                    },
                },
                "required": ["dataset_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_CBS_DIMENSION,
            "description": "Haal de mogelijke waarden op van een dimensie in een CBS dataset: code → titel en omschrijving. Zonder omschrijving alleen de titel; met een CBS-omschrijving {titel, omschrijving}: lees die, daar staat wat een totaal omvat (zoals 'inclusief geslacht onbekend'). Voor de tijddimensie (Perioden) code → {titel, status} met de officiële CBS-status; er is geen aparte dimensie 'Status'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dataset_id": {"type": "string", "description": "CBS dataset ID"},
                    "dimension_name": {"type": "string", "description": "Naam van de dimensie, bijv. 'Geslacht'"},
                },
                "required": ["dataset_id", "dimension_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_DATASET_PROFIEL,
            "description": (
                "Profiel van een geladen tabel (data_key): per kolom type, waar hij op lijkt (identificatie, jaar, "
                "schooljaar, geocode, categorie, getal), lege en unieke cellen, bereik en vaakste waarden, plus de "
                "korrel: de kolomcombinatie die elke rij apart aanwijst. Gebruik dit vóór een som of telling over "
                "een tabel waarvan je de korrel niet zeker weet: een som over een kolom buiten de korrel telt dubbel."
            ),
            "parameters": {
                "type": "object",
                "properties": {"data_key": {"type": "string", "description": "data_key uit een laad- of filterstap"}},
                "required": ["data_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_RELATIE,
            "description": (
                "Wat hangt aan wat tussen CBS, DUO, RIO en de Studiekeuzedatabase. Met één data_key: per sleutelkolom "
                "(brin, croho, crebo, gemeente, provincie, schooljaar, …: dezelfde sleutels als koppelbaar_via in "
                "search_catalog en dataset_details) wat eraan hangt en hoeveel "
                "waarden het register of de gebiedsindeling kent. Met andere_key: de kolommen die beide tabellen "
                "als dezelfde sleutel dragen, hoe hun waarden vertalen (GM0344 is gemeente 344, 2021SJ00 is "
                "schooljaar 2021), de kardinaliteit en de overlap. Koppelt zelf niets, en is niet nodig vóór elke "
                f"koppeling: delen twee datasets een sleutel uit koppelbaar_via, koppel dan direct met {TOOL_KOPPEL_DATA}. "
                "Vraag dit als die koppeling mislukt (geen sleutelkolom, geen rij beide, veel-op-veel) of om te zien hoe "
                'sleutelwaarden vertalen. Koppel nooit met een eigen merge of how="left" in run_analysis.'
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {"type": "string", "description": "data_key van de tabel"},
                    "andere_key": {"type": "string", "description": "data_key van de tabel om mee te koppelen"},
                },
                "required": ["data_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_KOPPEL_DATA,
            "description": (
                "Koppel twee geladen tabellen in code, direct op een sleutel die beide in koppelbaar_via noemen (mislukt "
                "het, geen sleutelkolom of geen rij beide, vraag dan relatie(data_key, andere_key)): een outer join op de "
                "sleutels, met de waarden in één vorm (30020.0 is 30020, 2021SJ00 is 2021). Elke rij van beide tabellen "
                "blijft; een rij zonder match houdt lege cellen voor de andere kant (nooit 0). De kolom koppelstatus zegt "
                "per rij 'beide' of 'alleen <bron>', met toelichting per status: noem rijen zonder match en waarom. "
                "Geeft een nieuwe data_key (query_data, run_analysis, create_plot werken erop), de telling per status, "
                "de kardinaliteit (1:1, n:1, 1:n) en de korrel: bij many staat een waarde van de andere kant per rij "
                "herhaald, tel die niet zonder meer op. Veel-op-veel (n:m: een sleutelwaarde met meer rijen aan beide "
                "kanten) koppelt de tool nooit: de melding noemt per kant korrel_kolommen en de route (ook op een "
                "gedeelde sleutel koppelen, of eerst een kant aggregeren met query_data); volg die, herhaal de "
                "koppeling niet. Staat een sleutel in een kolom en haar labelkolom met dezelfde waarden (STUDIEJAAR, "
                "STUDIEJAAR_LABEL), dan kiest de tool de bronkolom. Bij SKDB naast DUO op brin en croho noemt "
                "opvolgers (kolom koppelreden) een SKDB-rij die volgens RIO pas na de DUO-peildatum begint: noem haar "
                "nieuw, met haar voorgangers en hun eigen aantal, en tel die niet op. Daar, en op alleen croho als beide "
                "tabellen uit één BRIN komen, zet de code ook per SKDB-rij "
                "onzeker (te weinig NSE-respondenten of geen bekend aantal, zie toelichting: noem dat oordeel onzeker) en "
                "telt ze de SKDB-rijen zonder DUO-rij per graad in niet_gekoppeld_per_graad en de gekoppelde in "
                "gekoppeld_per_graad (per graad rijen, met_score, onzeker), met de DUO-rijen zonder SKDB-rij en hun "
                "reden in alleen_duo: neem de vlag en die aantallen over, tel niet zelf. Bij 'alle opleidingen': één "
                "tabel per graad, dan de rijen zonder match met reden, onzekere rijen met label (niet weglaten); "
                "vernauw de graad niet ongevraagd. Schrijf geen eigen merge in "
                "run_analysis en filter vóór de koppeling niet op een lege waarde."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {"type": "string", "description": "data_key van de eerste tabel"},
                    "andere_key": {"type": "string", "description": "data_key van de tweede tabel"},
                    "sleutels": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            'Sleutelnamen die beide tabellen dragen (koppelbaar_via of relatie), bijv. ["brin", "croho"]'
                        ),
                    },
                    "kolommen_links": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": (
                            "Alleen als een sleutel in de eerste tabel in meer kolommen staat: sleutel -> kolom, "
                            'bijv. {"brin": "INSTELLINGSCODE_ACTUEEL"}'
                        ),
                    },
                    "kolommen_rechts": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Hetzelfde voor de tweede tabel",
                    },
                },
                "required": ["data_key", "andere_key", "sleutels"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_RIO_DATA,
            "description": (
                "Haal RIO data op. Retourneert kolomschema, voorbeeldwaarden en data_key — gebruik daarna "
                f"query_data om gefilterde rijen op te halen. Levert maximaal {RIO_PAGE_SIZE} rijen "
                "(één pagina) en géén totalen: gebruik RIO niet voor aantallen over het hele register "
                "('hoeveel opleidingen staan er in RIO?'), maar DUO of CBS. Voor bestuur, instellingen, "
                f"vestigingen of erkenningen van één instelling: {TOOL_GET_RIO_INSTELLING}."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "resource": {
                        "type": "string",
                        "description": "RIO resource naam, bijv. 'onderwijslocaties' of 'aangeboden-opleidingen'",
                    },
                    "filters": {
                        "type": "object",
                        "description": (
                            'Filter parameters, bijv. {"type": "AANGEBODENMBOOPLEIDING"}. organisatorischeEenheidcode '
                            "is de RIO-code van een aanbieder (zoals 114A897), niet de BRIN-code."
                        ),
                    },
                },
                "required": ["resource"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_INSPECTIEOORDEEL,
            "description": (
                "Het oordeel van de Onderwijsinspectie over het bestuur (bevoegd gezag) van een mbo-instelling: "
                "eindoordeel, het onderzoekskader met zijn standaarden, de vaststellingsdatum, de peildatum en de bron. "
                "Gebruik dit bij een vraag naar het inspectieoordeel of de kwaliteit volgens de Inspectie. Het oordeel "
                "geldt per bestuur, niet per instelling of opleiding; een noot zegt wanneer het bestuur ook po, vo of ho "
                "heeft. Hbo en wo krijgen geen oordeel per bestuur: daar accrediteert de NVAO de opleidingen. De "
                f"accreditatiedatums per opleiding staan in {TOOL_GET_ACCREDITATIE}; NVAO-oordelen zitten (nog) niet in "
                "de app."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "description": "Officiële naam of alias van de mbo-instelling uit het register.",
                    },
                },
                "required": ["instelling"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_BESTUURSFINANCIEN,
            "description": (
                "De financiële positie van het bestuur (bevoegd gezag) van een mbo-, hbo- of wo-instelling, uit DUO's "
                "financiële verantwoording (XBRL): solvabiliteit I en II, liquiditeit, rentabiliteit en het totaal "
                "van de rijksbijdragen per verslagjaar, met de variant, het gewogen sectorcijfer van de Inspectie, de "
                "signaleringswaarden van de Inspectie en vaste voorbehouden. Gebruik dit bij een vraag naar de "
                "financiën, financiële positie, solvabiliteit, liquiditeit, reserves of rijksbijdrage van een "
                "instelling of bestuur. Alle getallen, verschillen en signaleringen komen uit de code: reken niets "
                "zelf. Het cijfer geldt voor het hele bestuur en zegt niets over de kwaliteit van het onderwijs. "
                "Besturen in po of vo staan er niet in."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling_of_bestuur": {
                        "type": "string",
                        "description": (
                            "Officiële naam, alias of instellingscode van de instelling uit het register, of het "
                            "bestuursnummer (bijv. '40597')."
                        ),
                    },
                },
                "required": ["instelling_of_bestuur"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_INSPECTIEOORDEEL_VO,
            "description": (
                "Alleen als vo-context voor vervolgonderwijs: de oordelen van de Onderwijsinspectie over de afdelingen "
                "(vmbo, havo, vwo, pro) van de vo-scholen in één gemeente, met een telling per oordeel, de peildatum en "
                "de bron. Alleen bij een vraag over doorstroom naar mbo, hbo of wo die zelf het vo noemt; anders "
                "weigert de tool. Het oordeel geldt per afdeling op een vestiging, niet per school of bestuur. Niet "
                f"voor één vo-school, en niet voor het mbo: daar is {TOOL_GET_INSPECTIEOORDEEL}."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "gemeente": {
                        "type": "string",
                        "description": "Naam van de gemeente, bijvoorbeeld Utrecht of Den Haag; geen plaats of regio.",
                    },
                    "onderwijssoorten": {
                        "type": "array",
                        "items": {"type": "string", "enum": ["vmbo-b", "vmbo-k", "vmbo-gt", "havo", "vwo", "pro"]},
                        "description": "Alleen deze afdelingen; weglaten geeft alle vo-afdelingen.",
                    },
                },
                "required": ["gemeente"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_MBO_INDICATOREN,
            "description": (
                "Jaarresultaat, diplomaresultaat en het percentage nieuwe voortijdig schoolverlaters (vsv) van één "
                "mbo-instelling, per schooljaar naast de waarde van haar vergelijkingsgroep (alle roc's of alle "
                "beroepscolleges), uit DUO's indicatoren per instelling (geïntegreerd jaardocument, nieuwste editie). "
                "Gebruik dit bij een vraag naar het jaar- of diplomaresultaat of de vsv van een mbo-instelling; het "
                "rendement als diploma's na 3 jaar per eerstejaars is get_rendement_mbo. De code rondt af en berekent "
                "het verschil in procentpunt: neem die getallen letterlijk over. Cijfers per instelling, niet per opleiding of vestiging; vsv landelijk komt van CBS en is niet "
                "vergelijkbaar."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "description": "Officiële naam of alias van de mbo-instelling uit het register.",
                    },
                },
                "required": ["instelling"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_RENDEMENT_MBO,
            "description": (
                "Diploma's na 3 jaar per eerstejaars van één mbo-instelling, per cohort (het schooljaar van de "
                "eerstejaars), naast het regiogemiddelde van haar vergelijkingsgroep: dezelfde cijfers en definitie als "
                "op het dashboard Mijn instelling (DUO, instromende en gediplomeerde mbo-studenten), met het bronblok. "
                "Gebruik dit bij een vraag naar het rendement of de diploma's na 3 jaar per eerstejaars van een "
                "mbo-instelling, tenzij de gebruiker het diplomaresultaat koos (dat is get_mbo_indicatoren). Een ruwe "
                "verhouding, geen cohortrendement: neem de getallen en de definitie letterlijk over en reken niet zelf. "
                "Hbo en wo krijgen geen getal, alleen de reden."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Officiële naam of alias van de mbo-instelling, bijvoorbeeld de profielinstelling.",
                    },
                },
                "required": ["instelling"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_KWALITEITSAFSPRAKEN_MBO,
            "description": (
                "Indicatoren van de kwaliteitsafspraken mbo 2024-2027 van één mbo-instelling, uit het bestand van DUO "
                "(nieuwste levering, met peildatum): vsv per leerweg en niveau, studiesucces in het hbo van "
                "mbo-4-doorstromers (succes na het eerste hbo-jaar), werk verwant aan de opleiding, "
                "arbeidsmarktrendement, startersresultaat en practoraten, elk met definitie (teller, noemer, cohort). "
                "Gebruik dit bij een vraag naar die indicatoren of de kwaliteitsagenda van een mbo-instelling. Neem de "
                "getallen letterlijk over en reken niet zelf; een onderdrukte cel (<5, verborgen) heeft geen getal. De "
                "vsv-definitie van DUO wijkt af van het vsv-cijfer van CBS (85368NED): vergelijk niet zonder die "
                "kanttekening. Alleen mbo; hbo en wo krijgen een weigering."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Officiële naam, alias of instellingscode (BRIN) van de mbo-instelling.",
                    },
                    "indicator": {
                        "type": "string",
                        "enum": [
                            "vsv",
                            "hbo_studiesucces",
                            "werk_verwant",
                            "arbeidsmarktrendement",
                            "startersresultaat",
                            "practoraten",
                        ],
                        "description": (
                            "Eén indicator, met haar uitsplitsing (leerweg, niveau, opleiding). Weglaten: alle "
                            "indicatoren, alleen de totaalrij van de instelling."
                        ),
                    },
                    "opleiding": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": (
                            "Met indicator: alleen de rijen van deze opleiding, hoofdgroep of dit domein (naam of code, "
                            "een deel van de naam mag)."
                        ),
                    },
                },
                "required": ["instelling"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_MBO_STUDENTEN_LOCATIE,
            "description": (
                "Hoofdinschrijvingen mbo per onderwijslocatie, uit de bestanden van DUO (peildatum 1 oktober, "
                "2021-2025): per locatie en jaar het aantal, met de sommen per jaar, instelling en gemeente uit code. "
                "Gebruik dit bij een vraag naar mbo-studenten op de locaties in een plaats, gemeente of "
                "arbeidsmarktregio, of per locatie van een mbo-instelling; ook instellingen met hun hoofdvestiging "
                "elders tellen dan mee. Het zijn hoofdinschrijvingen zonder uitsplitsing naar opleiding: voor "
                "aantallen per instelling, opleiding of niveau gebruik je de andere mbo-bestanden, en meng die niet "
                "met deze telling. Neem de getallen letterlijk over en reken niet zelf; een onderdrukt aantal (<5) "
                "heeft geen getal. Alleen mbo."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "plaats": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Woonplaats van de onderwijslocatie, zoals Doetinchem.",
                    },
                    "gemeente": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Gemeente van de onderwijslocatie (CBS-naam), zoals Doetinchem of Rheden.",
                    },
                    "arbeidsmarktregio": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Arbeidsmarktregio van de onderwijslocatie (een van de 35 van UWV), zoals Achterhoek.",
                    },
                    "instelling": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": "Officiële naam, alias of instellingscode (BRIN) van de mbo-instelling.",
                    },
                    "jaar": {
                        "type": "integer",
                        "description": "Eén jaar (peildatum 1 oktober van dat jaar). Weglaten: alle jaren 2021-2025.",
                    },
                    "niveau": {
                        "type": "string",
                        "enum": ["locatie", "aanbieder"],
                        "description": (
                            "locatie (standaard): per instelling en onderwijslocatie. aanbieder: per onderwijsaanbieder "
                            "(eenheid van de instelling) op een locatie."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_STUDENTEN_HERKOMST,
            "description": (
                "Herkomst van de eerstejaars van een mbo- of ho-opleiding, uit de stromenbestanden van DUO (peildatum 1 "
                "oktober, één jaar per aanroep, 2021-2025, 2025 voorlopig): per bestemming (instelling en opleiding) "
                "waar de eerstejaars een jaar eerder stonden of hun diploma haalden, als onderwijssoort en, waar DUO dat "
                "toelaat, als mbo- of ho-instelling met gemeente. Gebruik dit bij een doorstroomvraag zoals 'van welke "
                "mbo-instellingen komen de eerstejaars van de hbo-bachelor Verpleegkunde van Windesheim?'. Sommen uit "
                "code; neem de getallen letterlijk over en reken niet zelf. Een instelling 'niet onderscheiden' heeft "
                "DUO beveiligd: noem haar zo en gok niet. Vo-scholen staan er niet bij naam in: herkomst uit het vo telt "
                "alleen per onderwijssoort. Alleen eerstejaars, geen alle studenten."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": (
                            "De bestemming: officiële naam, alias of instellingscode (BRIN) van de mbo-, hbo- of "
                            "wo-instelling waar de eerstejaars instromen. Haar sector kiest het bestand."
                        ),
                    },
                    "opleiding": {
                        "type": "string",
                        "maxLength": MAX_NAAM_TEKENS,
                        "description": (
                            "De opleiding van de bestemming: de RIO-opleidingscode (vijf cijfers) of de naam, zoals "
                            "Verpleegkunde of HBO-ICT. Weglaten: alle opleidingen van de instelling samen."
                        ),
                    },
                    "bestemming": {
                        "type": "string",
                        "enum": ["mbo", "ho", "hbo", "wo"],
                        "description": (
                            "Het bestand: mbo (eerstejaars in het mbo) of ho (eerstejaars in een hbo- of wo-bachelor of "
                            "associate degree; hbo of wo kiest ook de soort). Nodig zonder instelling."
                        ),
                    },
                    "jaar": {
                        "type": "integer",
                        "description": "Het jaar van instroom (peildatum 1 oktober). Weglaten: het nieuwste (voorlopig).",
                    },
                    "herkomst": {
                        "type": "string",
                        "enum": ["mbo", "ho", "vo", "overig"],
                        "description": (
                            "Alleen deze herkomstgroep in de lijsten per onderwijssoort en instelling, zoals mbo voor "
                            "'van welke mbo-instellingen'. De groepssommen en het totaal blijven over alle herkomst."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_ACCREDITATIE,
            "description": (
                "De accreditatie van één hbo- of wo-opleiding bij één instelling, uit DUO's Overzicht Erkenningen ho "
                "(dagelijks bijgewerkt): de besluitdatum van de NVAO, de begindatum, de uiterste indiening voor de "
                "volgende beoordeling, en waar van toepassing voorwaarden, verlenging, intrekking, afbouw en de "
                "vervaldatum van een nieuwe opleiding, elk met zijn betekenis, plus peilmoment en bron. Gebruik dit "
                "bij een vraag naar de accreditatie van een opleiding. Neem de betekenis per datum over: de uiterste "
                "indiening is geen einddatum. Er zit geen NVAO-oordeel in (voldoende, goed): noem er geen. Eén "
                "opleiding per aanroep, geen ranglijst."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instelling": {
                        "type": "string",
                        "description": "Officiële naam of alias van de hbo- of wo-instelling uit het register.",
                    },
                    "opleiding": {
                        "type": "string",
                        "description": "Naam of CROHO-code van de opleiding, bijv. 'Bedrijfskunde' of '34035'.",
                    },
                },
                "required": ["instelling", "opleiding"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_COLLEGEGELD,
            "description": (
                "Het wettelijk collegegeld van één studiejaar in het hoger onderwijs, uit artikel 9 van de Regeling "
                "financiën hoger onderwijs (BWBR0024005): het bedrag voor voltijd en het minimum en maximum voor "
                "deeltijd en duaal, met de wetsversie als bron. Gebruik dit bij elke vraag naar de hoogte van het "
                "collegegeld, ook naar het instellingscollegegeld: de tool zegt dan dat daarvoor geen open bron is. "
                "Neem de bedragen letterlijk over; noem nooit een collegegeldbedrag uit je geheugen en reken er geen "
                "uit. Eén studiejaar per aanroep."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "studiejaar": {
                        "type": "integer",
                        "description": "Startjaar van het studiejaar: 2026 voor 2026/2027. Weglaten: het lopende "
                        "studiejaar.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_RIO_INSTELLING,
            "description": (
                "Overzicht van één onderwijsinstelling uit RIO: het bevoegd gezag (bestuur), de erkende "
                "instellingen eronder en hun vestigingen, met de aantallen erkenningen, instellingen en "
                "vestigingen op de peildatum. Gebruik dit voor elke vraag naar het bestuur, de instellingen, "
                "vestigingen of erkenningen van een instelling. De code zoekt en telt: neem `aantallen` "
                "letterlijk over en tel niet zelf. Bij `status: meerdere` vraag je welke van de `kandidaten` "
                "bedoeld is. Bij een opgeheven instelling zegt `fusiemelding` waarin ze opging; de app zet die zin "
                "zelf onder het antwoord."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "naam": {
                        "type": "string",
                        "description": (
                            "Naam van de instelling of het bestuur zoals de gebruiker hem noemt, bijv. 'ROC Mondriaan', "
                            "of de BRIN-code van de instelling, bijv. '25LG'"
                        ),
                    },
                },
                "required": ["naam"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_DUO_DATA,
            "description": (
                "Laad een DUO open dataset. Retourneert kolomschema, voorbeeldwaarden en data_key — gebruik daarna "
                "query_data om gefilterde rijen op te halen voor analyse of grafiek. `teldefinitie` zegt wat DUO "
                "telt (bijv. personen of inschrijvingen): label aantallen daarmee, vergelijk geen datasets met een "
                "andere teldefinitie alsof ze gelijk zijn, en verklaar een verschil niet verder dan die definities. "
                "`publicatieregels` (bijv. aantallen 1–4 gepubliceerd als 4) maken kleine aantallen onzeker: "
                "noem een 4 dan geen exact aantal. Dat is iets anders dan een lege (-1) cel."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "dataset_id": {
                        "type": "string",
                        "description": "CKAN package-naam uit de catalogus, bijv. 'studentprognoses-mbo-v1'",
                    },
                    "resource": {
                        "type": ["integer", "string"],
                        "description": "Index (0, 1, ...) uit _resources van dataset_details, of de exacte bestandsnaam. Zonder resource: het bestand met leidend_voor_totalen, anders 0. Een naamdeel dat op meerdere bestanden past laadt niets en noemt de opties.",
                    },
                },
                "required": ["dataset_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_QUERY_DATA,
            "description": "Filter en selecteer rijen uit een geladen dataset. Werkt voor alle databronnen: DUO (data_key van get_duo_data), CBS (data_key van get_cbs_data), RIO (data_key van get_rio_data).",
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {
                        "type": "string",
                        "description": "data_key uit get_duo_data, get_cbs_data of get_rio_data",
                    },
                    "filters": {
                        "type": "object",
                        "description": 'Kolomfilters: exacte waarden bijv. {"Leerweg": "Voltijd"}, of range-operatoren: {"JAAR__gte": "2020"}, {"JAAR__lte": "2023"}, {"JAAR__in": ["2021","2022"]}',
                    },
                    "columns": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Alleen deze kolommen teruggeven",
                    },
                    "max_rows": {"type": "integer", "description": "Maximaal aantal rijen (default: 500)"},
                    "group_by": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Groepeer op deze kolommen (bijv. [\"STUDIEJAAR\"]). Vereist ook 'aggregate'.",
                    },
                    "aggregate": {
                        "type": "object",
                        "additionalProperties": {
                            "type": "string",
                            "enum": ["sum", "mean", "weighted_mean", "count", "nunique", "size", "min", "max"],
                        },
                        "description": (
                            'Aggregatiefuncties per kolom, bijv. {"AANTAL": "sum"}. Alleen samen met \'group_by\'. '
                            "count = niet-lege waarden, nunique = verschillende waarden, size = rijen (ook lege). "
                            "weighted_mean = gewogen gemiddelde, som(waarde × gewicht) / som(gewicht), met de "
                            "gewichtskolom in 'weights': voor een score of percentage per groep, bijv. "
                            '{"nse_algemeen": "weighted_mean"} met weights={"nse_algemeen": "nse_respondenten"}. '
                            "Aantallen tel je op met sum."
                        ),
                    },
                    "weights": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": (
                            "Alleen bij weighted_mean: per kolom de gewichtskolom (een aantal, zoals respondenten "
                            'of studenten), bijv. {"nse_algemeen": "nse_respondenten"}. Een rij zonder waarde of '
                            "gewicht telt niet mee; de app kiest nooit zelf een gewicht."
                        ),
                    },
                },
                "required": ["data_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_CREATE_CHOROPLETH_MAP,
            "description": (
                "Maak een interactieve kaart van Nederland met kleuren per regio. "
                "Gebruik bij voorkeur data_key om data rechtstreeks uit de store te lezen. "
                "De data moet CBS-regiocodes bevatten (bijv. 'PV20', 'GM0363')."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {
                        "type": "string",
                        "description": "data_key van een query_data-resultaat. De kaart leest de data zelf uit de store; datarijen kunnen niet rechtstreeks worden meegegeven.",
                    },
                    "location_col": {
                        "type": "string",
                        "description": "Kolomnaam met de locaties: CBS-regiocodes ('RegioS' met 'GM0363' of 'PV20') of namen van provincies, gemeenten of COROP-gebieden (DUO: 'PROVINCIE INSTELLING', 'GEMEENTE INSTELLING'). Locaties die niet op de kaart staan worden in het antwoord genoemd.",
                    },
                    "value_col": {
                        "type": "string",
                        "description": "Kolomnaam met de numerieke waarden voor de kleurschaal",
                    },
                    "title": {"type": "string", "description": "Titel van de kaart"},
                    "level": {
                        "type": "string",
                        "enum": ["auto", "provincie", "gemeente", "corop"],
                        "description": "Geografisch niveau. 'auto' (standaard) leidt het af uit de codes of uit de niveau waar de namen op passen; een niveau waar geen enkele locatie bij past geeft een fout.",
                    },
                },
                "required": ["data_key", "location_col", "value_col", "title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_COMPUTE_KPI,
            "description": (
                "Bereken één KPI-waarde over data die al in de store staat. Gebruik dit voor ELK verschil, percentage of "
                "index over een reeks in een antwoord of rapport. Reken zelf nooit een trend uit: geef "
                "de data_key en de maat op en neem de teruggegeven `value` en `trend` letterlijk over."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {"type": "string", "description": "data_key van een query_data-resultaat"},
                    "value_column": {"type": "string", "description": "Kolom met de numerieke waarden"},
                    "metric": {
                        "type": "string",
                        "enum": [
                            "last",
                            "first",
                            "sum",
                            "mean",
                            "min",
                            "max",
                            "delta",
                            "pct_change",
                            "index",
                            "max_drop",
                            "max_rise",
                        ],
                        "description": (
                            "last/first = laatste of eerste waarde, sum/mean/min/max = aggregaat over alle rijen, "
                            "delta = laatste min eerste, pct_change = procentuele verandering van eerste naar laatste, "
                            "index = laatste als index met de eerste waarde op 100, "
                            "max_drop/max_rise = grootste daling of stijging tussen twee opeenvolgende rijen, met in `tussen` "
                            "welke twee (gebruik dit voor 'grootste daling/stijging', zoek die niet zelf in de tabel). "
                            "Met sort_column staat in `periode` over welke schooljaren de uitkomst gaat: noem precies die."
                        ),
                    },
                    "sort_column": {
                        "type": "string",
                        "description": "Kolom om op te sorteren voor last/first/delta/pct_change/index/max_drop/max_rise, bijv. STUDIEJAAR. Zonder deze kolom telt de rijvolgorde.",
                    },
                    "label": {"type": "string", "description": "Label van de KPI, bijv. 'Voltijd 2025/26'"},
                    "van": {
                        "type": "integer",
                        "description": "Startjaar waarmee de reeks begint (2024 = 2024/25). Zonder `van` en `tot` rekent de KPI over alle rijen. Vereist sort_column.",
                    },
                    "tot": {
                        "type": "integer",
                        "description": "Startjaar waarmee de reeks eindigt, inclusief. Vereist sort_column.",
                    },
                },
                "required": ["data_key", "value_column", "metric", "label"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_CREATE_PLOT,
            "description": "Maak een interactieve grafiek van data die al in de store staat. Geef altijd de data_key van een query_data-resultaat; datarijen kunnen niet rechtstreeks worden meegegeven.",
            "parameters": {
                "type": "object",
                "properties": {
                    "data_key": {
                        "type": "string",
                        "description": "data_key van een query_data-resultaat. De grafiek leest de data zelf uit de store, zodat de getallen gelijk zijn aan wat de tool heeft berekend.",
                    },
                    "chart_type": {
                        "type": "string",
                        "enum": ["auto", "bar", "line", "scatter", "pie", "histogram", "sankey"],
                        "description": "Kies 'auto' tenzij je een specifiek type nodig hebt; de code bepaalt het dan uit de data (tijd-as zoals JAAR of PERIODE wordt line, een aandeel wordt pie bij maximaal 5 groepen en anders bar). Let op: 'histogram', 'scatter' en 'sankey' volgen nooit uit 'auto' en moet je zelf kiezen. Kies 'sankey' bij een vraag naar stromen of doorstroom (van een herkomst naar een bestemming, bijv. mbo-opleiding naar hbo-opleiding), met source, target en value in plaats van x en y; hooguit 40 herkomsten en bestemmingen samen. Eén datapunt wordt alleen getekend met 'bar', en dat kies je alleen als de gebruiker om een grafiek vraagt.",
                    },
                    "x": {
                        "type": "string",
                        "description": "Veldnaam voor de x-as (of labels bij pie). Verplicht, behalve bij sankey.",
                    },
                    "y": {
                        "type": "string",
                        "description": "Veldnaam voor de y-as (of waarden bij pie). Verplicht, behalve bij sankey.",
                    },
                    "source": {
                        "type": "string",
                        "description": "Alleen bij sankey: de kolom met de herkomst van een stroom (bijv. de mbo-opleiding).",
                    },
                    "target": {
                        "type": "string",
                        "description": "Alleen bij sankey: de kolom met de bestemming van een stroom (bijv. de hbo-opleiding).",
                    },
                    "value": {
                        "type": "string",
                        "description": "Alleen bij sankey: de kolom met het aantal per stroom (bijv. doorstromers). Een rij met 0 of leeg tekent geen stroom.",
                    },
                    "color": {
                        "type": "string",
                        "description": "Alleen bij sankey, optioneel: de kolom waarnaar de stromen gekleurd worden (bijv. graad). Laat weg zonder reden.",
                    },
                    "title": {"type": "string", "description": "Titel van de grafiek"},
                    "color_by": {
                        "type": "string",
                        "description": "Veldnaam om op te groeperen (bijv. 'Geslacht' voor man/vrouw vergelijking)",
                    },
                    "highlight": {
                        "type": "string",
                        "description": "De categorie met deze waarde krijgt de accentkleur, de rest wordt grijs. Gebruik dit als één categorie (bijv. één instelling in een benchmark) de aandacht moet krijgen. Zonder color_by is dat een waarde van x (één staaf); met color_by een groep. Zet color_by niet op de x-kolom om één staaf uit te lichten.",
                    },
                    "is_share": {
                        "type": "boolean",
                        "description": "Zet op true als de grafiek een aandeel of verhouding van een geheel toont (bijv. 'welk percentage van de studenten...'). Werkt alleen bij chart_type='auto' en stuurt de keuze richting pie of bar.",
                    },
                    "y_vanaf_nul": {
                        "type": "boolean",
                        "description": "Laat weg: de app kiest de asbasis uit de eenheid (een lijn met aantallen begint op 0; bij een percentage of index niet, en dan staat dat op de as). Alleen als de gebruiker erom vraagt: true laat de waardeas op 0 beginnen, false laat hem vrij. Houd die keuze aan bij een aangepaste versie van dezelfde grafiek. Staven beginnen al op 0.",
                    },
                },
                "required": ["data_key", "chart_type", "title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_RUN_ANALYSIS,
            "description": (
                "Voer een kort pandas/numpy script uit op geladen data. "
                "Gebruik voor berekeningen die niet met query_data group_by/aggregate kunnen "
                "(percentuele groei, ratio's, custom transformaties). "
                "Wijs het resultaat toe aan 'result' (dict, list of DataFrame). "
                "Optioneel: wijs een Plotly figuur toe aan 'figure'. Geen tweede y-as (yaxis2, overlaying): die figuur "
                "wordt geweigerd; maak dan twee figuren of subplots onder elkaar. Staven beginnen bij 0."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": (
                            "Python code. Beschikbaar: df (het DataFrame), pd, np, math, px, go, "
                            "store_get('key') voor extra datasets (key letterlijk). Wijs resultaat toe aan 'result'. "
                            "Geen imports, bestanden of netwerk."
                        ),
                    },
                    "data_key": {
                        "type": "string",
                        "description": "data_key van een geladen dataset. Het DataFrame is beschikbaar als 'df'.",
                    },
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_VACATURES,
            "description": (
                "Actuele openstaande vacatures landelijk of per provincie, en per bedrijfstak (CBS 83599NED, per "
                "kwartaal): het "
                "laatste kwartaal en het gemiddelde van de laatste 4 kwartalen, elk met periode en voorlopig of "
                "definitief, voor alle bedrijfstakken (SBI-secties A t/m S) of één sectie. Een stand (wat op de "
                "laatste dag van het kwartaal openstond), geen stroom. De eerste keus bij elke vacaturevraag. "
                "Landelijk (heel Nederland): laat provincie weg of geef 'Nederland'. Verder per provincie: niet per "
                "gemeente of arbeidsmarktregio (noem je die, dan geeft de tool de provincie en zegt dat), niet per beroep (daarvoor get_ontstane_vacatures), niet per instelling of "
                "opleidingsniveau. Het resultaat heeft een data_key: de tabel (PROVINCIE, SECTIE, MAAT, Perioden, "
                "Periodestatus, VACATURES) voor query_data en create_plot."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "provincie": {
                        "type": "string",
                        "description": (
                            "Provincienaam, bijv. 'Gelderland', 'Noord-Holland', 'Fryslân'; 'Nederland' of weglaten "
                            "voor het landelijke cijfer"
                        ),
                    },
                    "sectie": {
                        "type": "string",
                        "description": (
                            "Optioneel: één SBI-sectie, als letter of naam, bijv. 'Q' (Gezondheids- en "
                            "welzijnszorg), 'P' (Onderwijs), 'C' (Industrie), 'F' (Bouwnijverheid). Zonder sectie: "
                            "alle secties en het totaal."
                        ),
                    },
                    "gemeente": {
                        "type": "string",
                        "description": (
                            "Optioneel, alleen als de vraag een gemeente of plaats noemt: de tool geeft dan de "
                            "provincie waarin die ligt, want CBS heeft deze vacatures niet per gemeente"
                        ),
                    },
                    "regio": {
                        "type": "string",
                        "description": (
                            "Optioneel, alleen als de vraag een arbeidsmarktregio noemt (bijv. 'Rijk van Nijmegen'): "
                            "de tool geeft dan de provincie, want CBS heeft deze vacatures niet per regio"
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_ONTSTANE_VACATURES,
            "description": (
                "Ontstane vacatures per jaar (2018 t/m het laatste jaar, elk jaar met voorlopig of definitief) per "
                "beroep (BRC 2014: beroepsklasse of beroepssegment), landelijk (CBS 85081NED). Een stroom: hoeveel "
                "vacatures er in het jaar ontstonden, niet hoeveel er openstaan. Voor een vraag naar vacatures per "
                "beroep of beroepsgroep; voor een provincie of bedrijfstak get_vacatures. Niet per regio, instelling "
                "of opleidingsniveau. Het resultaat heeft een data_key: de tabel (BEROEP, NIVEAU, KLASSE, Perioden, "
                "Periodestatus, ONTSTANE_VACATURES) voor query_data en create_plot."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "beroep": {
                        "type": "string",
                        "description": (
                            "Optioneel: een beroepsklasse of -segment als code of naam, bijv. '08' of 'ICT beroepen', "
                            "'10' (Zorg en welzijn beroepen), '011' (Docenten). Een klasse geeft ook haar segmenten. "
                            "Zonder beroep: alle beroepen op het gekozen niveau."
                        ),
                    },
                    "niveau": {
                        "type": "string",
                        "enum": ["segment", "klasse"],
                        "description": (
                            "Optioneel, zonder beroep: 'segment' (standaard, de fijnste indeling) of 'klasse' (de "
                            "beroepsklassen)"
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_UWV_VACATURES,
            "description": (
                "Archief: UWV-vacatures per provincie of gemeente en beroepencluster op één peildatum in mei 2023 "
                "(UWV Open Match; UWV maakt deze reeks niet meer), optioneel voor één onderwijssector. Gebruik eerst "
                "get_vacatures (actueel, per provincie) of get_ontstane_vacatures (per beroep); deze tool alleen bij "
                "een vraag naar mei 2023, de oude momentopname of UWV-beroepenclusters. Elk resultaat begint met "
                "`archief` (peildatum en melding): noem die in het antwoord. Geen reeks, niet per instelling en "
                "zonder opleidingsniveau. Het resultaat heeft een data_key: de tabel met alle beroepenclusters "
                "(BEROEPENCLUSTER, VACATURES) voor query_data en create_plot."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "provincie": {
                        "type": "string",
                        "description": "Provincienaam, bijv. 'Utrecht', 'Noord-Holland'",
                    },
                    "sector": {
                        "type": "string",
                        "enum": sorted(SECTOR_CLUSTER_MAP),
                        "description": "Optioneel: de onderwijssector waarvan de beroepenclusters meetellen",
                    },
                    "gemeente": {
                        "type": "string",
                        "description": "Optioneel: een gemeente in die provincie, bijv. 'Amersfoort'",
                    },
                },
                "required": ["provincie"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": TOOL_GET_ROA_BENCHMARK,
            "description": (
                f"ROA (AIS 2030, {_ROA_EDITIE}): schoolverlaters ({_ROA_SIS}: werkloosheid, vast dienstverband, buiten de "
                "vakrichting; alleen landelijk) en de prognose tot 2030 (landelijk, of per arbeidsmarktregio "
                "of provincie), per opleidingsniveau mbo2-4, bachelor en master, of voor één ROA-categorie. "
                "Voor het mbo heeft ROA ook subsectoren (per regio) en opleidingstypen (alleen landelijk): kies de "
                "fijnste passende categorie en zeg nooit dat ROA die niet heeft. "
                "Voor hbo/wo-opleidingen: geef het DUO-onderdeel mee; dan ook de ROA-subsector (per regio) en de "
                "opleidingstypen (alleen landelijk), en wat niet te koppelen is. "
                "Niet per instelling. Het resultaat heeft een data_key: de tabel met elk cijfer als rij "
                "(ONDERDEEL, REGIO, OPLEIDING, INDICATOR, PERCENTAGE, AANTAL, TYPERING, PERC_WERKGELEGENHEID_TOT_2030, "
                "PERC_WERKGELEGENHEID_PER_JAAR) voor query_data en create_plot. De prognose geeft per regio ook de "
                "uitbreidingsvraag, de vervangingsvraag en de instroom van schoolverlaters als percentage van de "
                "werkgelegenheid (tot 2030 en per jaar; `eenheden` in het resultaat)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sector": {
                        "type": "string",
                        "description": (
                            "Optioneel: een ROA-categorie zoals de bron hem spelt. Voor Mbo2-4 een sector "
                            "('Mbo4 - techniek en ict'), subsector ('Mbo4 - handel, ondernemerschap, transport en "
                            "logistiek', ook per regio) of opleidingstype ('Mbo4 - verpleegkunde en medische ondersteuning', "
                            "alleen landelijk): kies de fijnste die past, met een regio de subsector. Voor bachelor en master een sector ('Master - zorg en onderwijs'). "
                            "Zonder sector: alle mbo/hbo/wo-niveaus."
                        ),
                    },
                    "regio": {
                        "type": "string",
                        "description": (
                            "Optioneel: een arbeidsmarktregio (bijv. 'Midden-Utrecht') of provincie (bijv. "
                            "'Utrecht'). Zonder regio: landelijk."
                        ),
                    },
                    "onderdeel": {
                        "type": "string",
                        "enum": ROA_ONDERDELEN,
                        "description": (
                            "Optioneel, bij een vraag over hbo/wo-opleidingen: het DUO-onderdeel (kolom ONDERDEEL "
                            "in de DUO-ho-data). Niet samen met sector."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
]

# Personeel van de universiteiten (WOPI, UNL; #936). Alleen in de toolset met de vlag ENABLE_WO_PERSONEEL (tools/beschikbaarheid.py):
# de bron staat aan op test en playground, uit op production (UNL heeft hergebruik niet schriftelijk bevestigd). De waarden van de enums staan in tools/wo_personeel.py.
SCHEMA_GET_WO_PERSONEEL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": TOOL_GET_WO_PERSONEEL,
        "description": (
            "Personeel in dienst van een universiteit of van alle 14 universiteiten samen (landelijk), uit het "
            "WOPI-bestand van Universiteiten van Nederland, peildatum 31 december. Standaard in fte en zonder het "
            "HOOP-gebied Gezondheid (gezo='excl'); gezo='incl' als de gebruiker erom vraagt, ook als hij in het "
            "formulier 'Met Gezondheid' koos. Bij gezo='excl' geeft de tool `met_gezo` (het totaal met Gezondheid en "
            "het verschil, uit code) of null met `met_gezo_reden`: zeg in de eerste alinea dat het totaal zonder "
            "Gezondheid is en hoeveel de variant met Gezondheid scheelt, of dat de bron die variant niet heeft. "
            "Gebruik dit bij elke vraag naar personeel, medewerkers, wetenschappelijk personeel, hoogleraren, "
            "promovendi of tijdelijke contracten van een universiteit, en ook bij zo'n vraag over een hogeschool of "
            "mbo-instelling: de tool zegt dan dat daarvoor geen open bron is. Neem de getallen, de eenheid, de "
            "peildatum, de GEZO-variant en de voorbehouden letterlijk over; reken niet zelf en noem fte nooit "
            "'medewerkers'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "instelling": {
                    "type": "string",
                    "description": "Naam, afkorting of BRIN-code van de instelling, of 'landelijk' (standaard).",
                },
                "jaar": {
                    "type": "integer",
                    "description": "Peiljaar (31 december van dat jaar). Weglaten: het nieuwste jaar.",
                },
                "reeks": {
                    "type": "boolean",
                    "description": "true: alle beschikbare jaren in plaats van één jaar.",
                },
                "uitsplitsing": {
                    "type": "string",
                    "enum": ["geen", "wp_obp", "functie", "vast_tijdelijk", "geslacht", "leeftijd"],
                    "description": (
                        "wp_obp (standaard bij fte): wetenschappelijk personeel en OBP naast het totaal; geen (alleen "
                        "het totaal; standaard bij personen); functie: hoogleraar, uhd, ud, docent, onderzoeker, "
                        "overig wp, promovendus, obp; vast_tijdelijk; geslacht: totaal en vrouwen; leeftijd: alleen "
                        "met eenheid 'personen'."
                    ),
                },
                "eenheid": {
                    "type": "string",
                    "enum": ["fte", "personen"],
                    "description": "fte (standaard) of personen (alleen totaal, per leeftijd of per geslacht).",
                },
                "gezo": {
                    "type": "string",
                    "enum": ["excl", "incl"],
                    "description": (
                        "excl (standaard): zonder het HOOP-gebied Gezondheid; incl op verzoek, ook als het formulier "
                        "'Met Gezondheid' koos."
                    ),
                },
            },
            "required": [],
        },
    },
}
if beschikbaarheid.wo_personeel():
    TOOL_SCHEMAS.append(SCHEMA_GET_WO_PERSONEEL)

# De Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (#957). Alleen in de toolset waar de sleutel
# STUDIEKEUZEDATABASE_API_KEY staat (tools/beschikbaarheid.py): test en playground. De weergaven staan in
# tools/studiekeuze.py.
SCHEMA_GET_STUDIEKEUZE: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": TOOL_GET_STUDIEKEUZE,
        "description": (
            "Opleidingen van hogescholen en universiteiten (hbo en wo) uit de Studiekeuzedatabase van het Landelijk "
            "Centrum Studiekeuze (de data achter Studiekeuze123). Gebruik dit bij vragen naar het oordeel van "
            "studenten (NSE) over een opleiding, doorstroom naar jaar 2, diplomarendement, numerus fixus en "
            "capaciteit, de toelatingseisen (welk havo- of vwo-profiel, mbo), het salaris en de baankansen van "
            "afgestudeerden van een studie, en de doorstroom van mbo-4 naar hbo of van bachelor naar master. "
            "Weergaven: 'opleidingen' (per opleiding van een instelling en per vorm, met het landelijke oordeel van "
            "dezelfde studie ernaast), 'studie' (één landelijke studie, met arbeidsmarkt), 'toelating', "
            "'numerus_fixus', 'doorstroom_mbo_hbo', 'doorstroom_bachelor_master', 'vergelijking' (alle aanbieders "
            "van één studie, per opleiding de eigen naast de landelijke waarde; geen rangorde). Niet voor aantallen "
            "studenten of eerstejaars (DUO), collegegeld of accreditatie. Geen mbo-opleidingen. Neem de getallen en de voorbehouden "
            "letterlijk over, reken niet zelf, en noem de bronregel: die vermelding van LCSK is verplicht."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "weergave": {
                    "type": "string",
                    "enum": [
                        "opleidingen",
                        "studie",
                        "toelating",
                        "numerus_fixus",
                        "doorstroom_mbo_hbo",
                        "doorstroom_bachelor_master",
                        "vergelijking",
                    ],
                    "description": (
                        "opleidingen (standaard), studie, toelating, numerus_fixus, doorstroom_mbo_hbo, "
                        "doorstroom_bachelor_master of vergelijking (alle aanbieders van één studie, per opleiding de "
                        "eigen naast de landelijke waarde; geen rangorde)."
                    ),
                },
                "instelling": {
                    "type": "string",
                    "description": "Naam, afkorting of BRIN-code van een hogeschool of universiteit. Weglaten: alle instellingen.",
                },
                "opleiding": {
                    "type": "string",
                    "description": (
                        "Naam of CROHO-code van de opleiding; een naam zoekt op woordbegin ('ict' vindt 'HBO-ICT', "
                        "niet 'Conflict') en wordt de landelijke studie waar hij bij hoort, met alle aanbieders. Bij "
                        "'studie', 'vergelijking' en de doorstroom de naam of studiecode van de landelijke studie."
                    ),
                },
                "soort_ho": {"type": "string", "enum": ["hbo", "wo"], "description": "Alleen hbo of alleen wo."},
                "graad": {
                    "type": "string",
                    "enum": ["bachelor", "master", "associate degree"],
                    "description": "Alleen deze graad.",
                },
                "vorm": {
                    "type": "string",
                    "enum": ["voltijd", "deeltijd", "duaal"],
                    "description": "Alleen deze vorm. Weglaten: alle vormen, elk een eigen rij.",
                },
                "plaats": {
                    "type": "string",
                    "description": (
                        "Bij opleidingen: alleen opleidingen met een vestiging in deze plaats (bezoekadres), van alle "
                        "instellingen. Koos de gebruiker 'Opleidingen met een vestiging in <plaats> (alle "
                        "instellingen)', zet die plaats hier en laat instelling weg; numerus fixus in een plaats: "
                        "weergave opleidingen met alleen_numerus_fixus."
                    ),
                },
                "mbo_opleiding": {
                    "type": "string",
                    "description": "Bij doorstroom_mbo_hbo: naam (op woordbegin) of beroep_id van de mbo-4-opleiding.",
                },
                "alleen_numerus_fixus": {
                    "type": "boolean",
                    "description": "Bij opleidingen: alleen opleidingen met een numerus fixus.",
                },
                "sorteer": {
                    "type": "string",
                    "enum": ["naam", "oordeel", "doorstroom_jaar2"],
                    "description": "Bij opleidingen: op naam (standaard) of aflopend op dit cijfer (een rangorde).",
                },
            },
            "required": [],
        },
    },
}
if beschikbaarheid.studiekeuze():
    TOOL_SCHEMAS.append(SCHEMA_GET_STUDIEKEUZE)
