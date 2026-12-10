import { useMemo } from 'react'
import {
  useRegioDashboardData, useRendementDashboardData,
  DashboardShell, Kort, KortKop, SectionHeader, RegioBadges, DashboardSources, KaartSection,
  bronnenVan, bronBadge,
  useRegioComputed, useDarkMode,
  buildMarktaandeelData, buildGroeiRankingData,
  buildMarktaandeelTrendData, buildInstroomRatioData,
  buildSectorTrendData, buildLeerwegenData, buildDiplomaVerhoudingData,
  DemografieKpis, DiplomeringKpis, gediplomeerdenNoot, diplomaRatio, SECTOR_LABELS,
  BenchmarkLineChart, PeerLinesChart,
  MarktaandeelChart, GroeiRankingChart,
  MarktaandeelTrendChart, InstroomRatioChart,
  PeersTable, SectorTrendChart, LeerwegenChart, HoofdgroepenChart,
  DiplomaVerhoudingChart, NietGeladen, DeelLading, gatenVan,
  perJaar, OndergrensNoot,
  DashboardSamenvatting, Inhoudsopgave, SECTIE, samenvattingMijnInstelling,
} from '../shared/index'
import { useFinancienDashboardData, usePersoneelDashboardData } from '../shared/hooks'
import { jaarLabel } from '../../../schooljaar'
import { useBronAan } from '../../../bronnenAan'

// Van /api/dashboard/regio toont dit dashboard de DUO-onderdelen en -bronnen; de vacatures (CBS) en ROA staan op het
// arbeidsmarktdashboard.
// UNL is WOPI, van het personeel (#936).
const REGIO_BRONNEN = ['DUO', 'UNL']
import { RendementSection, DIPLOMA_COHORTEN } from './rendement-section'
import { GenderSection, heeftGender } from './gender-section'
import { Kerncijfers } from './kerncijfers'
import { FinancienSection, toontFinancien, TITEL as FINANCIEN } from './financien-section'
import { PersoneelSection, toontPersoneel, TITEL as PERSONEEL } from './personeel-section'

// De koppen van de hoofdsecties, voor de koppen zelf en voor de inhoudsopgave (#1507).
const INSTROOM = 'Instroom en demografie'
const DIPLOMERING = 'Diplomering'
const SECTOREN = 'Sectoren'
const GENDER = 'Gender en diversiteit'

