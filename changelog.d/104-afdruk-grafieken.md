### Dashboards: afgedrukte grafieken passen op de pagina (#1412)
- Een dashboard dat vanuit een breed venster werd afgedrukt of als pdf bewaard, kapte de grafieken rechts af: Chart.js
  hield de schermbreedte aan (1350 px tegen ~718 px op A4). Bij afdrukken worden de grafieken nu op paginabreedte
  geschaald, in hun eigen verhouding, en daarna weer op schermmaat gezet.
