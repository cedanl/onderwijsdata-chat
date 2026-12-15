// De naam van het product, één keer (#1183, besluit 26-11-2026): tabtitels, rapport (kop, metaregel, voet), Word,
// Markdown, de dashboardkop, de voet van de homepage en de citeerregel lezen hem hier. Gelijk aan `title` in CITATION.cff
// en aan core/productnaam.py (tests/test_productnaam.py, productnaam.test.js).
export const PRODUCTNAAM = 'openEDUdata+'

// AI Act art. 50 (docs/compliance/ai-act-art-50.md). De melding staat in de lege chat, vóór de eerste vraag, ook op
// een telefoon. `AI_VELD` is de naam van de machine-leesbare markering, gelijk aan core/ai_markering.py: de chat-API
// zet hem op modeltekst, de HTML- en Markdown-export van het rapport zetten hem hier.
export const AI_MELDING = 'Je praat met een AI-assistent. Een AI-model schrijft de antwoorden: controleer ze aan de bronnen.'
export const AI_VELD = 'ai_generated'

// Het vaste openbare adres van de code (#1544), voor laag 2 van de citeertekst (citeerregel.js): met `/tree/<commit>`
// wijst het naar de code die het antwoord maakte. Gelijk aan `repository-code` in CITATION.cff (citeerregel.test.js).
// Geen adres van de omgeving: test en playground wisselen van URL, en een gesprek is niet openbaar.
export const REPOSITORY_URL = 'https://github.com/cedanl/onderwijsdata-chat'

// ─── localStorage / sessionStorage keys ─────────────────────────────────────
export const STORAGE_WORKBOOKS = 'edudata_workbooks'
export const STORAGE_CONVERSATIONS = 'openEDUdata_conversations'
export const STORAGE_SETTINGS = 'openEDUdata_settings'
export const STORAGE_ONBOARDED = 'openEDUdata_onboarded'
export const STORAGE_TOKEN = 'edudata_token'
export const STORAGE_DC_MESSAGES = 'edudata_dc_messages'
export const STORAGE_DC_FIGURES = 'edudata_dc_figures'
export const STORAGE_CURRENT_CHAT = 'openEDUdata_current_chat'
export const STORAGE_MODEL = 'openEDUdata_model'
export const STORAGE_USERINFO = 'userInfo'
export const STORAGE_RECENT = 'openEDUdata_recent'
export const STORAGE_SAVED_CHAT = 'openEDUdata_opgeslagen'
export const STORAGE_VOORGEVULDE_VRAAG = 'openEDUdata_voorgevulde_vraag'
export const STORAGE_TE_VERWIJDEREN = 'openEDUdata_te_verwijderen'
export const STORAGE_GEAVANCEERD = 'openEDUdata_geavanceerd'
export const STORAGE_CONCEPTEN = 'openEDUdata_concepten'

// What the previous user of this browser left behind: wiped on logout, login, SRAM landing
// and session end (#498). Every STORAGE_* key is in exactly one of these two lists; a test
// fails on a new key that is in neither, so it cannot be forgotten.
export const SESSION_DATA_KEYS = [
  STORAGE_CONVERSATIONS,
  STORAGE_CURRENT_CHAT,
  STORAGE_SAVED_CHAT, // which open conversation the server has (#635): goes with the conversation it describes
  STORAGE_TE_VERWIJDEREN, // ids of deletes the server has not confirmed (#801): logout sends them first, with its own token
  STORAGE_WORKBOOKS,
  STORAGE_CONCEPTEN, // unsent drafts per conversation id (#1623): the user's own text, so it goes with the account (#498)
  // The chat of the dashboard builder, gone since #765: a browser that used it still holds its messages and figures.
  STORAGE_DC_MESSAGES,
  STORAGE_DC_FIGURES,
]

export const NOT_SESSION_DATA_KEYS = [
  STORAGE_SETTINGS,   // the profile: logout removes it itself, a fresh login keeps it (onboarding reads it)
  STORAGE_ONBOARDED,  // goes together with the profile above
  STORAGE_TOKEN,      // the login itself: clearToken removes it, together with the cached userInfo
  STORAGE_MODEL,      // a model id, a device preference without user data: stays on logout
  STORAGE_USERINFO,   // the cached user info of the login: clearToken removes it together with the token
  STORAGE_RECENT,     // only IDs, no titles; shown only for conversations and reports of the account logged in (#603); "Verwijder al mijn gegevens" empties it (#1115)
  STORAGE_VOORGEVULDE_VRAAG, // sessionStorage: a question from a link (#709) has to outlive the login; the chat takes it once
  STORAGE_GEAVANCEERD, // "Geavanceerd" without a login only (#1269): with one the server keeps it per account; logout removes it with the profile
]

