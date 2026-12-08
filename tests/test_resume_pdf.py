"""PDF acceptance tests: Nebula print skin, ATS semantic structure, determinism.

Skips gracefully when weasyprint/pypdf are absent (run via `make resume-test-pdf`).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("weasyprint")
pypdf = pytest.importorskip("pypdf")

from resume_engine.ledger import LEDGER_REL, load_ledger  # noqa: E402
from resume_engine.pdf import check_all_pdf, render_all_pdf, render_pdf  # noqa: E402
from resume_engine.render import SPEC_REL, load_person, load_spec, sha256_bytes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _text(path: Path) -> str:
    return "\n".join(pg.extract_text() for pg in pypdf.PdfReader(path).pages)


def test_pdf_render_and_ats_structure() -> None:
    messages, errors = render_all_pdf(ROOT)
    assert errors == [] and len(messages) == 3
    # Owner ruling 2026-12-07: settle on 2 pages per resume.
    for pid in ("agent-architect", "consulting-pitch", "patronage-page"):
        reader = pypdf.PdfReader(ROOT / "artifacts/resume-engine" / pid / "resume.pdf")
        assert len(reader.pages) == 2, f"{pid}: {len(reader.pages)} pages, ruling is 2"
    text = _text(ROOT / "artifacts/resume-engine/agent-architect/resume.pdf").upper()
    for heading in ("PROFESSIONAL SUMMARY", "CORE SKILLS", "PROFESSIONAL EXPERIENCE",
                    "EDUCATION", "SELECTED PROJECTS"):
        assert heading in text, heading
    import re
    assert not re.search(r"\(\d{3}\) \d{3}-\d{4}", text)  # phone floor (pattern, no literal)
    assert "PROVENANCE-RESUME" in text
    assert "RENSSELAER" in text
    assert "ESS-16" in text  # the house as proof: the sixteen contracts
    import re
    assert not re.search(r"\(\d{3}\) \d{3}-\d{4}", text)  # phone floor (pattern, no literal)


def test_pdf_text_determinism() -> None:
    ledger = load_ledger(ROOT)
    spec = load_spec(ROOT)
    person = load_person(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    proj = spec["projections"][0]
    import io
    a = render_pdf(ROOT, proj, ledger, person, spec, ledger_sha, spec_sha)
    b = render_pdf(ROOT, proj, ledger, person, spec, ledger_sha, spec_sha)
    ta = "\n".join(pg.extract_text() for pg in pypdf.PdfReader(io.BytesIO(a)).pages)
    tb = "\n".join(pg.extract_text() for pg in pypdf.PdfReader(io.BytesIO(b)).pages)
    assert ta == tb  # semantic determinism (binary carries font-subset randomness)
    assert ledger_sha[:16] in ta  # digest stamp visible


def test_pdf_semantic_drift_check() -> None:
    render_all_pdf(ROOT)
    messages, drift = check_all_pdf(ROOT)
    assert drift == [] and len(messages) == 3
