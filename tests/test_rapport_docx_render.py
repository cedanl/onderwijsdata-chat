"""Het rapport als Word-document (#1038): het sjabloon, de inhoud en de grafieken, teruggelezen met python-docx."""

import re
import zipfile
from dataclasses import replace
from datetime import UTC, datetime
from io import BytesIO

import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docxtpl import DocxTemplate

from core.ai_markering import AI_REGEL
from core.productnaam import PRODUCTNAAM
from tests.rapport_docx_hulp import FIXTURES, RAPPORT_HTML, png
from tools.rapport_docx import render as render_module
from tools.rapport_docx.afbeeldingen import (
    MAX_AANTAL,
    MAX_BYTES,
    AfbeeldingFout,
    Grafiek,
    grafiek,
    lees_grafieken,
)
from tools.rapport_docx.render import SJABLOON, context, omgeving, render_docx
from tools.rapport_docx.uit_html import rapport_uit_html

KOPPEN = [
    "Afwijking van je vraag",
    "Onderzoeksvraag",
    "Reikwijdte",
    "Gekozen definities",
    "Visualisaties",
    "Conclusie",
    "Bronnen",
    "Herkomst",
]


def _document(html: str = RAPPORT_HTML, grafieken: dict | None = None):
    data = render_docx(rapport_uit_html(html), grafieken if grafieken is not None else {0: grafiek(png())})
    return Document(BytesIO(data)), data


def _alineas(doc) -> list[tuple[str, str]]:
    return [(p.style.name, p.text) for p in doc.paragraphs]


def _tekst(doc) -> str:
    return "\n".join(p.text for p in doc.paragraphs)


# ── Inhoud ────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_alle_secties_in_de_volgorde_van_het_rapport():
    doc, _ = _document()
    koppen = [t for s, t in _alineas(doc) if s == "Heading 2"]
    assert koppen == KOPPEN
    assert _alineas(doc)[0] == ("Title", "Instroom hbo in Utrecht {{ 7*7 }}")


def test_meta_instelling_en_datum_onder_de_titel():
    doc, _ = _document()
    assert _alineas(doc)[1] == (
        "Rapport meta",
        "Gegenereerd op 30 oktober 2026 · Opgesteld door jansen met openEDUdata+ (AI-assistent)"
        " · Instelling: Hogeschool Utrecht",
    )


def test_reikwijdte_definities_bronnen_en_herkomst():
    alineas = _alineas(_document()[0])
    assert ("Heading 3", "Wat dit rapport wel beantwoordt") in alineas
    assert ("Heading 3", "Wat dit rapport niet beantwoordt") in alineas
    assert ("Normal", "Instroom: Eerstejaars in het hoger onderwijs.") in alineas
    i = alineas.index(("Normal", "Peildatum"))
    assert alineas[i + 1 : i + 3] == [
        ("List Bullet", "Telling op 1 oktober."),
        ("List Bullet", "Voorlopige cijfers kunnen wijzigen."),
    ]
    assert [t for s, t in alineas if s == "List Number"] == ["CBS StatLine 85353NED", "DUO Ingeschrevenen"]
    assert [t for s, t in alineas if s == "Herkomst"] == [
        "Verantwoording: model gpt-4.1 · prompt abc123 · app 2.8.0",
        "Dataversie: CBS 85353NED (bijgewerkt 2026-10-01)",
    ]


def test_de_verantwoordingsregel_met_commit_komt_ongewijzigd_in_het_document():
    """#1123: de regel komt uit het rapport zoals reportHtml.js hem bouwt, dus ook met de commit."""
    html = RAPPORT_HTML.replace("app 2.8.0", "app 2.8.0 (commit 7d3488aa)")
    herkomst = [t for s, t in _alineas(_document(html)[0]) if s == "Herkomst"]
    assert herkomst[0] == "Verantwoording: model gpt-4.1 · prompt abc123 · app 2.8.0 (commit 7d3488aa)"


def test_per_visualisatie_titel_grafiek_noot_bron_en_toelichting():
    doc, _ = _document()
    alineas = _alineas(doc)
    i = alineas.index(("Heading 3", "Instroom per jaar"))
    assert alineas[i + 1 : i + 5] == [
        ("Grafiek", ""),
        ("Grafiekregel", "Afgerond op tientallen."),
        ("Grafiekregel", "Bron: CBS, Hoger onderwijs (85353NED), 2023 · Bekijk de bron bij CBS"),
        ("Toelichting", "De instroom steeg licht."),
    ]
    assert len(doc.inline_shapes) == 1
    # Zonder grafiek zegt het document dat; de bron zonder http(s)-adres blijft tekst.
    j = alineas.index(("Heading 3", "Instroom naar sector"))
    assert alineas[j + 1 : j + 3] == [
        ("Geen grafiek", "Grafiek niet beschikbaar"),
        ("Grafiekregel", "Bron: DUO, Ingeschrevenen"),
    ]