// ─── Shared color palette ────────────────────────────────────────────────────
// Het ene palet van de dashboards (#905). Middentonen: elke kleur haalt 3:1 (WCAG 1.4.11, niet-tekst) tegen de kaart in
// beide thema's, wit (#FFFFFF) en het donkere --white (#1A1F2E), dus een reeks houdt in elk thema dezelfde kleur.
// Niet voor tekst: daarvoor is 4,5:1 nodig (oordeelKleur in chart-opts.js). dashboardKleuren.test.js rekent het na.
export const CHART_COLORS = ['#3B82F6', '#0D9488', '#D97706', '#EF4444', '#8B5CF6', '#16A34A', '#EC4899', '#0891B2', '#EA580C', '#65A30D']

export const COLOR_EIGEN = CHART_COLORS[0]
export const COLOR_DIPLOM = '#0D9488'
export const COLOR_EERSTEJAARS = CHART_COLORS[5]

// ─── Magic numbers ───────────────────────────────────────────────────────────
export const MAX_CONVERSATIONS = 15
export const MIN_RESPONSE_LENGTH = 150
export const MAX_TEXTAREA_HEIGHT = 120
export const DEFAULT_INSTELLING = 'Hogeschool Utrecht'

// ─── Chat context limits ──────────────────────────────────────────────────────
// Fallbacks only (#789): the server publishes core/config.py MAX_HISTORY (messages the model sees) and
// MAX_CHAT_TURNS (questions per conversation, MAX_HISTORY // 2) via /api/config. Equal to the backend defaults.
export const MAX_HISTORY = 40
export const MAX_CHAT_TURNS = 20
// Characters per new chat message (#481). Fallback only: the server publishes the real value of
// core/config.py MAX_MESSAGE_CHARS via /api/config (#501). Equals the backend default.
export const MAX_MESSAGE_CHARS = 4000
// Characters of general feedback (#600). A code constant on both sides, not a setting: it must equal
// core/algemene_feedback.py MAX_TEKST, and a test checks that (#789).
export const MAX_FEEDBACK_CHARS = 2000

// ─── Suggested questions ──────────────────────────────────────────────────────
// Each question must be answerable with the connected sources (#446): vacancies are a UWV
// snapshot per province (mei 2023), the ROA forecast is national, and ho dropout exists only
// nationally, in the CBS cohort tables (CH-43). No source links graduates to jobs.
// What the sources hold differs per sector (#447): only mbo files have the students' place of
// residence (woongemeente per instelling), and a university is usually the whole wo of its
// province. `sectoren` lists where a question holds; without a known sector only the
// questions that hold everywhere show.
// One question per subject (CH-43): where the sectors differ, `{variant}` in `tekst` takes the
// text for the sector from `varianten`, or `standaard` when the sector is unknown.
// `profiel: true` needs an institution in the profile; `profiel: false` shows only without one,
// so a demo never asks about "onze instelling" the chat does not know (CH-42, #465).
export const SECTOREN = ['mbo', 'hbo', 'wo']

const ANDERE_INSTELLINGEN = {
  mbo: 'de andere mbo-instellingen in mijn provincie',
  hbo: 'de andere hogescholen in mijn provincie',
  wo: 'de andere universiteiten',
  standaard: 'de andere instellingen in mijn provincie',
}

