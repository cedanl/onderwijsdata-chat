"""De verzameling voor de Prompt Library (#1047, B): drie invulsjablonen, elk verbonden aan een geteste vraag."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import prompt_library_export as export

BASIS = "https://onderwijsdata-chat.test.sdp.surf.nl"
# De kolommen die de bulkimport van de library kent (app/importing.py, COLUMNS).
KOLOMMEN_LIBRARY = {
    "titel", "samenvatting", "prompttekst", "taal", "tips", "waarom_dit_werkt",
    "voorbeelduitkomst", "getest_in", "bron", "licentie", "labels",
}  # fmt: skip


def test_elk_sjabloon_hoort_bij_een_geteste_vraag_uit_de_evaluatieset():
    """Een label dat uit de evaluatieset verdwijnt of een andere naam krijgt, breekt de verzameling hier."""
    assert export.rijen(BASIS)


def test_de_verzameling_is_klein_en_de_library_neemt_haar_aan():
    uit = export.rijen(BASIS)
    assert len(uit) == 3, "precies drie sjablonen (#1047); de losse vragen zijn geen library-prompts"
    for rij in uit:
        assert set(rij) <= KOLOMMEN_LIBRARY
        assert len(rij["titel"]) <= 200
        assert len(rij["samenvatting"]) <= 1000
        assert len(rij["bron"]) <= 500
    assert len({r["titel"] for r in uit}) == len(uit), "de library waarschuwt bij dubbele titels"
    assert all("getest_in" not in r for r in uit), "EDUdata staat niet op de lijst van ADR-008"
    assert {r["licentie"] for r in uit} == {"CC BY 4.0"}, "exact een waarde uit de gesloten lijst van de library"


def test_de_deep_link_geeft_de_geteste_vraag_terug():
    getest = {s["eval"]: export.evaluatievragen()[s["eval"]] for s in _sjablonen()}
    for rij, vraag in zip(export.rijen(BASIS), getest.values(), strict=True):
        link = rij["bron"].rsplit(" ", 1)[1]
        deel = urlsplit(link)
        assert (deel.scheme, deel.netloc, deel.path) == ("https", "onderwijsdata-chat.test.sdp.surf.nl", "/chat")
        # De app leest het fragment als query (URLSearchParams, voorgevuldeVraag.js).
        assert parse_qs(deel.fragment) == {"vraag": [vraag]}
        assert "?" not in link, "de vraag staat in het fragment, niet in de query (docs/api.md)"


def _sjablonen():
    return json.loads(export.VRAGEN.read_text(encoding="utf-8"))["sjablonen"]


def test_elk_sjabloon_heeft_invulvelden_en_de_labels_van_de_koppeling():
    for rij in export.rijen(BASIS):
        assert export.VELD.search(rij["prompttekst"]), "een sjabloon heeft invulvelden {{naam}}"
        assert "\n" not in rij["prompttekst"]
        assert "<" not in rij["prompttekst"] and ">" not in rij["prompttekst"]
        labels = [x.strip() for x in rij["labels"].split(";")]
        assert {"tag:onderwijsdata", "tag:EDUdata", "tag:data"} <= set(labels)
        assert any(x.startswith("sector:") for x in labels)
        # De import neemt geen voorbeeldwaarden mee (ADR-018): ze staan in de tips.
        assert "Voorbeeld om in te vullen" in rij["tips"]


def test_de_voorbeeldwaarden_staan_in_de_tips():
    for item in _sjablonen():
        waarden = ", ".join(item["voorbeeld"].values())
        assert waarden in item["tips"], (
            "de tips noemen de voorbeeldwaarden om in te typen, in de volgorde van de velden"
        )


def test_het_ingevulde_sjabloon_begint_met_de_geteste_vraag():
    vragen = export.evaluatievragen()
    for item in _sjablonen():
        assert export.invullen(item["prompttekst"], item["voorbeeld"]).startswith(vragen[item["eval"]])


def test_een_sjabloon_dat_van_de_geteste_vraag_afwijkt_wordt_geweigerd(monkeypatch, tmp_path):
    item = {**_sjablonen()[0], "voorbeeld": {**_sjablonen()[0]["voorbeeld"], "studiejaar": "1999"}}
    bestand = tmp_path / "vragen.json"
    bestand.write_text(json.dumps({"sjablonen": [item]}), encoding="utf-8")
    monkeypatch.setattr(export, "VRAGEN", bestand)
    with pytest.raises(ValueError, match="geteste vraag"):
        export.rijen(BASIS)


@pytest.mark.parametrize("basis", ["http://x.nl", "https://x.nl/chat", "https://x.nl/?a=1", "x.nl", ""])
def test_een_basis_url_met_pad_of_zonder_https_wordt_geweigerd(basis):
    with pytest.raises(ValueError, match="basis-url"):
        export.rijen(basis)


def test_een_onbekend_label_wordt_geweigerd(monkeypatch, tmp_path):
    bestand = tmp_path / "vragen.json"
    bestand.write_text(json.dumps({"sjablonen": [{"eval": "bestaat-niet"}]}), encoding="utf-8")
    monkeypatch.setattr(export, "VRAGEN", bestand)
    with pytest.raises(ValueError, match="bestaat-niet"):
        export.rijen(BASIS)
