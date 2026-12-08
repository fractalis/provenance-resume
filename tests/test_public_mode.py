"""Public-mode tests: unchecked locators, public person block, self-re-derivation."""

from __future__ import annotations

from pathlib import Path

import yaml

from resume_engine.evidence import check_locator, verify_evidence
from resume_engine.ledger import LEDGER_REL, validate_entry, validate_ledger
from resume_engine.render import SPEC_REL, check_all, load_person, render_all

ROOT = Path(__file__).resolve().parents[1]


def _unchecked_entry() -> dict:
    return {
        "id": "exp-0001-public",
        "kind": "self-directed",
        "title": "Public work",
        "role": "architect",
        "dates": {"start": "2026-01", "end": "present"},
        "what": "Did the work.",
        "significance": "It mattered.",
        "skills": ["provenance-engineering"],
        "maturity": "development",
        "sensitivity": "application-safe",
        "evidence": [
            {"kind": "unchecked", "note": "Local-only repo at curation time; ref preserved.",
             "ref": "a" * 40},
        ],
        "recorded": "2026-12-07",
    }


def test_unchecked_locator_validates_and_renders() -> None:
    entry = _unchecked_entry()
    assert validate_entry(entry, 0) == []
    # Missing honesty note fails.
    bad = _unchecked_entry()
    bad["evidence"][0].pop("note")
    assert any("honesty note" in e for e in validate_entry(bad, 0))
    # Sensor classifies unchecked as informational, gate passes.
    status, detail = check_locator(entry["evidence"][0])
    assert status == "unchecked" and "curation" in detail
    ledger = {"schema": "experience-ledger/v1", "append_only": True, "entries": [entry]}
    assert validate_ledger(ledger) == []
    assert verify_evidence(ledger)["ok"]


def test_public_person_fallback(tmp_path: Path) -> None:
    person_block = {
        "person": {
            "name": "Scott Rallya",
            "location": "Cuyahoga Falls, OH",
            "contact": {"email": "hello@hearthandcode.dev"},
            "public_profiles": {"website": "https://hearthandcode.dev"},
        }
    }
    pub = tmp_path / "profile/public-person.yaml"
    pub.parent.mkdir(parents=True)
    pub.write_text(yaml.safe_dump(person_block), encoding="utf-8")
    person = load_person(tmp_path)
    assert person["email"] == "hello@hearthandcode.dev"
    assert "phone" not in person
    # Neither source: named error, not a silent default.
    empty = tmp_path / "empty"
    empty.mkdir()
    try:
        load_person(empty)
        assert False, "expected FileNotFoundError"
    except FileNotFoundError as exc:
        assert "public-person.yaml" in str(exc)


def test_public_repo_pdf_without_private_sources(tmp_path: Path) -> None:
    """The public repo re-derives PDFs with no private canonical/resume-source."""
    import pytest
    pytest.importorskip("weasyprint")
    pytest.importorskip("pypdf")
    from resume_engine.pdf import render_all_pdf
    src_root = Path(__file__).resolve().parents[1]
    for rel in (LEDGER_REL, SPEC_REL, Path("profile/public-person.yaml"),
                Path("profile/public-education.yaml"),
                Path("artifacts/stellar-nursery-resume/nursery-print.css"),
                Path("artifacts/stellar-nursery-resume/nursery-letter.css")):
        src = src_root / rel
        if not src.exists():
            continue
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    assert not (tmp_path / "profile/canonical-profile.yaml").exists()
    assert not (tmp_path / "profile/career-record/resume-source.yaml").exists()
    messages, errors = render_all_pdf(tmp_path)
    assert errors == [] and len(messages) == 3
    from pypdf import PdfReader
    text = "\n".join(pg.extract_text() for pg in PdfReader(
        tmp_path / "artifacts/resume-engine/agent-architect/resume.pdf").pages)
    assert "Rensselaer" in text  # degree from the public education fallback


def test_public_repo_self_rederivation(tmp_path: Path) -> None:
    """The public repo shape re-derives its own artifacts with no private files."""
    entry = _unchecked_entry()
    footnote = _unchecked_entry()
    footnote.update({"id": "exp-0002-job", "kind": "professional-footnote",
                     "maturity": "production-employment", "organization": "Acme"})
    ledger = {"version": 1, "schema": "experience-ledger/v1", "owner": "Scott Rallya",
              "updated": "2026-12-07", "append_only": True, "entries": [entry, footnote]}
    spec = {"version": 1, "schema": "resume-projections/v1", "projections": [{
        "id": "public-test", "audience": "test", "headline": "h", "summary": "s",
        "entry_ids": ["exp-0001-public"], "footnote_ids": ["exp-0002-job"],
        "contact": {"location": True, "email": True, "public_links": True},
    }]}
    person_block = {"person": {"name": "Scott Rallya", "location": "Cuyahoga Falls, OH",
                               "contact": {"email": "hello@hearthandcode.dev"},
                               "public_profiles": {"website": "https://hearthandcode.dev"}}}
    (tmp_path / "profile").mkdir()
    (tmp_path / LEDGER_REL).write_text(yaml.safe_dump(ledger, sort_keys=False), encoding="utf-8")
    (tmp_path / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / SPEC_REL).write_text(yaml.safe_dump(spec, sort_keys=False), encoding="utf-8")
    (tmp_path / "profile/public-person.yaml").write_text(yaml.safe_dump(person_block), encoding="utf-8")
    messages, errors = render_all(tmp_path)
    assert errors == [] and messages
    messages, drift = check_all(tmp_path)
    assert drift == []
    md = (tmp_path / "artifacts/resume-engine/public-test/resume.md").read_text(encoding="utf-8")
    assert "hello@hearthandcode.dev" in md
    assert "unchecked:" in md  # honest locator rendering, no crash, no fake URL
