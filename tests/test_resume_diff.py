"""Review-delta tests: baseline statuses, selection/voice deltas, read-only guarantee."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from resume_engine.diff import diff_all, format_diff
from resume_engine.ledger import LEDGER_REL, append_entry, load_ledger
from resume_engine.render import SPEC_REL, CANONICAL_REL, render_all


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _committed_baseline(tmp_path: Path) -> Path:
    root = tmp_path
    src_root = Path(__file__).resolve().parents[1]
    for rel in (LEDGER_REL, SPEC_REL, CANONICAL_REL, Path("profile/public-person.yaml")):
        src = src_root / rel
        if not src.exists():
            continue  # public-repo mode: no canonical profile
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    render_all(root)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "baseline")
    return root


def test_no_baseline_is_new(tmp_path: Path) -> None:
    root = tmp_path
    src_root = Path(__file__).resolve().parents[1]
    for rel in (LEDGER_REL, SPEC_REL, CANONICAL_REL, Path("profile/public-person.yaml")):
        src = src_root / rel
        if not src.exists():
            continue
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    reports = diff_all(root)
    assert reports and all(r["status"] == "new" for r in reports)
    assert "no committed baseline" in format_diff(reports)


def test_unchanged_baseline(tmp_path: Path) -> None:
    root = _committed_baseline(tmp_path)
    reports = diff_all(root)
    assert all(r["status"] == "unchanged" for r in reports)
    assert all(not r["voice"]["headline_changed"] and not r["voice"]["summary_changed"] for r in reports)


def test_append_shows_selection_and_digest_delta(tmp_path: Path) -> None:
    root = _committed_baseline(tmp_path)
    candidate = tmp_path / "candidate.yaml"
    candidate.write_text(yaml.safe_dump({
        "id": "exp-9000-diff-test", "kind": "self-directed", "title": "Diff test work",
        "role": "engineer", "dates": {"start": "2026-12", "end": "present"},
        "what": "w", "significance": "s", "skills": ["testing"], "maturity": "development",
        "sensitivity": "application-safe",
        "evidence": [{"kind": "repo-commit", "repo": "example/repo", "ref": "b" * 40}],
        "recorded": "2026-12-06",
    }, sort_keys=False), encoding="utf-8")
    ok, errors = append_entry(root, candidate)
    assert ok, errors
    spec = yaml.safe_load((root / SPEC_REL).read_text(encoding="utf-8"))
    spec["projections"][0]["entry_ids"].append("exp-9000-diff-test")
    (root / SPEC_REL).write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    render_all(root)
    reports = {r["projection"]: r for r in diff_all(root)}
    first = spec["projections"][0]["id"]
    assert reports[first]["status"] == "changed"
    assert "exp-9000-diff-test" in reports[first]["selection"]["entries"]["added"]
    assert reports[first]["digests"]["ledger"]["changed"]
    assert reports[first]["digests"]["spec"]["changed"]
    # Other projections: ledger digest moved, but their selection is unchanged.
    for pid, r in reports.items():
        if pid != first:
            assert r["digests"]["ledger"]["changed"]
            assert not r["selection"]["entries"]["added"]


def test_voice_change_detected_and_held_otherwise(tmp_path: Path) -> None:
    root = _committed_baseline(tmp_path)
    spec = yaml.safe_load((root / SPEC_REL).read_text(encoding="utf-8"))
    spec["projections"][0]["headline"] = "A changed headline for the delta test."
    (root / SPEC_REL).write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    reports = {r["projection"]: r for r in diff_all(root)}
    first = spec["projections"][0]["id"]
    assert reports[first]["voice"]["headline_changed"]
    assert not reports[first]["voice"]["summary_changed"]
    for pid, r in reports.items():
        if pid != first:
            assert not r["voice"]["headline_changed"] and not r["voice"]["summary_changed"]


def test_text_diff_and_read_only(tmp_path: Path) -> None:
    root = _committed_baseline(tmp_path)
    spec = yaml.safe_load((root / SPEC_REL).read_text(encoding="utf-8"))
    spec["projections"][0]["summary"] = "A changed summary to force a text delta."
    (root / SPEC_REL).write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
    render_all(root)
    # Snapshot every canonical + artifact byte before diff.
    tracked = [LEDGER_REL, SPEC_REL]
    before = {rel: (root / rel).read_bytes() for rel in tracked}
    art = root / "artifacts/resume-engine"
    art_before = {p.relative_to(root): p.read_bytes() for p in art.rglob("*") if p.is_file()}
    reports = diff_all(root, with_text=True)
    first = spec["projections"][0]["id"]
    td = next(r for r in reports if r["projection"] == first)["text_diff"]
    assert any(line.startswith("+") and "changed summary" in line for line in td)
    # diff wrote nothing.
    assert {rel: (root / rel).read_bytes() for rel in tracked} == before
    assert {p.relative_to(root): p.read_bytes() for p in art.rglob("*") if p.is_file()} == art_before
