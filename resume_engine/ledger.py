"""Experience ledger: load, validate, append-only enforcement.

The ledger (profile/experience-ledger.v1.yaml) is the canonical record of
work experience. Entries are appended as work lands; no entry is edited,
reordered, or deleted. Corrections are new entries carrying `supersedes`.
"""

from __future__ import annotations

import datetime
import re
import subprocess
from pathlib import Path

import yaml

LEDGER_REL = Path("profile/experience-ledger.v1.yaml")

KINDS = {"self-directed", "professional-footnote"}
ROLES = {"architect", "orchestrator", "engineer", "researcher", "founder"}
MATURITIES = {
    "production-employment",
    "deployed",
    "development",
    "design",
    "analysis",
    "public-writing",
}
SENSITIVITIES = {"application-safe", "private"}
EVIDENCE_KINDS = {"repo-commit", "file-digest", "canonical-fact", "unchecked"}
REQUIRED_FIELDS = (
    "id",
    "kind",
    "title",
    "role",
    "dates",
    "what",
    "significance",
    "skills",
    "maturity",
    "sensitivity",
    "evidence",
    "recorded",
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")


def load_ledger(root: Path) -> dict:
    return yaml.safe_load((root / LEDGER_REL).read_text(encoding="utf-8"))


def _date_ok(value: object) -> bool:
    return isinstance(value, str) and (value == "present" or bool(_DATE_RE.match(value)))


def _date_key(value: str) -> str:
    # 'present' sorts after any concrete date; pad YYYY-MM to YYYY-MM-01.
    if value == "present":
        return "9999-99-99"
    return value if len(value) == 10 else value + "-01"


def validate_entry(entry: dict, index: int) -> list[str]:
    errors: list[str] = []
    label = entry.get("id") or f"entry[{index}]"
    for field in REQUIRED_FIELDS:
        if field not in entry or entry[field] in (None, "", []):
            errors.append(f"{label}: missing required field '{field}'")
    if errors:
        return errors
    if entry["kind"] not in KINDS:
        errors.append(f"{label}: kind '{entry['kind']}' not in {sorted(KINDS)}")
    if entry["role"] not in ROLES:
        errors.append(f"{label}: role '{entry['role']}' not in {sorted(ROLES)}")
    if entry["maturity"] not in MATURITIES:
        errors.append(f"{label}: maturity '{entry['maturity']}' not in {sorted(MATURITIES)}")
    if entry["sensitivity"] not in SENSITIVITIES:
        errors.append(f"{label}: sensitivity '{entry['sensitivity']}' not in {sorted(SENSITIVITIES)}")
    dates = entry["dates"]
    if not isinstance(dates, dict) or not _date_ok(dates.get("start")) or not _date_ok(
        dates.get("end")
    ):
        errors.append(f"{label}: dates must have start/end as YYYY-MM, YYYY-MM-DD, or 'present'")
    elif _date_key(dates["start"]) > _date_key(dates["end"]):
        errors.append(f"{label}: dates.start after dates.end")
    if not isinstance(entry["skills"], list) or not all(
        isinstance(s, str) and s for s in entry["skills"]
    ):
        errors.append(f"{label}: skills must be a non-empty list of strings")
    if not _date_ok(entry["recorded"]) or entry["recorded"] == "present":
        errors.append(f"{label}: recorded must be a concrete date")
    evidence = entry["evidence"]
    if not isinstance(evidence, list) or not evidence:
        errors.append(f"{label}: evidence must be a non-empty locator list")
    else:
        for i, ev in enumerate(evidence):
            kind = ev.get("kind")
            if kind not in EVIDENCE_KINDS:
                errors.append(f"{label}: evidence[{i}] kind '{kind}' not in {sorted(EVIDENCE_KINDS)}")
                continue
            if kind == "repo-commit" and not (ev.get("repo") and ev.get("ref")):
                errors.append(f"{label}: evidence[{i}] repo-commit needs repo and ref")
            if kind == "file-digest" and not (ev.get("path") and ev.get("sha256")):
                errors.append(f"{label}: evidence[{i}] file-digest needs path and sha256")
            if kind == "canonical-fact" and not (
                ev.get("path") and ev.get("fact_id") and ev.get("sha256")
            ):
                errors.append(f"{label}: evidence[{i}] canonical-fact needs path, fact_id, sha256")
            if kind == "unchecked" and not ev.get("note"):
                errors.append(f"{label}: evidence[{i}] unchecked needs an honesty note")
    return errors


def validate_ledger(data: dict) -> list[str]:
    errors: list[str] = []
    if data.get("schema") != "experience-ledger/v1":
        errors.append("ledger: schema must be experience-ledger/v1")
    if data.get("append_only") is not True:
        errors.append("ledger: append_only must be true")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        return errors + ["ledger: entries must be a non-empty list"]
    seen: dict[str, int] = {}
    for i, entry in enumerate(entries):
        errors.extend(validate_entry(entry, i))
        eid = entry.get("id")
        if eid in seen:
            errors.append(f"ledger: duplicate id '{eid}'")
        seen[eid] = i
    for i, entry in enumerate(entries):
        target = entry.get("supersedes")
        if target is not None:
            if target not in seen:
                errors.append(f"{entry.get('id')}: supersedes unknown id '{target}'")
            elif seen[target] >= i:
                errors.append(f"{entry.get('id')}: supersedes must reference an earlier entry")
    return errors


def committed_prefix_status(root: Path, data: dict) -> tuple[str, list[str]]:
    """Append-only mechanical check against the last committed ledger.

    Returns (status, errors). Status is 'ok', 'drift', or 'not-run (reason)'.
    The committed entries must be an exact content prefix of the working
    entries: appends only, never edits, reorders, or deletions.
    """
    try:
        prior_bytes = subprocess.run(
            ["git", "show", f"HEAD:{LEDGER_REL.as_posix()}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "not-run (no committed ledger at HEAD)", []
    prior = yaml.safe_load(prior_bytes)
    prior_entries = prior.get("entries", [])
    current_entries = data.get("entries", [])
    if len(current_entries) < len(prior_entries):
        return "drift", ["append-only: entries were deleted (working list shorter than committed)"]
    if current_entries[: len(prior_entries)] != prior_entries:
        return "drift", ["append-only: committed entries were edited or reordered"]
    return "ok", []


def active_entries(data: dict) -> list[dict]:
    """Entries not superseded by a later correction."""
    superseded = {e["supersedes"] for e in data["entries"] if e.get("supersedes")}
    return [e for e in data["entries"] if e["id"] not in superseded]


def append_entry(root: Path, candidate_path: Path) -> tuple[bool, list[str]]:
    """The only write path to the ledger: validate, then byte-append.

    Existing bytes are preserved except the top-level `updated:` line, so
    comments and history survive verbatim. The renderer never writes here.
    """
    ledger_path = root / LEDGER_REL
    data = load_ledger(root)
    candidate = yaml.safe_load(candidate_path.read_text(encoding="utf-8"))
    if not isinstance(candidate, dict):
        return False, ["append: candidate must be a single YAML mapping (one entry)"]
    errors = validate_entry(candidate, len(data["entries"]))
    if any(e["id"] == candidate.get("id") for e in data["entries"]):
        errors.append(f"append: id '{candidate.get('id')}' already exists; ids are never reused")
    if errors:
        return False, errors
    original = ledger_path.read_text(encoding="utf-8")
    text = original
    if not text.endswith("\n"):
        text += "\n"
    block = yaml.dump(
        [candidate], indent=2, sort_keys=False, allow_unicode=True, width=100, default_flow_style=False
    )
    block = "".join("  " + line if line.strip() else line for line in block.splitlines(keepends=True))
    recorded = candidate["recorded"]
    text = re.sub(r"(?m)^updated:.*$", f"updated: '{recorded}'", text, count=1)
    ledger_path.write_text(text + block, encoding="utf-8")
    # Re-validate the whole ledger after the append; roll back on any failure.
    try:
        after = load_ledger(root)
    except yaml.YAMLError as exc:
        ledger_path.write_text(original, encoding="utf-8")
        return False, [f"append: ledger unparseable after append; rolled back ({exc})"]
    post_errors = validate_ledger(after)
    # Closed-loop: verify the append's own effect. The byte-append assumes
    # `entries` is the last top-level key; if it is not, the block lands
    # outside the list. That must fail loud, never pass silently.
    if not any(e.get("id") == candidate.get("id") for e in after.get("entries", [])):
        post_errors.append(
            "append: entry did not land in entries (entries must be the last top-level key); rolled back"
        )
    if post_errors:
        ledger_path.write_text(original, encoding="utf-8")
        return False, post_errors
    return True, []


def today() -> str:
    return datetime.date.today().isoformat()
