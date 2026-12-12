// De stand van het tokenbudget (#1463), uit het event `usage` of `GET /api/usage` (#1462, docs/api.md). De server
// beslist over weigeren; dit is alleen wat de chat ervan laat zien.

// Vanaf deze percentages waarschuwt de chat; op 100 is het budget op.
export const DREMPEL_BIJNA = 80
export const DREMPEL_KRAP = 95
// Het element met de melding boven het invoerveld; de verstuurknop wijst ernaar als het budget op is.
export const VERBRUIK_MELDING_ID = 'verbruik-melding'

const geheel = v => Number.isInteger(v) && v >= 0
const procent = v => (geheel(v) ? Math.min(100, v) : null)

// De stand uit een event of antwoord, of null als er niets te tonen is (een gast, 204, een onbekende vorm).
export function verbruikUit(data) {
  if (!data || typeof data !== 'object') return null
  const { periode, percentage, vragen_over: vragenOver, reset, dag, maand, melding } = data
  if ((periode !== 'dag' && periode !== 'maand') || !geheel(percentage) || !geheel(vragenOver)) return null
  return {
    periode,
    percentage: Math.min(100, percentage),
    vragenOver,
    reset: typeof reset === 'string' ? reset : '',
    dag: procent(dag),
    maand: procent(maand),
    melding: typeof melding === 'string' && melding ? melding : null,
  }
}

// 'ok', 'bijna' (vanaf 80%), 'krap' (vanaf 95%) of 'op' (100%).
export function niveau(verbruik) {
  if (!verbruik) return 'ok'
  if (verbruik.percentage >= 100) return 'op'
  if (verbruik.percentage >= DREMPEL_KRAP) return 'krap'
  if (verbruik.percentage >= DREMPEL_BIJNA) return 'bijna'
  return 'ok'
}

const RANG = { ok: 0, bijna: 1, krap: 2, op: 3 }
export const rang = n => RANG[n] ?? 0

export const vragen = n => (n === 1 ? '1 vraag' : `${n} vragen`)
const budgetNaam = periode => (periode === 'maand' ? 'maandbudget' : 'dagbudget')
const binnen = periode => (periode === 'maand' ? 'deze maand' : 'vandaag')

// Wat een schermlezer bij de meter hoort: "62 procent van het dagbudget gebruikt, nog ongeveer 28 vragen".
export function ariaTekst(verbruik) {
  return `${verbruik.percentage} procent van het ${budgetNaam(verbruik.periode)} gebruikt, nog ongeveer ${vragen(verbruik.vragenOver)}`
}

// De waarschuwing vanaf 80%.
export function waarschuwing(verbruik) {
  return `Bijna op: nog ongeveer ${vragen(verbruik.vragenOver)} ${binnen(verbruik.periode)}. Zware vragen kosten meer.`
}

const NL_TIJD = new Intl.DateTimeFormat('nl-NL', { timeZone: 'Europe/Amsterdam', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const NL_DATUM = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Amsterdam', year: 'numeric', month: '2-digit', day: '2-digit' })

// Wanneer het dagbudget terugkomt, in Nederlandse tijd (#1673), zoals de server het zegt (core/tokenbudget.py,
// dag_vernieuwing): de dag wisselt om middernacht UTC, 01:00 in de winter en 02:00 in de zomer. "vandaag" als dat
// moment nog op de Nederlandse datum van nu valt (na middernacht, vóór 01:00), anders "morgen".
export function dagVernieuwing(nu = Date.now()) {
  const grens = new Date(nu)
  grens.setUTCHours(24, 0, 0, 0)
  const dag = NL_DATUM.format(grens) === NL_DATUM.format(nu) ? 'vandaag' : 'morgen'
  return `${dag} om ${NL_TIJD.format(grens)}`
}

const metHoofdletter = tekst => tekst.charAt(0).toUpperCase() + tekst.slice(1)

// De melding als het op is: die van de server (MELDING_DAG/MAAND), anders een eigen zin met dezelfde strekking.
export function opMelding(verbruik, nu = Date.now()) {
  if (verbruik.melding) return verbruik.melding
  return verbruik.periode === 'maand'
    ? `Je hebt het budget voor deze maand bereikt. Vanaf ${verbruik.reset || 'de 1e van de volgende maand'} kun je weer vragen stellen.`
    : `Je hebt het budget voor vandaag bereikt. ${metHoofdletter(vernieuwing(verbruik, nu))} kun je weer vragen stellen.`
}

// "morgen om 01:00", "vandaag om 01:00" of "op 1 januari". De server zegt het moment van de dag zelf; een oudere
// server zei alleen "morgen", en dan rekent de client het uit.
export function vernieuwing(verbruik, nu = Date.now()) {
  if (verbruik.periode === 'dag' || verbruik.reset === 'morgen') {
    return verbruik.reset && verbruik.reset !== 'morgen' ? verbruik.reset : dagVernieuwing(nu)
  }
  return verbruik.reset ? `op ${verbruik.reset}` : 'aan het begin van de volgende maand'
}

// Milliseconden tot net na de volgende middernacht UTC: dan begint een nieuwe dag (en soms maand) van het budget.
export function totNieuweDag(nu = Date.now()) {
  const morgen = new Date(nu)
  morgen.setUTCHours(24, 0, 5, 0)
  return morgen.getTime() - nu
}
