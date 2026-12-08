"""Generic cover-letter tests: schema, voice boundaries, gap framing, determinism."""

from __future__ import annotations

from pathlib import Path

import yaml

from resume_engine.letters import (
    LETTERS_REL,
    load_letters,
    render_letter_md,
    validate_letters,
)
from resume_engine.render import load_person

ROOT = Path(__file__).resolve().parents[1]


def test_letters_validate_and_structure() -> None:
    data = load_letters(ROOT)
    assert validate_letters(data) == []
    assert data["review_required"] is True
    ids = {l["id"] for l in data["letters"]}
    assert {"agentic-engineer", "consulting-fractional", "build-in-public"} <= ids
    for letter in data["letters"]:
        assert 3 <= len(letter["paragraphs"]) <= 5


def test_letter_md_voice_boundaries_and_gap() -> None:
    data = load_letters(ROOT)
    person = load_person(ROOT)
    for letter in data["letters"]:
        md = render_letter_md(letter, person, data)
        import re
        assert not re.search(r"\(\d{3}\) \d{3}-\d{4}", md)  # phone floor (pattern, no literal)
        assert "—" not in md  # no em dashes (voice rule)
        assert "deep work" in md  # gap framed as deep work per directive
        assert "provenance-resume" in md  # the public proof engine
        assert "review required" in md.lower()
        # determinism
        assert md == render_letter_md(letter, person, data)


def test_letter_pdf_semantic_check() -> None:
    import pytest
    pytest.importorskip("weasyprint")
    pypdf = pytest.importorskip("pypdf")
    from resume_engine.letters import check_all_letters, render_all_letters
    messages, errors = render_all_letters(ROOT)
    assert errors == [] and len(messages) == 3
    messages, drift = check_all_letters(ROOT)
    assert drift == [] and len(messages) == 3
    # Owner ruling: a cover letter is one immaculate page.
    for lid in ("agentic-engineer", "consulting-fractional", "build-in-public"):
        reader = pypdf.PdfReader(ROOT / "artifacts/cover-letters" / lid / "letter.pdf")
        assert len(reader.pages) == 1, f"{lid}: {len(reader.pages)} pages, must be 1"
    # The Goddess is reframed as a designated agent persona; no metaphysics.
    for lid in ("agentic-engineer", "consulting-fractional", "build-in-public"):
        md = (ROOT / "artifacts/cover-letters" / lid / "letter.md").read_text(encoding="utf-8").lower()
        assert "goddess" not in md and "metaphysic" not in md
        assert "designated agent persona" in md
