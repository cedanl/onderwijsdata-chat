// ─── Public barrel ───────────────────────────────────────────────────────────
// Explicit named exports keep the surface intentional and prevent private
// helpers from leaking when new symbols are added to submodules.

export { darkColors, buildIndexChartOpts, benchmarkColor, SECTOR_LABELS, sectorKleuren, oordeelKleur, horizontalBarOpts, staafHoogte, tellingAs, afgekapteAs } from './chart-opts'
export { Grafiek } from './grafiek'
export { buildSupplyDemandData, sortedEntries, yearOverYearDelta, buildPeerLinesData, buildPeerLinesOpts, buildBenchmarkLineData, groeiStartjaar, groeiPct } from './chart-builders'
export { fmt, fmtProcent } from './getal'
export { useDarkMode, dashboardFout, useRegioDashboardData, useNationaalDashboardData, useRendementDashboardData, useArbeidsmarktmatchDashboardData, useOpleidingenDashboardData, useRegioComputed } from './hooks'
export { DemografieKpis, DiplomeringKpis, JaarNoot, eerstejaarsNoot, gediplomeerdenNoot } from './kpis'
export { DashboardShell, DashboardSamenvatting, Kort, KortKop, NietGeladen, DeelLading, gatenVan, Sparkline, SectionHeader, ChartCard, RegioBadges, DashboardSources, POPULATIE_NATIONAAL, ROA_AIS, bronnenVan, bronBadge, roaEditie, roaSis } from './shell'
export { BenchmarkLineChart, PeerLinesChart, PeersTable } from './charts-peers'
export { buildMarktaandeelTrendData, buildInstroomRatioData, MarktaandeelTrendChart, InstroomRatioChart, buildMarktaandeelData, buildGroeiRankingData, MarktaandeelChart, GroeiRankingChart } from './charts-markt'
export { RoaSection, PrognoseSection, VacatureSection, heeftRoa, heeftPrognose, heeftVacatureaanbod, MatchVerhoudingChart, MatchWeggelaten, MATCH_OORDEEL, MATCH_LABELS, MATCH_GRAFIEK_VANAF, MATCH_KAP } from './charts-arbeidsmarkt'
export { VacatureBron, MatchDuiding, cbsBron, jarenTekst, ouderdomTekst, CBS_VACATURES } from './vacatures'
export { buildSectorTrendData, buildLeerwegenData, SectorTrendChart, HoofdgroepenChart, LeerwegenChart, LEERWEGEN_MBO } from './charts-sector'
export { buildDiplomaVerhoudingData, DiplomaVerhoudingChart } from './charts-diplomaverhouding'
export { diplomaRatio } from './diploma-ratio'
export { KaartSection } from './charts-kaart'
export { ONDERDRUKT_UITLEG, perJaar, isOndergrens, TenMinste, OndergrensNoot, OndergrensCategorieen, WeggelatenNoot } from './ondergrens'
export { Inhoudsopgave, SECTIE, MIN_SECTIES, zichtbareSecties, springNaar } from './inhoudsopgave'
export { indelingNationaal, studentenTekst, buildMarktaandeelPerSector, populatieTekst } from './landelijk'
export { samenvattingMijnInstelling, samenvattingNationaal, samenvattingArbeidsmarkt, samenvattingOpleidingen, MAX_ZINNEN } from './samenvatting'
