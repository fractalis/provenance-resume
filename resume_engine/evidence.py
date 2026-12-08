"""Evidence-freshness sensor: re-check locators without touching the ledger.

DESIGN.md section 3: evidence locators are recording-time snapshots. A digest
that drifts later means the source moved, not that the entry was wrong. This
module performs the separate, read-only re-verification act and reports what
it observes. It NEVER writes the ledger: corrections are new entries with
`supersedes`, owner-directed, through the append CLI.

Statuses:
  match      file digest unchanged since recording
  moved      living source exists but its digest differs (expected; snapshot stands)
  present    recorded repo commit still resolves (HEAD movement is not drift)
  absent     path/repo gone, or recorded commit no longer reachable
  fact-gone  cited file exists but the fact_id no longer appears in it
  unchecked  remote locator not verifiable from this seat (honest gap, not absence)

Gate semantics: absent / fact-gone fail; moved / present / match / unchecked pass.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import yaml


def _expand(path: str) -> Path:
    return Path(path).expanduser()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_remote(repo: str) -> bool:
    return repo.startswith(("http://", "https://", "git@", "ssh://"))


def check_locator(ev: dict) -> tuple[str, str]:
    """Return (status, detail) for one evidence locator. Pure read."""
    kind = ev.get("kind")
    if kind == "unchecked":
        return "unchecked", ev.get("note", "curated locator; not verifiable from this seat")
    if kind == "repo-commit":
        repo = ev.get("repo", "")
        ref = ev.get("ref", "")
        if _is_remote(repo):
            return "unchecked", f"remote repo {repo}; not verifiable from this seat"
        repo_path = _expand(repo)
        if not repo_path.is_dir():
            return "absent", f"repo path missing: {repo}"
        try:
            subprocess.run(
                ["git", "-C", str(repo_path), "cat-file", "-e", f"{ref}^{{commit}}"],
                capture_output=True, check=True, timeout=15,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
            return "absent", f"commit {ref[:12]} not reachable in {repo}"
        return "present", f"commit {ref[:12]} resolves in {repo}"
    if kind == "file-digest":
        path = _expand(ev.get("path", ""))
        if not path.is_file():
            return "absent", f"file missing: {ev.get('path')}"
        current = _sha256(path)
        if current == ev.get("sha256"):
            return "match", f"digest unchanged: {ev.get('path')}"
        return "moved", f"living source moved: {ev.get('path')} (recorded {ev.get('sha256', '')[:12]}, now {current[:12]})"
    if kind == "canonical-fact":
        path = _expand(ev.get("path", ""))
        if not path.is_file():
            return "absent", f"cited file missing: {ev.get('path')}"
        current = _sha256(path)
        fact_id = ev.get("fact_id", "")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            return "absent", f"cited file unparseable: {ev.get('path')}"
        facts = data.get("facts", []) if isinstance(data, dict) else []
        if not any(isinstance(f, dict) and f.get("id") == fact_id for f in facts):
            return "fact-gone", f"fact_id '{fact_id}' no longer in {ev.get('path')}"
        if current != ev.get("sha256"):
            return "moved", f"cited file moved but fact '{fact_id}' stands: {ev.get('path')}"
        return "match", f"fact '{fact_id}' and digest unchanged: {ev.get('path')}"
    return "absent", f"unknown locator kind: {kind}"


def verify_evidence(ledger: dict) -> dict:
    """Read-only freshness report over every entry's locators."""
    rows = []
    counts: dict[str, int] = {}
    for entry in ledger.get("entries", []):
        for ev in entry.get("evidence", []):
            status, detail = check_locator(ev)
            counts[status] = counts.get(status, 0) + 1
            rows.append({"entry": entry["id"], "kind": ev.get("kind"), "status": status, "detail": detail})
    failing = counts.get("absent", 0) + counts.get("fact-gone", 0)
    return {"rows": rows, "counts": counts, "ok": failing == 0, "failing": failing}


def format_report(report: dict) -> str:
    lines = []
    for row in report["rows"]:
        lines.append(f"  [{row['status']:9}] {row['entry']} · {row['kind']}: {row['detail']}")
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(report["counts"].items()))
    lines.append(f"evidence freshness: {counts}")
    lines.append("gate: " + ("PASS (moved sources are informational; the snapshot stands)"
                             if report["ok"] else f"FAIL ({report['failing']} dangling locator(s))"))
    return "\n".join(lines)
