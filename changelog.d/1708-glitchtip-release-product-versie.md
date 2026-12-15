### Beheer: GlitchTip-release met productnaam (#1708)
- Een melding en een tracing-transactie dragen als release nu `onderwijsdata-chat@<versie>` in plaats van alleen de
  versie, zodat de pagina Releases in GlitchTip de versies van verschillende producten uit elkaar houdt. De versie na de
  `@` blijft gelijk aan `/version`, ook zonder `APP_VERSION` (het ontwikkellabel).
- `docs/foutmeldingen-buiten-sdp.md` beschrijft de naamgeving `<product>@<versie>`. Oudere releases zonder productnaam
  blijven in GlitchTip als losse releases staan.
