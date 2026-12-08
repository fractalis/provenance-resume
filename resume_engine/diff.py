"""Review delta: drift's authorized twin.

`check` asks "does disk match canonical right now" (drift = unauthorized
divergence). `diff` asks "what changed since the committed baseline" (evolution
= authorized change). Both re-derive from canonical; neither writes anything.

The baseline is the last committed artifact (git show HEAD:<path>): the version
the owner reviewed. The current state is re-derived in memory. The delta reports
digest movement, selection changes, authored-voice changes, and (with --text)
the full unified diff of the rendered resume.

This is a report, not a gate: it always exits 0 and carries a status
(new | changed | unchanged). It never touches the ledger or the spec.
"""

from __future__ import annotations

import difflib
import json
import subprocess
from pathlib import Path

from .ledger import LEDGER_REL
from .render import OUT_REL, SPEC_REL, render_projection, sha256_bytes


def _baseline(root: Path, rel: Path) -> bytes | None:
    try:
        return subprocess.run(
            ["git", "show", f"HEAD:{rel.as_posix()}"],
            cwd=root, capture_output=True, check=True, timeout=15,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        return None


def _selection_delta(base: list[str], cur: list[str]) -> dict:
    added = [x for x in cur if x not in base]
    removed = [x for x in base if x not in cur]
    reordered = not added and not removed and base != cur
    return {"added": added, "removed": removed, "reordered": reordered}


def diff_projection(root: Path, proj: dict, ledger: dict, person: dict,
                    ledger_sha: str, spec_sha: str, base_spec: dict | None,
                    with_text: bool = False) -> dict:
    pid = proj["id"]
    cur = render_projection(root, proj, ledger, person, ledger_sha, spec_sha)
    cur_manifest = json.loads(cur["manifest.json"])
    base_manifest_bytes = _baseline(root, OUT_REL / pid / "manifest.json")
    base_md = _baseline(root, OUT_REL / pid / "resume.md")

    if base_manifest_bytes is None:
        report = {"projection": pid, "status": "new",
                  "note": "no committed baseline; this projection is new since HEAD"}
        if with_text:
            report["text_diff"] = []
        return report

    base_manifest = json.loads(base_manifest_bytes)
    base_proj = None
    if base_spec:
        base_proj = next((p for p in base_spec.get("projections", []) if p.get("id") == pid), None)

    voice = {"headline_changed": False, "summary_changed": False}
    if base_proj:
        voice["headline_changed"] = base_proj.get("headline") != proj.get("headline")
        voice["summary_changed"] = base_proj.get("summary") != proj.get("summary")

    selection = {
        "entries": _selection_delta(base_manifest.get("entries", []), cur_manifest.get("entries", [])),
        "footnotes": _selection_delta(base_manifest.get("footnotes", []), cur_manifest.get("footnotes", [])),
    }
    digests = {
        "ledger": {"baseline": base_manifest.get("ledger_sha256"), "current": ledger_sha,
                   "changed": base_manifest.get("ledger_sha256") != ledger_sha},
        "spec": {"baseline": base_manifest.get("spec_sha256"), "current": spec_sha,
                 "changed": base_manifest.get("spec_sha256") != spec_sha},
    }
    text_diff = []
    if with_text and base_md is not None:
        text_diff = list(difflib.unified_diff(
            base_md.decode("utf-8").splitlines(),
            cur["resume.md"].decode("utf-8").splitlines(),
            fromfile=f"HEAD:{pid}/resume.md", tofile=f"current:{pid}/resume.md", lineterm="",
        ))
    changed = (digests["ledger"]["changed"] or digests["spec"]["changed"]
               or voice["headline_changed"] or voice["summary_changed"]
               or any(selection[k]["added"] or selection[k]["removed"] or selection[k]["reordered"]
                      for k in selection)
               or bool(text_diff))
    report = {
        "projection": pid,
        "status": "changed" if changed else "unchanged",
        "digests": digests,
        "selection": selection,
        "voice": voice,
    }
    if with_text:
        report["text_diff"] = text_diff
    return report


def diff_all(root: Path, with_text: bool = False) -> list[dict]:
    from .ledger import load_ledger
    from .render import load_person, load_spec

    ledger = load_ledger(root)
    spec = load_spec(root)
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((root / SPEC_REL).read_bytes())
    base_spec_bytes = _baseline(root, SPEC_REL)
    base_spec = None
    if base_spec_bytes is not None:
        import yaml
        base_spec = yaml.safe_load(base_spec_bytes)
    return [diff_projection(root, p, ledger, person, ledger_sha, spec_sha, base_spec, with_text)
            for p in spec["projections"]]


def format_diff(reports: list[dict]) -> str:
    lines = []
    for r in reports:
        lines.append(f"{r['projection']}: {r['status']}")
        if r["status"] == "new":
            lines.append(f"  {r.get('note', '')}")
            continue
        d = r["digests"]
        lines.append(f"  ledger: {'moved ' + d['ledger']['baseline'][:12] + ' -> ' + d['ledger']['current'][:12] if d['ledger']['changed'] else 'unchanged'}")
        lines.append(f"  spec:   {'moved ' + d['spec']['baseline'][:12] + ' -> ' + d['spec']['current'][:12] if d['spec']['changed'] else 'unchanged'}")
        for key in ("entries", "footnotes"):
            sel = r["selection"][key]
            bits = []
            if sel["added"]:
                bits.append("+" + ", ".join(sel["added"]))
            if sel["removed"]:
                bits.append("-" + ", ".join(sel["removed"]))
            if sel["reordered"]:
                bits.append("reordered")
            lines.append(f"  {key}: {'; '.join(bits) if bits else 'unchanged'}")
        v = r["voice"]
        voice_bits = [k for k in ("headline_changed", "summary_changed") if v[k]]
        lines.append(f"  voice: {', '.join(voice_bits) if voice_bits else 'unchanged (held)'}")
        for line in r.get("text_diff", []):
            lines.append("  " + line)
    return "\n".join(lines)
