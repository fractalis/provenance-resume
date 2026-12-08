"""Resume Engine acceptance tests (docs/DESIGN.md predicates A1 to A7)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

from resume_engine.ledger import (
    LEDGER_REL,
    active_entries,
    append_entry,
    committed_prefix_status,
    load_ledger,
    validate_ledger,
)
from resume_engine.render import (
    CANONICAL_REL,
    SPEC_REL,
    check_all,
    load_person,
    load_spec,
    render_all,
    render_portfolio,
    render_projection,
    sha256_bytes,
    validate_spec,
)

ROOT = Path(__file__).resolve().parents[1]


def _copy_repo_surfaces(tmp_path: Path) -> Path:
    for rel in (LEDGER_REL, SPEC_REL, CANONICAL_REL, Path("profile/public-person.yaml")):
        src = ROOT / rel
        if not src.exists():
            continue  # public-repo mode: no canonical profile; public person block instead
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    return tmp_path


def _minimal_entry(eid: str, kind: str = "self-directed", **overrides) -> dict:
    entry = {
        "id": eid,
        "kind": kind,
        "title": f"Work {eid}",
        "role": "engineer",
        "dates": {"start": "2026-01", "end": "present"},
        "what": "Did the work.",
        "significance": "It mattered.",
        "skills": ["testing"],
        "maturity": "development",
        "sensitivity": "application-safe",
        "evidence": [{"kind": "repo-commit", "repo": "example/repo", "ref": "a" * 40}],
        "recorded": "2026-12-06",
    }
    entry.update(overrides)
    return entry


# A1: schema validity of the seeded ledger.
def test_ledger_validates() -> None:
    ledger = load_ledger(ROOT)
    assert validate_ledger(ledger) == []
    assert len(ledger["entries"]) >= 11
    assert ledger["append_only"] is True


# A3: evidence on every entry; every projection reference resolves.
def test_evidence_and_references() -> None:
    ledger = load_ledger(ROOT)
    for entry in ledger["entries"]:
        assert entry["evidence"], entry["id"]
    spec = load_spec(ROOT)
    assert validate_spec(spec, ledger) == []


# A2: the mechanical append-only prefix check, against a real git history.
def test_append_only_prefix(tmp_path: Path) -> None:
    root = _copy_repo_surfaces(tmp_path)
    ledger_path = root / LEDGER_REL
    original = ledger_path.read_text(encoding="utf-8")

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "test")
    git("add", ".")
    git("commit", "-qm", "seed")

    status, errors = committed_prefix_status(root, load_ledger(root))
    assert status == "ok" and errors == []

    # Append is allowed.
    data = yaml.safe_load(original)
    data["entries"].append(_minimal_entry("exp-9999-appended"))
    ledger_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    status, errors = committed_prefix_status(root, load_ledger(root))
    assert status == "ok" and errors == []

    # Editing a committed entry is drift.
    data["entries"][0]["what"] = "rewritten history"
    ledger_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    status, errors = committed_prefix_status(root, load_ledger(root))
    assert status == "drift" and errors

    # Deleting a committed entry is drift.
    data = yaml.safe_load(original)
    data["entries"] = data["entries"][1:]
    ledger_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    status, errors = committed_prefix_status(root, load_ledger(root))
    assert status == "drift" and errors

    # Reordering committed entries is drift.
    data = yaml.safe_load(original)
    data["entries"][0], data["entries"][1] = data["entries"][1], data["entries"][0]
    ledger_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    status, errors = committed_prefix_status(root, load_ledger(root))
    assert status == "drift" and errors


# A2: the append write path preserves prior bytes and refuses duplicate ids.
def test_append_entry_preserves_history(tmp_path: Path) -> None:
    root = _copy_repo_surfaces(tmp_path)
    ledger_path = root / LEDGER_REL
    original = ledger_path.read_text(encoding="utf-8")
    candidate = tmp_path / "candidate.yaml"
    candidate.write_text(
        yaml.safe_dump(_minimal_entry("exp-9000-new-work"), sort_keys=False), encoding="utf-8"
    )
    ok, errors = append_entry(root, candidate)
    assert ok and errors == []
    after = ledger_path.read_text(encoding="utf-8")
    # Every original line except the top-level updated line survives verbatim.
    for line in original.splitlines():
        if line.startswith("updated:"):
            continue
        assert line in after.splitlines(), f"lost line: {line[:60]}"
    assert "# The experience ledger is canonical." in after or not any(
        line.lstrip().startswith("#") for line in original.splitlines()
    )  # comments preserved when present (public curated ledger may carry none)
    for line in original.splitlines():
        if line.lstrip().startswith("#"):
            assert line in after.splitlines(), f"lost comment: {line[:60]}"
    data = load_ledger(root)
    assert data["entries"][-1]["id"] == "exp-9000-new-work"
    assert validate_ledger(data) == []
    # Duplicate id refused, ledger unchanged.
    before = ledger_path.read_bytes()
    ok, errors = append_entry(root, candidate)
    assert not ok and errors
    assert ledger_path.read_bytes() == before


# A4: deterministic rendering with digest stamps.
def test_render_deterministic_and_stamped() -> None:
    ledger = load_ledger(ROOT)
    spec = load_spec(ROOT)
    person = load_person(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    for proj in spec["projections"]:
        first = render_projection(ROOT, proj, ledger, person, ledger_sha, spec_sha)
        second = render_projection(ROOT, proj, ledger, person, ledger_sha, spec_sha)
        assert first == second, proj["id"]
        assert ledger_sha[:16].encode() in first["resume.md"]
        assert spec_sha[:16].encode() in first["resume.md"]
        assert ledger_sha[:16].encode() in first["resume.html"]
        manifest = json.loads(first["manifest.json"])
        assert manifest["ledger_sha256"] == ledger_sha
        assert manifest["spec_sha256"] == spec_sha
        assert manifest["outputs"]["resume.md"] == sha256_bytes(first["resume.md"])


# A5: drift detection against hand-patched artifacts.
def test_check_detects_drift(tmp_path: Path) -> None:
    root = _copy_repo_surfaces(tmp_path)
    messages, errors = render_all(root)
    assert errors == [] and messages
    messages, drift = check_all(root)
    assert drift == []
    patched = root / "artifacts/resume-engine/agent-architect/resume.md"
    patched.write_text(patched.read_text(encoding="utf-8") + "\ninflated claim\n", encoding="utf-8")
    messages, drift = check_all(root)
    assert any("agent-architect/resume.md" in item for item in drift)
    render_all(root)
    messages, drift = check_all(root)
    assert drift == []


# A6: private entries never render; superseded entries never render; no phone.
def test_privacy_and_supersession() -> None:
    old = _minimal_entry("exp-0001-old")
    correction = _minimal_entry("exp-0002-correction", supersedes="exp-0001-old")
    private = _minimal_entry("exp-0003-private", sensitivity="private")
    footnote = _minimal_entry("exp-0004-job", kind="professional-footnote",
                              maturity="production-employment", organization="Acme")
    ledger = {
        "version": 1,
        "schema": "experience-ledger/v1",
        "owner": "test",
        "updated": "2026-12-06",
        "append_only": True,
        "entries": [old, correction, private, footnote],
    }
    assert validate_ledger(ledger) == []
    active = {e["id"] for e in active_entries(ledger)}
    assert active == {"exp-0002-correction", "exp-0003-private", "exp-0004-job"}
    spec = {
        "schema": "resume-projections/v1",
        "projections": [
            {
                "id": "test",
                "audience": "test",
                "headline": "h",
                "summary": "s",
                "entry_ids": ["exp-0003-private"],
                "footnote_ids": ["exp-0004-job"],
                "contact": {},
            }
        ],
    }
    errors = validate_spec(spec, ledger)
    assert any("private" in err for err in errors)
    spec["projections"][0]["entry_ids"] = ["exp-0001-old"]
    errors = validate_spec(spec, ledger)
    assert any("superseded" in err for err in errors)

    # No phone-shaped string renders in any output, in either repo mode.
    import re
    person = load_person(ROOT)
    ledger_real = load_ledger(ROOT)
    spec_real = load_spec(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    phone_re = re.compile(r"\(\d{3}\) \d{3}-\d{4}")
    for proj in spec_real["projections"]:
        outputs = render_projection(ROOT, proj, ledger_real, person, ledger_sha, spec_sha)
        for name, data in outputs.items():
            assert not phone_re.search(data.decode("utf-8")), f"{proj['id']}/{name} leaked a phone"
    if (ROOT / CANONICAL_REL).exists():
        canonical = yaml.safe_load((ROOT / CANONICAL_REL).read_text(encoding="utf-8"))
        phone = canonical["person"]["contact"]["phone"]
        for proj in spec_real["projections"]:
            outputs = render_projection(ROOT, proj, ledger_real, person, ledger_sha, spec_sha)
            for name, data in outputs.items():
                assert phone.encode() not in data, f"{proj['id']}/{name} leaked phone"


# A7: projection coverage.
def test_projection_coverage() -> None:
    spec = load_spec(ROOT)
    ledger = load_ledger(ROOT)
    person = load_person(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    ids = {p["id"] for p in spec["projections"]}
    assert {"agent-architect", "consulting-pitch", "patronage-page"} <= ids
    for proj in spec["projections"]:
        assert proj["entry_ids"] and proj["footnote_ids"]
        outputs = render_projection(ROOT, proj, ledger, person, ledger_sha, spec_sha)
        md = outputs["resume.md"].decode("utf-8")
        assert "## Self-directed work" in md
        assert "## Professional history" in md
        assert "## Skills" in md


# The engine records its own build: first production append, in every projection.
def test_engine_entry_in_all_projections() -> None:
    ledger = load_ledger(ROOT)
    spec = load_spec(ROOT)
    entry = next(e for e in ledger["entries"] if e["id"] == "exp-0012-resume-engine")
    assert entry["maturity"] == "deployed"
    # Private mode: repo-commit evidence. Public mode: honestly unchecked, identity preserved.
    assert any(ev["kind"] in ("repo-commit", "unchecked") for ev in entry["evidence"])
    person = load_person(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    for proj in spec["projections"]:
        assert "exp-0012-resume-engine" in proj["entry_ids"], proj["id"]
        outputs = render_projection(ROOT, proj, ledger, person, ledger_sha, spec_sha)
        assert b"Resume Engine: a provenance-bearing work ledger" in outputs["resume.md"]


# A4/A5 for the self-demonstration surface.
def test_portfolio_deterministic_stamped_and_drift_checked(tmp_path: Path) -> None:
    ledger = load_ledger(ROOT)
    spec = load_spec(ROOT)
    person = load_person(ROOT)
    ledger_sha = sha256_bytes((ROOT / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((ROOT / SPEC_REL).read_bytes())
    first = render_portfolio(ROOT, ledger, spec, person, ledger_sha, spec_sha)
    second = render_portfolio(ROOT, ledger, spec, person, ledger_sha, spec_sha)
    assert first == second
    page = first["engine-portfolio.html"]
    assert ledger_sha[:16].encode() in page and spec_sha[:16].encode() in page
    assert b"My resume is generated from a provenance-bearing work ledger" in page
    manifest = json.loads(first["engine-portfolio.manifest.json"])
    assert manifest["outputs"]["engine-portfolio.html"] == sha256_bytes(page)
    # Drift check covers the portfolio surface.
    root = _copy_repo_surfaces(tmp_path)
    render_all(root)
    messages, drift = check_all(root)
    assert drift == []
    patched = root / "artifacts/resume-engine/engine-portfolio.html"
    patched.write_bytes(patched.read_bytes() + b"<!-- hand patch -->")
    messages, drift = check_all(root)
    assert any("engine-portfolio" in item for item in drift)
