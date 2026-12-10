### Chat: een afgekapt getal of de cijfers achter de punt dekken geen getal meer (#1563)
- De getalcontrole leest een decimaal in de opgehaalde data als één getal. Bij 26.341,5 is alleen de afronding half
  naar boven (26.342) gedekt, niet het afgekapte 26.341; de cijfers achter de punt (123.456 bij 0,123456, 4.567 bij
  12,4567) zijn geen bewijs meer. Een heel getal en een decimaal met alleen nullen (26.341,0) blijven gedekt.