def test_alleen_de_bronlink_is_een_link():
    doc, data = _document()
    links = [r for r in doc.part.rels.values() if r.reltype.endswith("/hyperlink")]
    assert [r.target_ref for r in links] == ["https://opendata.cbs.nl/statline/#/CBS/nl/dataset/85353NED"]
    assert b"javascript:" not in zipfile.ZipFile(BytesIO(data)).read("word/document.xml")


def test_een_bronlink_met_een_stuurteken_wordt_tekst_zonder_link():
    html = RAPPORT_HTML.replace(
        'href="https://opendata.cbs.nl/statline/#/CBS/nl/dataset/85353NED"', 'href="https://ok.nl/&#1;x"'
    )
    doc, data = _document(html)
    assert zipfile.ZipFile(BytesIO(data)).testzip() is None
    assert not [r for r in doc.part.rels.values() if r.reltype.endswith("/hyperlink")]


def test_grafieken_staan_in_de_volgorde_van_het_rapport():
    breed, hoog = grafiek(png(8, 2)), grafiek(png(2, 8))
    doc, _ = _document(grafieken={0: breed, 2: hoog})
    vormen = doc.inline_shapes
    assert len(vormen) == 2
    assert vormen[0].width > vormen[0].height
    assert vormen[1].height > vormen[1].width
    alineas = _alineas(doc)
    assert alineas[alineas.index(("Heading 3", "Visualisatie 3")) + 1] == ("Grafiek", "")


def test_een_hoge_grafiek_past_op_de_pagina():
    (vorm,) = _document(grafieken={0: grafiek(png(10, 100))})[0].inline_shapes
    assert round(vorm.height.mm) == render_module.BEELD_HOOGTE_MAX_MM
    assert vorm.width.mm < render_module.BEELD_BREEDTE_MM


def test_conclusie_met_koppen_vet_punten_en_een_echte_tabel():
    doc, _ = _document()
    alineas = _alineas(doc)
    i = alineas.index(("Heading 2", "Conclusie"))
    assert alineas[i + 1 : i + 5] == [
        ("Heading 3", "Kern"),
        ("Normal", "De instroom is stabiel {{ geheim }}."),
        ("List Bullet", "2023: 475.460"),
        ("List Bullet", "2024: 476.000"),
    ]
    vet = [r.text for r in doc.paragraphs[i + 2].runs if r.bold]
    assert vet == ["stabiel"]
    (tabel,) = doc.tables
    assert [[c.text for c in rij.cells] for rij in tabel.rows] == [
        ["Jaar", "Instroom"],
        ["2023", "475.460"],
        ["2024", "476.000"],
    ]
    assert all(r.bold for c in tabel.rows[0].cells for r in c.paragraphs[0].runs if r.text)
    assert [r.text for r in tabel.rows[1].cells[1].paragraphs[0].runs if r.bold] == ["475.460"]
    assert "| Jaar |" not in _tekst(doc)


def test_een_conclusie_met_een_html_tabel_en_lijsten_wordt_een_echte_tabel():
    """#1075: de conclusie heeft nu een <table>, <ol> en <ul>; Word maakt er dezelfde tabel en punten van."""
    prose = (FIXTURES / "conclusie-tabel.html").read_text(encoding="utf-8").strip()
    html = re.sub(
        r'<div class="prose">.*?</div>\s*</div>',
        f'<div class="prose">{prose}</div></div>',
        RAPPORT_HTML,
        count=1,
        flags=re.DOTALL,
    )
    doc, _ = _document(html)
    (tabel,) = doc.tables
    assert [[c.text for c in rij.cells] for rij in tabel.rows] == [
        ["Sector", "Instroom"],
        ["Economie", "1.200"],
        ["Techniek", "950"],
        ["Zorg <b>x</b>", "1.100"],
    ]
    assert all(r.bold for c in tabel.rows[0].cells for r in c.paragraphs[0].runs if r.text)
    alineas = _alineas(doc)
    assert ("List Bullet", "Een punt") in alineas
    assert ("List Bullet", "Nog een <script>") in alineas
    assert "| Sector |" not in _tekst(doc)


