"""Docs en app zeggen niet dat dienst en model onder het invoerveld staan (#1370).

De modelkeuze met de dienst ("Via ...") staat onder het invoerveld alleen met "Geavanceerd" aan. Wat altijd te zien
is, is de regel "Antwoord van ..." onder elk antwoord van het model; de privacytekst en de docs noemen die.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ONJUIST = "nder het invoerveld staat welk"


def _bestanden() -> list[Path]:
    docs = (p for p in (ROOT / "docs").rglob("*") if p.is_file())
    frontend = (p for p in (ROOT / "frontend" / "src").rglob("*") if p.is_file() and "__tests__" not in p.parts)
    return sorted([*docs, *frontend])


def test_er_zijn_bestanden_om_te_lezen():
    namen = {p.relative_to(ROOT).as_posix() for p in _bestanden()}
    assert "docs/privacy.md" in namen and "frontend/src/components/PrivacyInhoud.jsx" in namen


def test_geen_dienst_en_model_onder_het_invoerveld():
    fout = [
        p.relative_to(ROOT).as_posix()
        for p in _bestanden()
        if ONJUIST in " ".join(p.read_text(encoding="utf-8", errors="ignore").split())
    ]
    assert fout == []
