"""Evidence-freshness sensor tests: statuses, gate semantics, read-only guarantee."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import yaml

from resume_engine.evidence import check_locator, format_report, verify_evidence


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ledger_with(ev: dict) -> dict:
    return {
        "version": 1,
        "schema": "experience-ledger/v1",
        "owner": "test",
        "updated": "2026-12-06",
        "append_only": True,
        "entries": [
            {
                "id": "exp-0001-test",
                "kind": "self-directed",
                "title": "t",
                "role": "engineer",
                "dates": {"start": "2026-01", "end": "present"},
                "what": "w",
                "significance": "s",
                "skills": ["testing"],
                "maturity": "development",
                "sensitivity": "application-safe",
                "evidence": [ev],
                "recorded": "2026-12-06",
            }
        ],
    }


def test_file_digest_match_moved_absent(tmp_path: Path) -> None:
    f = tmp_path / "source.md"
    f.write_text("original", encoding="utf-8")
    ev = {"kind": "file-digest", "path": str(f), "sha256": _sha(f)}
    assert check_locator(ev)[0] == "match"
    f.write_text("the source moved", encoding="utf-8")
    assert check_locator(ev)[0] == "moved"
    f.unlink()
    assert check_locator(ev)[0] == "absent"


def test_repo_commit_present_absent_unchecked(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    (repo / "a.txt").write_text("a", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "seed")
    sha = git("rev-parse", "HEAD")
    assert check_locator({"kind": "repo-commit", "repo": str(repo), "ref": sha})[0] == "present"
    # HEAD movement is not drift: the recorded commit still resolves.
    (repo / "b.txt").write_text("b", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "second")
    assert check_locator({"kind": "repo-commit", "repo": str(repo), "ref": sha})[0] == "present"
    assert check_locator({"kind": "repo-commit", "repo": str(repo), "ref": "deadbeef" * 5})[0] == "absent"
    plain = tmp_path / "not-a-repo"
    plain.mkdir()
    assert check_locator({"kind": "repo-commit", "repo": str(plain), "ref": sha})[0] == "absent"
    assert check_locator(
        {"kind": "repo-commit", "repo": "https://example.invalid/repo", "ref": sha}
    )[0] == "unchecked"


def test_canonical_fact_match_moved_fact_gone(tmp_path: Path) -> None:
    f = tmp_path / "canonical.yaml"
    f.write_text(yaml.safe_dump({"facts": [{"id": "employment:test:01", "statement": "s"}]}), encoding="utf-8")
    ev = {"kind": "canonical-fact", "path": str(f), "fact_id": "employment:test:01", "sha256": _sha(f)}
    assert check_locator(ev)[0] == "match"
    # File amended but the cited fact stands: moved, not dangling.
    f.write_text(
        yaml.safe_dump({"facts": [{"id": "employment:test:01", "statement": "amended"}, {"id": "other"}]}),
        encoding="utf-8",
    )
    assert check_locator(ev)[0] == "moved"
    # The cited fact vanishes: a dangling citation, gate-failing.
    f.write_text(yaml.safe_dump({"facts": [{"id": "other"}]}), encoding="utf-8")
    assert check_locator(ev)[0] == "fact-gone"
    f.unlink()
    assert check_locator(ev)[0] == "absent"


def test_gate_semantics_moved_passes_absent_fails(tmp_path: Path) -> None:
    f = tmp_path / "living.md"
    f.write_text("v1", encoding="utf-8")
    ev = {"kind": "file-digest", "path": str(f), "sha256": _sha(f)}
    f.write_text("v2", encoding="utf-8")
    report = verify_evidence(_ledger_with(ev))
    assert report["ok"] and report["counts"].get("moved") == 1
    assert "PASS" in format_report(report)
    f.unlink()
    report = verify_evidence(_ledger_with(ev))
    assert not report["ok"] and report["failing"] == 1
    assert "FAIL" in format_report(report)


def test_sensor_never_writes_the_ledger(tmp_path: Path) -> None:
    f = tmp_path / "source.md"
    f.write_text("x", encoding="utf-8")
    ledger = _ledger_with({"kind": "file-digest", "path": str(f), "sha256": _sha(f)})
    ledger_path = tmp_path / "ledger.yaml"
    ledger_path.write_text(yaml.safe_dump(ledger, sort_keys=False), encoding="utf-8")
    before = ledger_path.read_bytes()
    verify_evidence(yaml.safe_load(ledger_path.read_text(encoding="utf-8")))
    assert ledger_path.read_bytes() == before


def test_append_fails_loud_when_entries_not_last(tmp_path: Path) -> None:
    """Regression: the byte-append assumes entries is the last top-level key.
    If a curation puts another key after entries, the append must fail loud
    and roll back, never silently land the entry outside the list."""
    from resume_engine.ledger import append_entry

    f = tmp_path / "source.md"
    f.write_text("x", encoding="utf-8")
    ledger = _ledger_with({"kind": "file-digest", "path": str(f), "sha256": _sha(f)})
    ledger["derived_from"] = {"source": "test"}  # appended AFTER entries
    ledger_path = tmp_path / "profile/experience-ledger.v1.yaml"
    ledger_path.parent.mkdir(parents=True)
    ledger_path.write_text(yaml.safe_dump(ledger, sort_keys=False), encoding="utf-8")
    before = ledger_path.read_bytes()
    candidate = tmp_path / "candidate.yaml"
    candidate_entry = {
        "id": "exp-9999-orphan", "kind": "self-directed", "title": "Orphan",
        "role": "engineer", "dates": {"start": "2026-01", "end": "present"},
        "what": "w", "significance": "s", "skills": ["testing"], "maturity": "development",
        "sensitivity": "application-safe",
        "evidence": [{"kind": "repo-commit", "repo": "example/repo", "ref": "c" * 40}],
        "recorded": "2026-12-07",
    }
    candidate.write_text(yaml.safe_dump(candidate_entry, sort_keys=False), encoding="utf-8")
    ok, errors = append_entry(tmp_path, candidate)
    assert not ok
    assert any(("did not land in entries" in e) or ("unparseable" in e) for e in errors)
    assert ledger_path.read_bytes() == before  # rolled back byte-for-byte