def test_een_lege_sectie_staat_niet_in_het_document():
    html = '<div class="header"><h1>Kort</h1></div><div class="vraag"><div class="vraag-text">Alleen dit?</div></div>'
    doc, _ = _document(html, {})
    # De metaregel noemt de AI-assistent ook zonder auteursregel in het rapport (AI Act art. 50, core/ai_markering.py).
    assert _alineas(doc) == [
        ("Title", "Kort"),
        ("Rapport meta", AI_REGEL),
        ("Heading 2", "Onderzoeksvraag"),
        ("Onderzoeksvraag", "Alleen dit?"),
    ]
    assert doc.tables == []


# ── Onvertrouwde tekst ────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "tekst",
    [
        "{{ 7*7 }}",
        "{% for x in range(3) %}x{% endfor %}",
        "{_{ titel }_}",
        "{_% if %_}",
        "<w:p>&amp;</w:p> & <script>",
        "\"quotes\" 'en' {#commentaar#}",
    ],
)
def test_tekst_uit_het_rapport_staat_er_letterlijk(tekst):
    from html import escape

    html = f'<div class="header"><h1>{escape(tekst)}</h1></div><div class="vraag"><div class="vraag-text">{escape(tekst)}</div></div>'
    doc, _ = _document(html, {})
    assert _alineas(doc)[0] == ("Title", tekst)
    assert _alineas(doc)[3] == ("Onderzoeksvraag", tekst)


def test_tekens_die_xml_niet_toestaat_gaan_eruit():
    """docxtpl maakt van \\a een nieuwe alinea en van \\f een nieuwe pagina; ze mogen niets doen."""
    doc, _ = _document()
    vraag = next(t for s, t in _alineas(doc) if s == "Onderzoeksvraag")
    assert vraag == "Hoeveel studenten stromen in? {% if true %}ja{% endif %} <script>alert(1)</script> & meer"
    assert len([s for s, _ in _alineas(doc) if s == "Onderzoeksvraag"]) == 1
    html = '<div class="vraag"><div class="vraag-text">a&#1;b\x07c\x0cd</div></div>'
    assert rapport_uit_html(html).onderzoeksvraag == "a\x01b\x07c d"
    assert _alineas(_document(html, {})[0])[2:] == [("Heading 2", "Onderzoeksvraag"), ("Onderzoeksvraag", "abc d")]


# ── Alternatieve tekst voor grafiek en logo (#1410) ─────────────────────────────────────────────────────────────

_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_DECORATIEF = "{http://schemas.microsoft.com/office/drawing/2017/decorative}decorative"


def _docprs(data: bytes, deel: str) -> list:
    return list(parse_xml(zipfile.ZipFile(BytesIO(data)).read(deel)).iter(f"{_WP}docPr"))


def _koppen_met_logo(data: bytes) -> list:
    delen = [n for n in zipfile.ZipFile(BytesIO(data)).namelist() if re.fullmatch(r"word/header\d*\.xml", n)]
    return [d for n in delen for d in _docprs(data, n)]


def _logo_is_decoratief(data: bytes) -> None:
    (logo,) = _koppen_met_logo(data)
    assert logo.get("descr") == "Npuls-logo"
    markering = list(logo.iter(_DECORATIEF))
    assert [m.get("val") for m in markering] == ["1"]
    # De volgorde die Word verwacht: docPr > a:extLst > a:ext > adec:decorative.
    ext = markering[0].getparent()
    assert ext.get("uri") == "{C183D7F6-B498-43B3-948B-1728B52AA6E4}"
    assert ext.getparent().getparent() is logo


def test_elke_grafiek_heeft_de_titel_als_alternatieve_tekst():
    rapport = rapport_uit_html(RAPPORT_HTML)
    zonder_titel = replace(rapport.visualisaties[2], titel="")
    rapport = replace(rapport, visualisaties=(*rapport.visualisaties[:2], zonder_titel))
    data = render_docx(rapport, {0: grafiek(png(8, 2)), 2: grafiek(png(2, 8))})
    descr = [d.get("descr") for d in _docprs(data, "word/document.xml")]
    assert descr == ["Instroom per jaar", "Visualisatie 3"]
    ids = [d.get("id") for d in _docprs(data, "word/document.xml") + _koppen_met_logo(data)]
    assert len(set(ids)) == len(ids)
    assert len(Document(BytesIO(data)).inline_shapes) == 2


