### Grafieken passen in hun kader: rapport, pdf, Word en de chat op een telefoon (#1549)
- Een lange grafiektitel breekt in het rapport nu altijd af op de breedte van de grafiek, ook op een breed scherm, in
  de pdf en in de grafiekafbeelding van "Download als Word"; hij liep daar rechts uit de figuur. Een titel die gelijk
  is aan de kop boven de grafiek valt weg, zoals eerder (#1503).
- Bij afdrukken krijgt elke grafiek de breedte van haar kader in plaats van 680 px; ze stak 52 px rechts uit. Na het
  afdrukken krijgt het scherm zijn eigen breedte terug (#1505).
- Een lijngrafiek met meer dan één reeks met waardelabels tekent die labels in het rapport, de pdf en Word niet meer:
  de labels van de reeksen lagen over elkaar. De waarden blijven in de hover; één reeks houdt haar labels (#1504).
- Op een telefoon breekt de chat lange namen in een liggende staafgrafiek af, met dezelfde code als het rapport, zodat
  ze binnen de grafiek blijven en het plotvlak minstens 140 px breed is; de figuur wordt hoger voor de extra regels en
  de tik toont de volle naam. Breder dan 600 px verandert er niets (#1516).
