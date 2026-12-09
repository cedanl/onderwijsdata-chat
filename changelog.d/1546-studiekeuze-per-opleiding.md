### Studiekeuzedatabase: een opleiding naast alle aanbieders, zonder eigen rangorde (#1546)
- Een opleidingsnaam wordt bij `get_studiekeuze` de landelijke studie waar hij bij hoort: "Verpleegkunde" vindt nu ook
  de hogescholen die haar "Opleiding tot Verpleegkundige" noemen (dezelfde studiecode). Het resultaat zegt hoeveel rijen
  op de naam alleen pasten van het totaal; past de naam bij meer studies, dan kiest de gebruiker (#1484).
- Het aantal NSE-respondenten hoort alleen bij het NSE-oordeel: een rangorde op doorstroom vraagt er niet meer om, en
  het voorbehoud zegt dat het niets zegt over de omvang van het cohort of de zekerheid van doorstroom en rendement
  (#1487).
- Nieuwe weergave `vergelijking`: alle aanbieders van één studie op naam, per opleiding de eigen waarde naast de
  landelijke waarde van LCSK en het aantal aanbieders per vorm, zonder rang, top-lijst of gemiddelde. De systeemprompt
  verbiedt een eigen rangorde, top-lijst of gemiddelde op LCSK-cijfers, en `run_analysis` zet een melding bij een
  script dat dat op een tabel van de Studiekeuzedatabase toch doet. De verantwoording (art. 5) staat nu ook online op
  "Databronnen begrijpen" (#1486).
- Grafieken op cijfers uit de Studiekeuzedatabase hebben leesbare as- en legendatitels, zoals "Doorstroom naar jaar 2
  (%)" in plaats van `doorstroom_jaar2_pct` (#1517).