def test_de_alternatieve_tekst_is_de_titel_letterlijk():
    rapport = rapport_uit_html(RAPPORT_HTML)
    titel = 'Instroom & "uitval" <b> {{ 7*7 }}\x01'
    rapport = replace(rapport, visualisaties=(replace(rapport.visualisaties[0], titel=titel),))
    data = render_docx(rapport, {0: grafiek(png())})
    (docpr,) = _docprs(data, "word/document.xml")
    assert docpr.get("descr") == 'Instroom & "uitval" <b> {{ 7*7 }}'


def test_zonder_grafiek_geen_lege_alternatieve_tekst_en_het_logo_is_decoratief():
    _, data = _document(grafieken={})
    assert [d for d in _docprs(data, "word/document.xml") if not d.get("descr")] == []
    _logo_is_decoratief(data)


def test_het_logo_in_het_sjabloon_is_decoratief():
    _logo_is_decoratief(SJABLOON.read_bytes())


# ── Het sjabloon (criterium 7) ────────────────────────────────────────────────────────────────────────────────────


def test_het_sjabloon_is_een_geldig_docx():
    with zipfile.ZipFile(SJABLOON) as z:
        assert z.testzip() is None
        assert {"word/document.xml", "word/styles.xml", "word/fontTable.xml", "[Content_Types].xml"} <= set(
            z.namelist()
        )
    Document(str(SJABLOON))


def test_het_sjabloon_plaatst_elk_contextveld():
    """Elk veld van de context staat in het sjabloon (StrictUndefined faalt op een veld dat ontbreekt), en een
    herkenbare waarde per tekstveld komt in het document."""
    tpl = DocxTemplate(SJABLOON)
    gebruikt = tpl.get_undeclared_template_variables(omgeving())
    ctx = context(tpl, rapport_uit_html(RAPPORT_HTML), {})
    assert gebruikt == set(ctx)


def test_npuls_huisstijl():
    doc = Document(str(SJABLOON))
    for naam, kleur in (("Title", "DD784B"), ("Heading 2", "DD784B"), ("Heading 3", "000000"), ("Normal", "000000")):
        stijl = doc.styles[naam]
        assert str(stijl.font.color.rgb) == kleur, naam
        assert stijl.element.rPr.rFonts.get(qn("w:ascii")) == "General Sans", naam
    # Oranje alleen voor grote tekst (3:1 op wit): 18 pt en groter.
    assert doc.styles["Heading 2"].font.size.pt >= 18
    assert str(doc.styles["Hyperlink"].font.color.rgb) == "3D68EC"
    fonts = zipfile.ZipFile(SJABLOON).read("word/fontTable.xml").decode()
    assert '<w:font w:name="General Sans"><w:altName w:val="Inter"/>' in fonts
    kop = doc.sections[0].header
    assert PRODUCTNAAM in kop.paragraphs[0].text  # de naam van #1183 (core/productnaam.py)
    assert kop.part.rels and any(r.reltype.endswith("/image") for r in kop.part.rels.values())
    voet = zipfile.ZipFile(SJABLOON).read("word/footer1.xml").decode()
    assert 'w:instr="PAGE"' in voet and 'w:instr="NUMPAGES"' in voet


def test_het_resultaat_is_een_geldig_docx_met_titel_in_de_eigenschappen():
    doc, data = _document()
    assert zipfile.ZipFile(BytesIO(data)).testzip() is None
    assert doc.core_properties.title == "Instroom hbo in Utrecht {{ 7*7 }}"


def test_een_lange_titel_staat_heel_in_het_document_en_ingekort_in_de_eigenschappen():
    titel = "Hoeveel studenten stromen in " + "x" * 300
    doc, data = _document(RAPPORT_HTML.replace("Instroom hbo in Utrecht {{ 7*7 }}</h1>", f"{titel}</h1>"))
    assert zipfile.ZipFile(BytesIO(data)).testzip() is None
    assert _alineas(doc)[0] == ("Title", titel)
    assert doc.core_properties.title == titel[: render_module.MAX_EIGENSCHAP]


