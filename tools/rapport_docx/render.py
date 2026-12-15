"""Het rapport als bewerkbaar Word-document (#1038): docxtpl vult templates/rapport.docx (Npuls-huisstijl).

Alle tekst komt uit het bewaarde rapport (uit_html.py) en is onvertrouwd (#634). Hij komt letterlijk in het document:
- autoescape staat aan, en `_letterlijk` (de finalize van Jinja) maakt van elke tekst XML-tekst: tekens die XML niet
  toestaat gaan eruit (docxtpl maakt van \\a en \\f anders een nieuwe alinea of pagina), `&`, `<` en `>` worden
  entiteiten, en `{` en `}` tekenverwijzingen, zodat docxtpl na het renderen geen `{_{` in `{{` verandert;
- tekst met opmaak (vet, een link, een regeleinde) bouwt `Runs` met dezelfde escaping, niet RichText van docxtpl;
- een link alleen voor een http(s)-adres (uit_html.veilige_url, dezelfde regel als bronLink.js).
De Jinja-code staat alleen in het sjabloon; niets uit het rapport wordt als sjabloon gelezen.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from html import escape
from io import BytesIO
from pathlib import Path

from docx.oxml.ns import qn
from docx.shared import Mm
from docxtpl import DocxTemplate, InlineImage
from jinja2 import Environment, StrictUndefined

from core.ai_markering import AI_REGEL, DOCX_OPMERKING, DOCX_TREFWOORDEN

from .afbeeldingen import Grafiek
from .uit_html import Blok, Chattabel, Definitie, Rapport, Visualisatie, conclusie_blokken

SJABLOON = Path(__file__).resolve().parents[2] / "templates" / "rapport.docx"

# De secties na de onderzoeksvraag per rapportvorm (#997), zoals VOLGORDE in frontend/src/rapportvorm.js voor de HTML en
# de Markdown; tests/fixtures/rapport_docx/volgorde.json houdt ze gelijk. Het sjabloon loopt ze in deze volgorde af.
VOLGORDE = {
    "uitgebreid": ("reikwijdte", "definities", "visualisaties", "tabellen", "conclusie", "bronnen"),
    "kort": ("conclusie", "visualisaties", "tabellen", "reikwijdte", "definities", "bronnen"),
}

# De breedte van een grafiek op A4 (de tekstkolom is 166 mm) en de hoogste grafiek die op een pagina past.
BEELD_BREEDTE_MM = 160
BEELD_HOOGTE_MAX_MM = 200
# Een documenteigenschap mag in python-docx (en Word) hoogstens 255 tekens hebben; de titel is vaak de eigen vraag.
MAX_EIGENSCHAP = 255

_ONGELDIG_IN_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_VET = re.compile(r"\*\*(.+?)\*\*")


def schoon(tekst: object) -> str:
    """Tekst zonder tekens die XML niet toestaat; tab en regeleinde worden een spatie."""
    return re.sub(r"[\t\n\r]", " ", _ONGELDIG_IN_XML.sub("", "" if tekst is None else str(tekst)))


def xml_tekst(tekst: object) -> str:
    return escape(schoon(tekst), quote=False).replace("{", "&#123;").replace("}", "&#125;")


class _Xml(str):
    """Kant-en-klare XML voor het sjabloon: autoescape laat een waarde met __html__ ongemoeid."""

    def __html__(self) -> str:
        return str(self)


def _letterlijk(waarde: object) -> object:
    if hasattr(waarde, "__html__"):
        return waarde
    return _Xml(xml_tekst(waarde))


class Runs:
    """Runs voor `{{r … }}` in het sjabloon: tekst, vet, een link (stijl Hyperlink) en regeleinden."""

    def __init__(self) -> None:
        self._xml: list[str] = []

    def tekst(self, tekst: str, *, vet: bool = False) -> "Runs":
        if tekst:
            opmaak = "<w:rPr><w:b/></w:rPr>" if vet else ""
            self._xml.append(f'<w:r>{opmaak}<w:t xml:space="preserve">{xml_tekst(tekst)}</w:t></w:r>')
        return self

    def link(self, tekst: str, relatie_id: str) -> "Runs":
        run = (
            f'<w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr><w:t xml:space="preserve">{xml_tekst(tekst)}</w:t></w:r>'
        )
        self._xml.append(f'<w:hyperlink r:id="{escape(relatie_id)}">{run}</w:hyperlink>')
        return self

    def regeleinde(self) -> "Runs":
        self._xml.append("<w:r><w:br/></w:r>")
        return self

    def __html__(self) -> str:
        return "".join(self._xml)

    def __bool__(self) -> bool:
        return bool(self._xml)


def met_vet(regel: str, runs: Runs | None = None) -> Runs:
    """Eén regel met **vet** (zo stond het in de conclusie, reportHtml.js) als runs."""
    runs = runs if runs is not None else Runs()
    for i, stuk in enumerate(_VET.split(regel)):
        runs.tekst(stuk, vet=i % 2 == 1)
    return runs


def _regels(regels: tuple[str, ...]) -> Runs:
    runs = Runs()
    for i, regel in enumerate(regels):
        if i:
            runs.regeleinde()
        met_vet(regel, runs)
    return runs


def _vette_cel(cel: str) -> Runs:
    """Een kopcel van een tabel: helemaal vet, dus zonder de **-tekens."""
    return Runs().tekst(_VET.sub(r"\1", cel), vet=True)


def _blok(blok: Blok) -> dict:
    return {
        "soort": blok.soort,
        "runs": _regels(blok.regels),
        "kop": [_vette_cel(cel) for cel in blok.kop],
        "rijen": [[met_vet(cel) for cel in rij] for rij in blok.rijen],
    }


def _definitie(d: Definitie) -> dict:
    enkel = d.delen[0] if len(d.delen) == 1 else ""
    na_begrip = f": {enkel}" if enkel and d.begrip else enkel
    return {"begrip": d.begrip, "na_begrip": na_begrip, "delen": list(d.delen) if len(d.delen) > 1 else []}


def _bron(tpl: DocxTemplate, v: Visualisatie) -> Runs | None:
    if not v.bron.regel and not v.bron.url:
        return None
    runs = Runs().tekst(v.bron.regel)
    if v.bron.url:
        if v.bron.regel:
            runs.tekst(" · ")
        runs.link(v.bron.link_tekst or "Bekijk de bron", tpl.build_url_id(v.bron.url))
    return runs


class Grafiekbeeld(InlineImage):
    """Een grafiek met een vaste naam in `wp:docPr` (#1410). InlineImage kent geen alternatieve tekst; na het renderen
    zet `alternatieve_tekst` die aan de hand van deze naam. De titel zelf gaat niet door het sjabloon: hij is
    onvertrouwd, en docxtpl bewerkt de tekst na het renderen nog (`{_{` wordt `{{`)."""

    def __init__(self, tpl: DocxTemplate, grafiek: Grafiek, breedte: float, hoogte: float, naam: str, titel: str):
        super().__init__(tpl, BytesIO(grafiek.png), width=Mm(breedte), height=Mm(hoogte))
        self.sjabloon, self.naam, self.titel = tpl, naam, titel

    def _insert_image(self) -> str:
        # docxtpl zet het deel dat het rendert (document, kop of voet) vlak voor het renderen.
        if (deel := self.sjabloon.current_rendering_part) is None:
            raise RuntimeError("een grafiek kan alleen tijdens het renderen in het document komen")
        inline = deel.new_pic_inline(self.image_descriptor, self.width, self.height)
        inline.docPr.set("name", self.naam)
        return f'</w:t></w:r><w:r><w:drawing>{inline.xml}</w:drawing></w:r><w:r><w:t xml:space="preserve">'


def _afbeelding(tpl: DocxTemplate, i: int, titel: str, grafiek: Grafiek | None) -> Grafiekbeeld | None:
    if grafiek is None:
        return None
    breedte = BEELD_BREEDTE_MM
    hoogte = breedte * grafiek.hoogte_px / grafiek.breedte_px
    if hoogte > BEELD_HOOGTE_MAX_MM:
        breedte, hoogte = breedte * BEELD_HOOGTE_MAX_MM / hoogte, BEELD_HOOGTE_MAX_MM
    return Grafiekbeeld(tpl, grafiek, breedte, hoogte, naam=f"Grafiek {i + 1}", titel=titel)


def _visualisatie(tpl: DocxTemplate, i: int, v: Visualisatie, grafiek: Grafiek | None) -> dict:
    titel = v.titel or f"Visualisatie {i + 1}"
    return {
        "titel": titel,
        "afbeelding": _afbeelding(tpl, i, titel, grafiek),
        "noot": v.noot,
        "bron": _bron(tpl, v),
        "toelichting": v.toelichting,
    }


def _chattabel(i: int, t: Chattabel) -> dict:
    """Een tabel uit het gesprek (#1535): elke cel als tekst, zonder Markdown, zoals in het rapport."""
    return {
        "titel": t.titel or f"Tabel {i + 1}",
        "kop": [Runs().tekst(cel, vet=True) for cel in t.kop],
        "rijen": [[Runs().tekst(cel) for cel in rij] for rij in t.rijen],
        "bron": t.bron,
        "toelichting": t.toelichting,
    }


def context(tpl: DocxTemplate, rapport: Rapport, grafieken: Mapping[int, Grafiek]) -> dict:
    """Alle velden die het sjabloon gebruikt. Een lege sectie is leeg, en het sjabloon laat haar dan weg."""
    r = rapport
    meta = [*_met_ai_regel(r.meta), f"Instelling: {r.instelling}" if r.instelling else ""]
    return {
        "titel": r.titel or "Rapport",
        "metaregel": " · ".join(m for m in meta if m),
        "afwijkingen": list(r.afwijkingen),
        "onderzoeksvraag": r.onderzoeksvraag,
        "beantwoordt": list(r.beantwoordt),
        "beantwoordt_niet": list(r.beantwoordt_niet),
        "definities": [_definitie(d) for d in r.definities],
        "visualisaties": [_visualisatie(tpl, i, v, grafieken.get(i)) for i, v in enumerate(r.visualisaties)],
        "tabellen": [_chattabel(i, t) for i, t in enumerate(r.tabellen)],
        "conclusie": [_blok(b) for b in conclusie_blokken(r.conclusie)],
        "bronnen": list(r.bronnen),
        "herkomst": list(r.herkomst),
        "volgorde": list(VOLGORDE.get(r.vorm, VOLGORDE["uitgebreid"])),
    }


def _met_ai_regel(meta: tuple[str, ...]) -> list[str]:
    """De metaregel zegt altijd dat een AI-assistent het rapport opstelde (AI Act art. 50): het rapport zelf noemt dat in
    zijn auteursregel (reportHtml.js `auteursregel`); een rapport zonder die regel krijgt hem hier."""
    return list(meta) if any("AI-assistent" in m for m in meta) else [*meta, AI_REGEL]


def omgeving() -> Environment:
    return Environment(autoescape=True, finalize=_letterlijk, undefined=StrictUndefined)


def eigenschappen(props, rapport: Rapport) -> None:
    """De documenteigenschappen zijn die van het rapport, niet van het sjabloon (#1121): titel, het moment van
    renderen (UTC) en de opsteller uit het rapport, leeg zonder opsteller (nooit de toolnaam van het sjabloon).

    `keywords` en `comments` markeren de tekst machine-leesbaar als door AI geschreven (AI Act art. 50,
    core/ai_markering.py)."""
    props.title = schoon(rapport.titel or "Rapport")[:MAX_EIGENSCHAP]
    props.created = props.modified = datetime.now(UTC).replace(microsecond=0)
    props.author = props.last_modified_by = schoon(rapport.opsteller)[:MAX_EIGENSCHAP]
    props.keywords = DOCX_TREFWOORDEN
    props.comments = DOCX_OPMERKING


def alternatieve_tekst(body, beelden: list[Grafiekbeeld]) -> None:
    """Elke grafiek krijgt de titel van haar visualisatie als alternatieve tekst (`descr`, #1410: WCAG 1.1.1). lxml
    escapet de attribuutwaarde; `schoon` haalt de tekens eruit die XML niet toestaat."""
    titels = {b.naam: schoon(b.titel).strip() or b.naam for b in beelden}
    for docpr in body.iter(qn("wp:docPr")):
        if (titel := titels.get(docpr.get("name"))) is not None:
            docpr.set("descr", titel)


def render_docx(rapport: Rapport, grafieken: Mapping[int, Grafiek], sjabloon: Path = SJABLOON) -> bytes:
    tpl = DocxTemplate(sjabloon)
    ctx = context(tpl, rapport, grafieken)
    tpl.render(ctx, omgeving(), autoescape=True)
    # tpl.docx, niet tpl.get_docx(): dat laadt na het renderen het lege sjabloon opnieuw.
    if (document := tpl.docx) is not None:
        eigenschappen(document.core_properties, rapport)
        beelden = [v["afbeelding"] for v in ctx["visualisaties"] if v["afbeelding"] is not None]
        alternatieve_tekst(document.element.body, beelden)
    uit = BytesIO()
    tpl.save(uit)
    return uit.getvalue()