// `sector`: het niveau van de instelling uit /api/instellingen (DashboardPage), of null als de lijst haar niet kent.
export function InlineDashboardMijnInstelling({ instelling, sector = null }) {
  const { data, loading, error, opnieuw } = useRegioDashboardData(instelling)
  const rendement = useRendementDashboardData(instelling)
  const rendData = rendement.data
  // De financiën en het personeel alleen waar hun bron hier antwoord geeft (/api/config, #935, #936): anders bestaat
  // het eindpunt niet en vraagt de pagina niets op.
  const financienAan = useBronAan('financien')
  // Het personeel bestaat alleen voor wo (#973): bij een bekende hogeschool of mbo-instelling geen verzoek en geen
  // laadvlak. Kent de lijst de instelling niet, dan beslist de server, en verdwijnt de kaart na het antwoord.
  const personeelAan = useBronAan('wo_personeel') && (sector == null || sector === 'wo')
  const financien = useFinancienDashboardData(financienAan ? instelling : null)
  const personeel = usePersoneelDashboardData(personeelAan ? instelling : null)
  const ladingen = [data, rendData, financien.data, personeel.data]
  const gaten = gatenVan(ladingen, REGIO_BRONNEN)
  const bronnen = bronnenVan(ladingen, REGIO_BRONNEN)
  const allesOpnieuw = () => { opnieuw(); rendement.opnieuw(); financien.opnieuw(); personeel.opnieuw() }
  const c = useRegioComputed(data, instelling)
  const dark = useDarkMode()

  const {
    marktData, marktTrendData, groeiData, ratioData, sectorTrendData, leerwegenData, verhoudingData, ratio,
  } = useMemo(() => ({
    marktData: buildMarktaandeelData(data, instelling, c.dark),
    marktTrendData: buildMarktaandeelTrendData(data),
    groeiData: buildGroeiRankingData(data, instelling, c.dark),
    ratioData: buildInstroomRatioData(data),
    sectorTrendData: buildSectorTrendData(data?.sectoren_trend, data?.perioden?.ingeschrevenen),
    leerwegenData: buildLeerwegenData(data?.leerwegen, data?.perioden?.ingeschrevenen),
    verhoudingData: buildDiplomaVerhoudingData(data, instelling, c.dark),
    ratio: diplomaRatio(data),
  }), [data, instelling, c.dark])

  const bm = c.bm || {}
  // Onderdrukte cellen per reeks en jaar (#902): een getal daarover is "ten minste".
  const od = data?.onderdrukt || {}
  const bmOd = bm.onderdrukt || {}
  // Loopt de diplomareeks achter op de ingeschrevenen (hbo/wo), dan zegt de pagina tot wanneer DUO publiceert (#927).
  const { perioden } = c
  const diplNoot = gediplomeerdenNoot({ diplJaar: c.lastDipl?.[0], ingesJaar: c.lastInges?.[0], perioden })
  // Het startjaar van de groei als schooljaar of diplomajaar, naar de reeks (#904).
  const vanaf = sleutel => startjaar => (startjaar != null ? `% verandering ten opzichte van ${jaarLabel(startjaar, perioden[sleutel])}` : '% verandering')
  const noot = (sleutel, label) => [
    { label, onderdrukt: od[sleutel] },
    { label: `${label} ${c.bmZin}`, onderdrukt: bmOd[sleutel] },
  ]
  const sectorNoot = Object.entries(od.sectoren_trend || {}).map(([s, onderdrukt]) => ({ label: SECTOR_LABELS[s] || s, onderdrukt }))
  // Een grafiek belooft de vergelijking met het gemiddelde alleen als dat er is (#951: bij het mbo stond bij
  // "Gediplomeerden per jaar" alleen de eigen lijn).
  const tegen = sleutel => (bm[sleutel] && Object.keys(bm[sleutel]).length ? `eigen instelling tegenover ${c.bmZin}` : 'eigen instelling; geen gemiddelde van de vergelijkingsgroep')
  const samenvatting = useMemo(() => samenvattingMijnInstelling(data, instelling), [data, instelling])
  // De inhoudsopgave (#1507): de hoofdsecties die renderen. Financiën en personeel laden apart; hun link komt erbij
  // zodra hun kop er staat.
  const sectorenData = Boolean(sectorTrendData || leerwegenData || Object.keys(data?.ingeschrevenen_per_hoofdgroep || {}).length)
  const secties = [
    { id: SECTIE.kerncijfers, titel: 'Kerncijfers' },
    { id: SECTIE.instroom, titel: INSTROOM },
    { id: SECTIE.diplomering, titel: DIPLOMERING },
    { id: SECTIE.sectoren, titel: SECTOREN, toon: sectorenData },
    { id: SECTIE.gender, titel: GENDER, toon: heeftGender(data) },
    { id: SECTIE.financien, titel: FINANCIEN, toon: financienAan && toontFinancien(financien.data) },
    { id: SECTIE.personeel, titel: PERSONEEL, toon: personeelAan && toontPersoneel(personeel.data) },
  ]

  return (
    <DashboardShell instelling={instelling} loading={loading} data={data} error={error} onOpnieuw={opnieuw}>
      <div className="dashboard-content" style={{ padding: 24 }}>
        <RegioBadges instelling={instelling} provincie={data?.provincie} herkomst={data?.provincie_herkomst} arbeidsmarktregio={data?.arbeidsmarktregio} bron={bronBadge(bronnen)} />
        <NietGeladen onderdelen={gaten} onOpnieuw={allesOpnieuw} />
        <DashboardSamenvatting zinnen={samenvatting} />
        <Inhoudsopgave secties={secties} />

        {/* ── Kerncijfers ── eerst, zodat ze op het eerste scherm en vooraan op papier staan (#1078). De korte afdruk
            (#1540) houdt de kerncijfers en de vier trendgrafieken, twee aan twee onder één kop, met hun ondergrensnoten. */}
        <Kort><Kerncijfers data={data} instelling={instelling} c={c} sectieId={SECTIE.kerncijfers} /></Kort>

        <KaartSection figureJson={data?.kaart_figure_json} landelijk={c.landelijk} />

        {/* ── Instroom en demografie ── de eigen ingeschrevenen, eerstejaars en gediplomeerden staan alleen in de
            Kerncijfers (#1509); hier het totaal, het geslacht en de grafieken. */}
        <SectionHeader id={SECTIE.instroom} title={INSTROOM} subtitle="Ingeschrevenen, eerstejaars en de vergelijking met andere instellingen" />
        <DemografieKpis
          {...c}
          instelling={instelling}
          regioType={bm.regio_type}
          populatie={bm.populatie}
          nPeers={perJaar(bm.n_totaal_regio, c.totaalRegioJaar) ?? bm.n_instellingen}
          laatsteJaar={data?.laatste_jaar}
          onderdrukt={od.ingeschrevenen}
          bmOnderdrukt={bmOd.totaal_regio}
        />
        <KortKop title="Trends" subtitle="Ingeschrevenen, eerstejaars, marktaandeel en gediplomeerden per jaar" />
        <Kort naast><OndergrensNoot reeksen={[...noot('ingeschrevenen', 'Ingeschrevenen'), { label: c.landelijk ? 'Landelijk totaal' : 'Regiototaal', onderdrukt: bmOd.totaal_regio }]} /></Kort>
        <PeersTable data={data} instelling={instelling} dark={c.dark} />
        <Kort naast>
          <PeerLinesChart
            title="Ingeschrevenen per jaar"
            subtitle={start => (c.hasPeers ? `${vanaf('ingeschrevenen')(start)} — ${instelling} (dikke lijn) tegenover de andere ${bm.populatie}` : `${vanaf('ingeschrevenen')(start)} — eigen instelling tegenover ${c.bmZin}`)}
            data={c.ingesLineData}
            opts={c.hasPeers ? c.peerOpts : c.indexOpts}
          />
          <OndergrensNoot reeksen={noot('eerstejaars', 'Eerstejaars')} />
          <BenchmarkLineChart title="Eerstejaars instroom per jaar" subtitle={start => `${vanaf('eerstejaars')(start)} — ${tegen('eerstejaars')}`} data={c.ejLineData} indexOpts={c.indexOpts} />
        </Kort>
        <MarktaandeelChart data={marktData} dark={c.dark} landelijk={c.landelijk} />
        <Kort naast><MarktaandeelTrendChart data={marktTrendData} dark={c.dark} landelijk={c.landelijk} /></Kort>
        <GroeiRankingChart data={groeiData} dark={c.dark} />
        <InstroomRatioChart data={ratioData} dark={c.dark} type={data?.type} />

        {/* ── Diplomering en rendement ── */}
        <SectionHeader id={SECTIE.diplomering} title={DIPLOMERING} subtitle={`Gediplomeerden per jaar, vergeleken met ${bm.populatie || 'de vergelijkingsgroep'}`} />
        <DiplomeringKpis ratio={ratio} perioden={perioden} />
        <Kort naast>
          <OndergrensNoot reeksen={noot('gediplomeerden', 'Gediplomeerden')} />
          <BenchmarkLineChart title="Gediplomeerden per jaar" subtitle={start => `${vanaf('gediplomeerden')(start)} — ${tegen('gediplomeerden')}${diplNoot ? `. ${diplNoot}` : ''}`} data={c.diplLineData} indexOpts={c.indexOpts} />
        </Kort>
        <DiplomaVerhoudingChart data={verhoudingData} dark={c.dark} />

        <DeelLading titel={DIPLOMA_COHORTEN} loading={rendement.loading} error={rendement.error} onOpnieuw={rendement.opnieuw} hoogte={320}>
          <RendementSection data={rendData} instelling={instelling} dark={dark} />
        </DeelLading>

        {/* ── Sectoren ── */}
        <SectionHeader id={SECTIE.sectoren} title={SECTOREN} subtitle="Verdeling en trend per onderdeel" />
        <SectorTrendChart data={sectorTrendData} dark={c.dark} />
        <LeerwegenChart data={leerwegenData} dark={c.dark} />
        <HoofdgroepenChart perHoofdgroep={data?.ingeschrevenen_per_hoofdgroep} jaar={data?.ingeschrevenen_per_hoofdgroep_jaar} soort={perioden.ingeschrevenen} onderdrukt={od.ingeschrevenen_per_hoofdgroep} dark={c.dark} />
        <OndergrensNoot reeksen={sectorNoot} />

        {/* ── Gender en diversiteit ── */}
        <GenderSection data={data} instelling={instelling} dark={dark} sectieId={SECTIE.gender} />

        {/* ── Bestuur en personeel ── */}
        {financienAan && (
          <DeelLading titel="Financiën van het bestuur" loading={financien.loading} error={financien.error} onOpnieuw={financien.opnieuw} hoogte={320}>
            <FinancienSection data={financien.data} dark={dark} sectieId={SECTIE.financien} />
          </DeelLading>
        )}
        {personeelAan && (
          <DeelLading titel="Personeel" loading={personeel.loading} error={personeel.error} onOpnieuw={personeel.opnieuw} hoogte={260}>
            <PersoneelSection data={personeel.data} dark={dark} sectieId={SECTIE.personeel} />
          </DeelLading>
        )}

        <DashboardSources sources={bronnen} bestandskeuze={data?.bestandskeuze} />
      </div>
    </DashboardShell>
  )
}