def test_de_eigenschappen_zijn_die_van_het_rapport_niet_van_het_sjabloon():
    """#1121: aanmaak- en wijzigdatum zijn het moment van renderen (UTC), auteur is de opsteller uit het rapport."""
    vooraf = datetime.now(UTC).replace(microsecond=0)
    doc, _ = _document()
    achteraf = datetime.now(UTC)
    eigenschappen = doc.core_properties
    assert vooraf <= eigenschappen.created <= achteraf
    assert eigenschappen.modified == eigenschappen.created
    assert eigenschappen.author == "jansen"
    assert eigenschappen.last_modified_by == "jansen"
    assert eigenschappen.revision == 1


def test_zonder_opsteller_zijn_auteur_en_laatst_gewijzigd_door_leeg_niet_de_toolnaam():
    html = RAPPORT_HTML.replace("Opgesteld door <b>jansen</b> met", "Opgesteld met")
    doc, _ = _document(html)
    assert doc.core_properties.author == ""
    assert doc.core_properties.last_modified_by == ""


def test_een_opsteller_met_stuurtekens_of_een_lange_naam_blijft_een_geldige_eigenschap():
    naam = "Jan\x07 " + "x" * 300
    doc, data = _document(RAPPORT_HTML.replace("<b>jansen</b>", f"<b>{naam}</b>"))
    assert zipfile.ZipFile(BytesIO(data)).testzip() is None
    assert doc.core_properties.author == ("Jan " + "x" * 300)[: render_module.MAX_EIGENSCHAP]


def test_het_sjabloon_verandert_niet_door_de_eigenschappen():
    """De opmaak blijft die van het Npuls-sjabloon: alleen docProps/core.xml verschilt."""
    sjabloon = zipfile.ZipFile(SJABLOON)
    nieuw = zipfile.ZipFile(BytesIO(_document()[1]))
    assert "word/styles.xml" in nieuw.namelist()
    assert nieuw.read("word/styles.xml") == sjabloon.read("word/styles.xml")


# ── Grafieken uit het verzoek ─────────────────────────────────────────────────────────────────────────────────────


def _multipart(*delen: tuple[str, bytes], grens: str = "grens123") -> tuple[str, bytes]:
    lichaam = b""
    for naam, data in delen:
        lichaam += (
            (
                f'--{grens}\r\nContent-Disposition: form-data; name="{naam}"; filename="{naam}.png"\r\n'
                "Content-Type: image/png\r\n\r\n"
            ).encode()
            + data
            + b"\r\n"
        )
    return f"multipart/form-data; boundary={grens}", lichaam + f"--{grens}--\r\n".encode()


def test_grafieken_per_plek():
    soort, lichaam = _multipart(("grafiek-0", png()), ("grafiek-2", png(6, 2)))
    grafieken = lees_grafieken(soort, lichaam, 3)
    assert set(grafieken) == {0, 2}
    assert grafieken[2] == Grafiek(png=png(6, 2), breedte_px=6, hoogte_px=2)
    assert lees_grafieken(None, b"", 3) == {}


@pytest.mark.parametrize(
    ("delen", "status"),
    [
        ((("grafiek-0", b"GIF89a" + b"\x00" * 20),), 400),  # geen PNG
        ((("grafiek-0", b"\x89PNG\r\n\x1a\n" + b"\x00" * 30),), 400),  # handtekening zonder geldige kop
        ((("grafiek-3", png()),), 400),  # er zijn maar drie visualisaties
        ((("grafiek-0", png()), ("grafiek-0", png())), 400),  # dubbel
        ((("titel", png()),), 400),  # alleen grafieken
        ((("grafiek-0", png(extra=MAX_BYTES)),), 413),  # te groot
    ],
)
def test_ongeldige_grafieken_worden_geweigerd(delen, status):
    soort, lichaam = _multipart(*delen)
    with pytest.raises(AfbeeldingFout) as fout:
        lees_grafieken(soort, lichaam, 3)
    assert fout.value.status == status


def test_te_veel_grafieken():
    soort, lichaam = _multipart(*((f"grafiek-{i}", png()) for i in range(MAX_AANTAL + 1)))
    with pytest.raises(AfbeeldingFout) as fout:
        lees_grafieken(soort, lichaam, MAX_AANTAL + 5)
    assert fout.value.status == 400


@pytest.mark.parametrize(
    ("soort", "lichaam"),
    [("application/json", b'{"titel": "x"}'), ("multipart/form-data; boundary=x", b"geen multipart")],
)
def test_geen_geldig_formulier(soort, lichaam):
    with pytest.raises(AfbeeldingFout) as fout:
        lees_grafieken(soort, lichaam, 3)
    assert fout.value.status == 400