export const SUGGESTED = [
  {
    category: 'Arbeidsmarktmatch',
    questions: [
      { tekst: 'Hoe verhoudt het diploma-aanbod van onze instelling per sector zich tot de UWV-vacatures in mijn provincie (mei 2023)?', sectoren: SECTOREN, profiel: true },
      {
        tekst: 'Wat is volgens de landelijke ROA-prognose het arbeidsmarktperspectief van {variant}?',
        sectoren: SECTOREN,
        profiel: true,
        varianten: { mbo: 'de brede sectoren in ons onderwijsaanbod', hbo: 'de brede sectoren in ons onderwijsaanbod', wo: 'masterafgestudeerden', standaard: 'de brede sectoren in ons onderwijsaanbod' },
      },
      { tekst: 'Voor welke sectoren stonden per provincie de meeste UWV-vacatures open (mei 2023)?', sectoren: SECTOREN, profiel: false },
      { tekst: 'Wat is volgens de landelijke ROA-prognose het arbeidsmarktperspectief per brede sector in het mbo en hbo?', sectoren: SECTOREN, profiel: false },
    ],
  },
  {
    category: 'Rendement en diplomering',
    questions: [
      { tekst: 'Hoe heeft het aantal gediplomeerden van onze instelling zich de afgelopen jaren ontwikkeld?', sectoren: SECTOREN, profiel: true },
      { tekst: 'Hoeveel gediplomeerden levert onze instelling af ten opzichte van {variant}?', sectoren: SECTOREN, profiel: true, varianten: ANDERE_INSTELLINGEN },
      { tekst: 'Hoe groot is landelijk gezien het uitvalrisico in ons onderwijsaanbod?', sectoren: ['mbo'], profiel: true },
      {
        tekst: 'Welk deel van de {variant}-instromers heeft na vijf jaar een diploma (CBS-cohorten)?',
        sectoren: SECTOREN,
        varianten: { mbo: 'mbo', hbo: 'hbo', wo: 'wo', standaard: 'mbo-, hbo- en wo' },
      },
    ],
  },
  {
    category: 'Groei en instroom',
    questions: [
      { tekst: 'Hoe heeft het aantal inschrijvingen bij onze instelling zich de afgelopen vijf jaar ontwikkeld?', sectoren: SECTOREN, profiel: true },
      {
        tekst: 'Groeit de instroom bij ons sneller dan {variant}?',
        sectoren: SECTOREN,
        profiel: true,
        varianten: { mbo: 'het gemiddelde in mijn provincie', hbo: 'het gemiddelde in mijn provincie', wo: 'in het wo als geheel', standaard: 'het gemiddelde in mijn provincie' },
      },
      {
        tekst: 'Welke van {variant} bieden opleidingen in dezelfde sectoren aan als onze instelling?',
        sectoren: SECTOREN,
        profiel: true,
        varianten: ANDERE_INSTELLINGEN,
      },
      { tekst: 'Uit welke woongemeenten komen de studenten van onze instelling, en welke andere mbo-instellingen hebben studenten uit dezelfde gemeenten?', sectoren: ['mbo'], profiel: true },
      { tekst: 'Hoe heeft het aantal studenten in het mbo, hbo en wo zich landelijk ontwikkeld in de afgelopen vijf jaar?', sectoren: SECTOREN, profiel: false },
    ],
  },
  {
    category: 'Regionale context',
    questions: [
      {
        tekst: 'Hoe verandert het aantal {variant}?',
        sectoren: ['mbo', 'hbo'],
        profiel: true,
        varianten: { mbo: 'mbo-studenten dat in mijn provincie woont', hbo: 'hbo-studenten bij de hogescholen in mijn provincie' },
      },
      { tekst: 'In welke provincies wonen de meeste mbo-studenten, en hoe verandert dat?', sectoren: SECTOREN, profiel: false },
    ],
  },
  {
    // `bron`: alleen waar die bron hier antwoord geeft (/api/config `bronnen`, tools/beschikbaarheid.py, #956). De
    // financiën gaan over het bestuur van een mbo-, hbo- of wo-instelling; WOPI heeft alleen de universiteiten.
    category: 'Financiën en personeel',
    questions: [
      { tekst: 'Hoe staat onze instelling er financieel voor?', sectoren: SECTOREN, profiel: true, bron: 'financien' },
      { tekst: 'Hoe verhoudt de solvabiliteit van onze instelling zich tot de sector?', sectoren: SECTOREN, profiel: true, bron: 'financien' },
      { tekst: 'Hoeveel fte wetenschappelijk personeel heeft onze instelling?', sectoren: ['wo'], profiel: true, bron: 'wo_personeel' },
      { tekst: 'Wat is het aandeel vrouwen onder het personeel van onze instelling?', sectoren: ['wo'], profiel: true, bron: 'wo_personeel' },
    ],
  },
  {
    // De Studiekeuzedatabase van LCSK (#957): alleen waar de sleutel staat (bron `studiekeuze`, test en playground).
    // get_studiekeuze (tools/studiekeuze.py) kent alleen hogescholen en universiteiten en geeft geen aantallen
    // studenten. Met een profiel vraagt een hogeschool of universiteit naar haar eigen opleidingen (oordeel naast
    // landelijk, numerus fixus, toelating); de bron heeft geen mbo-instellingen, dus een mbo-instelling krijgt een
    // doorstroomvraag over een mbo-opleiding, zonder "onze instelling". Zonder profiel algemene vragen zonder vaste
    // instellingsnaam, voor elke sector.
    category: 'Studiekeuze',
    questions: [
      { tekst: 'Hoe tevreden zijn studenten over de opleidingen van onze instelling, vergeleken met landelijk?', sectoren: ['hbo', 'wo'], profiel: true, bron: 'studiekeuze' },
      { tekst: 'Welke opleidingen van onze instelling hebben een numerus fixus, en hoeveel plaatsen zijn er?', sectoren: ['hbo', 'wo'], profiel: true, bron: 'studiekeuze' },
      {
        tekst: 'Welke {variant} toegang tot de opleidingen van onze instelling?',
        sectoren: ['hbo', 'wo'],
        profiel: true,
        bron: 'studiekeuze',
        varianten: { hbo: 'vooropleidingen (havo, vwo of mbo) geven', wo: 'vwo-profielen geven' },
      },
      { tekst: 'Naar welke hbo-opleidingen stromen gediplomeerden van de mbo-opleiding Software Developer het vaakst door?', sectoren: ['mbo'], profiel: true, bron: 'studiekeuze' },
      { tekst: 'Welke voltijd ICT-opleiding heeft het hoogste oordeel van studenten?', sectoren: SECTOREN, profiel: false, bron: 'studiekeuze' },
      { tekst: 'Welk profiel heb ik met havo nodig voor Verpleegkunde?', sectoren: SECTOREN, profiel: false, bron: 'studiekeuze' },
      { tekst: 'Naar welke hbo-opleidingen stromen mbo-verpleegkundigen door?', sectoren: SECTOREN, profiel: false, bron: 'studiekeuze' },
    ],
  },
]
