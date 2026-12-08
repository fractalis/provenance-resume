"""Deterministic projection rendering: ledger + spec -> resume artifacts.

Per docs/DESIGN.md: no wall-clock anywhere in the output; two renders of the
same inputs are byte-identical. Every artifact carries the ledger and spec
digests. `check` re-derives and compares; a hand-patched artifact is drift.
"""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import yaml

from . import __version__
from .ledger import LEDGER_REL, active_entries, load_ledger

SPEC_REL = Path("resume_engine/projections.v1.yaml")
CANONICAL_REL = Path("profile/canonical-profile.yaml")
OUT_REL = Path("artifacts/resume-engine")
CONTACT_KEYS = {"location", "email", "public_links"}
LINK_ORDER = ("website", "portfolio", "github", "linkedin", "professional_social")
LINK_LABELS = {
    "website": "Web",
    "portfolio": "Portfolio",
    "github": "GitHub",
    "linkedin": "LinkedIn",
    "professional_social": "Writing",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_spec(root: Path) -> dict:
    return yaml.safe_load((root / SPEC_REL).read_text(encoding="utf-8"))


def load_person(root: Path) -> dict:
    canonical_path = root / CANONICAL_REL
    public_path = root / Path("profile/public-person.yaml")
    if canonical_path.exists():
        canonical = yaml.safe_load(canonical_path.read_text(encoding="utf-8"))
        person = canonical["person"]
    elif public_path.exists():
        # Public-repo mode: the curated public person block is the contact
        # authority. It carries no phone by construction (content boundary).
        person = yaml.safe_load(public_path.read_text(encoding="utf-8"))["person"]
    else:
        raise FileNotFoundError(
            f"no person source: neither {CANONICAL_REL} nor profile/public-person.yaml exists"
        )
    # Phone is never read into a rendering path: canonical policy is
    # application-package-only, and packets go through employment_ops.
    return {
        "name": person["name"],
        "location": person.get("location", ""),
        "email": person.get("contact", {}).get("email", ""),
        "public_profiles": person.get("public_profiles", {}),
    }


def validate_spec(spec: dict, ledger: dict) -> list[str]:
    errors: list[str] = []
    if spec.get("schema") != "resume-projections/v1":
        errors.append("spec: schema must be resume-projections/v1")
    by_id = {e["id"]: e for e in active_entries(ledger)}
    projections = spec.get("projections")
    if not isinstance(projections, list) or not projections:
        return errors + ["spec: projections must be a non-empty list"]
    seen: set[str] = set()
    for proj in projections:
        pid = proj.get("id", "?")
        if pid in seen:
            errors.append(f"spec: duplicate projection id '{pid}'")
        seen.add(pid)
        for field in ("audience", "headline", "summary"):
            if not proj.get(field):
                errors.append(f"spec[{pid}]: missing '{field}'")
        for field, kind in (("entry_ids", "self-directed"), ("footnote_ids", "professional-footnote")):
            ids = proj.get(field)
            if not isinstance(ids, list) or not ids:
                errors.append(f"spec[{pid}]: {field} must be a non-empty list")
                continue
            for eid in ids:
                entry = by_id.get(eid)
                if entry is None:
                    errors.append(f"spec[{pid}]: {field} references unknown/superseded id '{eid}'")
                elif entry["kind"] != kind:
                    errors.append(f"spec[{pid}]: {field} references '{eid}' of kind '{entry['kind']}'")
                elif entry["sensitivity"] != "application-safe":
                    errors.append(f"spec[{pid}]: {field} references private entry '{eid}'")
        contact = proj.get("contact", {})
        if not isinstance(contact, dict) or set(contact) - CONTACT_KEYS:
            errors.append(f"spec[{pid}]: contact keys must be within {sorted(CONTACT_KEYS)}")
    return errors


def _dates_str(entry: dict) -> str:
    start, end = entry["dates"]["start"], entry["dates"]["end"]
    if start == end:
        return start
    return f"{start} to {end}" if end != "present" else f"{start} to present"


def _evidence_str(ev: dict) -> str:
    if ev["kind"] == "repo-commit":
        return f"{ev['repo']} @ {ev['ref'][:12]}"
    if ev["kind"] == "file-digest":
        return f"{ev['path']} (sha256:{ev['sha256'][:12]})"
    if ev["kind"] == "unchecked":
        preserved = ev.get("sha256") or ev.get("ref") or ev.get("fact_id") or ""
        tail = f" [{str(preserved)[:16]}]" if preserved else ""
        return f"unchecked: {ev.get('note', 'no note')}{tail}"
    return f"{ev['path']} #{ev['fact_id']} (sha256:{ev['sha256'][:12]})"


def _skills_union(entries: list[dict]) -> list[str]:
    seen: dict[str, None] = {}
    for entry in entries:
        for skill in entry["skills"]:
            seen.setdefault(skill, None)
    return list(seen)


def _contact_lines(person: dict, contact: dict) -> list[str]:
    lines = []
    if contact.get("location") and person["location"]:
        lines.append(person["location"])
    if contact.get("email") and person["email"]:
        lines.append(person["email"])
    if contact.get("public_links"):
        for key in LINK_ORDER:
            value = person["public_profiles"].get(key)
            if value:
                lines.append(f"{LINK_LABELS[key]}: {value}")
    return lines


def render_markdown(proj: dict, ledger: dict, person: dict, ledger_sha: str, spec_sha: str) -> str:
    by_id = {e["id"]: e for e in active_entries(ledger)}
    entries = [by_id[eid] for eid in proj["entry_ids"]]
    footnotes = [by_id[fid] for fid in proj["footnote_ids"]]
    parts: list[str] = []
    parts.append(f"# {person['name']}")
    parts.append("")
    parts.append(proj["headline"].strip())
    parts.append("")
    parts.append(" · ".join(_contact_lines(person, proj.get("contact", {}))))
    parts.append("")
    parts.append(proj["summary"].strip())
    parts.append("")
    parts.append("## Self-directed work")
    for entry in entries:
        parts.append("")
        org = f", {entry['organization']}" if entry.get("organization") else ""
        parts.append(f"### {entry['title']} ({entry['role']}{org})")
        parts.append(f"{_dates_str(entry)} · maturity: {entry['maturity']}")
        parts.append("")
        parts.append(entry["what"].strip())
        parts.append("")
        parts.append(f"Significance: {entry['significance'].strip()}")
        parts.append("")
        parts.append("Skills: " + ", ".join(entry["skills"]))
        if entry.get("notes"):
            parts.append("")
            parts.append(f"Note: {entry['notes'].strip()}")
        parts.append("")
        parts.append("Evidence: " + "; ".join(_evidence_str(ev) for ev in entry["evidence"]))
    parts.append("")
    parts.append("## Professional history")
    parts.append("")
    for fn in footnotes:
        parts.append(
            f"- **{fn['title']}, {fn['organization']}** ({_dates_str(fn)}): {fn['what'].strip()}"
        )
    parts.append("")
    parts.append("## Skills")
    parts.append("")
    parts.append(", ".join(_skills_union(entries + footnotes)))
    parts.append("")
    parts.append("---")
    parts.append(
        f"Derived from {LEDGER_REL.as_posix()} (sha256:{ledger_sha[:16]}) · "
        f"{SPEC_REL.as_posix()} (sha256:{spec_sha[:16]}) · ledger updated {ledger['updated']} · "
        "derived, never hand-edited · re-render: python3 -m resume_engine render"
    )
    parts.append("")
    return "\n".join(parts)


def render_html(proj: dict, ledger: dict, person: dict, ledger_sha: str, spec_sha: str) -> str:
    esc = lambda s: html.escape(str(s))  # noqa: E731
    by_id = {e["id"]: e for e in active_entries(ledger)}
    entries = [by_id[eid] for eid in proj["entry_ids"]]
    footnotes = [by_id[fid] for fid in proj["footnote_ids"]]
    contact = " · ".join(esc(x) for x in _contact_lines(person, proj.get("contact", {})))
    work = []
    for entry in entries:
        org = f", {esc(entry['organization'])}" if entry.get("organization") else ""
        notes = (
            f"<p class='note'>Note: {esc(entry['notes'].strip())}</p>" if entry.get("notes") else ""
        )
        evidence = "; ".join(esc(_evidence_str(ev)) for ev in entry["evidence"])
        work.append(f"""
<div class="entry">
<h3>{esc(entry['title'])} <span class="muted">({esc(entry['role'])}{org})</span></h3>
<p class="muted">{esc(_dates_str(entry))} · maturity: {esc(entry['maturity'])}</p>
<p>{esc(entry['what'].strip())}</p>
<p><b>Significance:</b> {esc(entry['significance'].strip())}</p>
<p class="muted">Skills: {esc(', '.join(entry['skills']))}</p>
{notes}
<p class="evidence">Evidence: {evidence}</p>
</div>""")
    fn_rows = "".join(
        f"<li><b>{esc(fn['title'])}, {esc(fn['organization'])}</b> "
        f"<span class='muted'>({esc(_dates_str(fn))})</span>: {esc(fn['what'].strip())}</li>"
        for fn in footnotes
    )
    skills = esc(", ".join(_skills_union(entries + footnotes)))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{esc(person['name'])} — {esc(proj['id'])}</title>
<!-- Derived from {LEDGER_REL.as_posix()} sha256:{ledger_sha} and {SPEC_REL.as_posix()} sha256:{spec_sha}. Never hand-edit. -->
<style>
  body {{ font-family: Georgia, 'Times New Roman', serif; margin: 0; background: #fdfdfb; color: #1c1c22; }}
  .wrap {{ max-width: 860px; margin: 0 auto; padding: 40px 28px; }}
  h1 {{ font-weight: normal; letter-spacing: .5px; margin-bottom: 4px; }}
  h2 {{ font-weight: normal; border-bottom: 1px solid #d8d4c8; padding-bottom: 4px; margin-top: 34px; }}
  h3 {{ margin-bottom: 2px; font-size: 1.05em; }}
  .headline {{ font-size: 1.05em; color: #444; margin-top: 0; }}
  .muted {{ color: #6b6b72; font-size: .88em; }}
  .note {{ color: #7a5c00; font-size: .88em; }}
  .evidence {{ font-family: ui-monospace, monospace; font-size: .78em; color: #5a5a64; word-break: break-all; }}
  .entry {{ margin-bottom: 22px; }}
  li {{ margin: 7px 0; }}
  .stamp {{ border-top: 1px solid #d8d4c8; margin-top: 40px; padding-top: 10px;
           font-family: ui-monospace, monospace; font-size: .72em; color: #8a8a92; }}
  @media print {{ body {{ background: #fff; }} .wrap {{ padding: 0; }} }}
</style></head><body><div class="wrap">
<h1>{esc(person['name'])}</h1>
<p class="headline">{esc(proj['headline'].strip())}</p>
<p class="muted">{contact}</p>
<p>{esc(proj['summary'].strip())}</p>
<h2>Self-directed work</h2>
{''.join(work)}
<h2>Professional history</h2>
<ul>{fn_rows}</ul>
<h2>Skills</h2>
<p>{skills}</p>
<div class="stamp">ledger sha256:{ledger_sha[:16]} · spec sha256:{spec_sha[:16]} · ledger updated {esc(ledger['updated'])} · derived, never hand-edited · re-render: python3 -m resume_engine render</div>
</div></body></html>
"""


def render_projection(root: Path, proj: dict, ledger: dict, person: dict,
                      ledger_sha: str, spec_sha: str) -> dict[str, bytes]:
    md = render_markdown(proj, ledger, person, ledger_sha, spec_sha)
    html_doc = render_html(proj, ledger, person, ledger_sha, spec_sha)
    manifest = {
        "schema": "resume-projection-manifest/v1",
        "projection": proj["id"],
        "renderer_version": __version__,
        "ledger_path": LEDGER_REL.as_posix(),
        "ledger_sha256": ledger_sha,
        "ledger_updated": ledger["updated"],
        "spec_path": SPEC_REL.as_posix(),
        "spec_sha256": spec_sha,
        "entries": list(proj["entry_ids"]),
        "footnotes": list(proj["footnote_ids"]),
        "outputs": {
            "resume.md": sha256_bytes(md.encode("utf-8")),
            "resume.html": sha256_bytes(html_doc.encode("utf-8")),
        },
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return {
        "resume.md": md.encode("utf-8"),
        "resume.html": html_doc.encode("utf-8"),
        "manifest.json": manifest_bytes,
    }


def render_portfolio(root: Path, ledger: dict, spec: dict, person: dict,
                   ledger_sha: str, spec_sha: str) -> dict[str, bytes]:
    """The self-demonstration surface: the engine as the portfolio piece.

    Derived from the ledger and spec only; deterministic; digest-stamped.
    Recorded check results live in the receipts, not here, so this page
    never goes stale and never embeds an unrun measurement.
    """
    esc = lambda s: html.escape(str(s))  # noqa: E731
    entries = active_entries(ledger)
    self_directed = [e for e in entries if e["kind"] == "self-directed"]
    footnotes = [e for e in entries if e["kind"] == "professional-footnote"]
    maturities: dict[str, int] = {}
    for entry in entries:
        maturities[entry["maturity"]] = maturities.get(entry["maturity"], 0) + 1
    maturity_line = ", ".join(f"{k}: {v}" for k, v in sorted(maturities.items()))
    starts = sorted(e["dates"]["start"] for e in entries)
    span = f"{starts[0]} to present" if starts else "unknown"
    skills = _skills_union(entries)
    proj_rows = "".join(
        f"<tr><td class='mono'>{esc(p['id'])}</td>"
        f"<td>{esc(p['audience'].strip()[:140])}</td>"
        f"<td>{len(p['entry_ids'])} work entries, {len(p['footnote_ids'])} footnotes</td>"
        f"<td class='mono'>artifacts/resume-engine/{esc(p['id'])}/</td></tr>"
        for p in spec["projections"]
    )
    predicates = [
        ("A1", "Ledger schema: required fields, enums, unique ids, ordered dates", "python3 -m resume_engine validate"),
        ("A2", "Append-only: committed entries are an exact prefix; corrections via supersedes", "python3 -m resume_engine validate"),
        ("A3", "Evidence on every entry; every projection reference resolves", "python3 -m resume_engine validate"),
        ("A4", "Deterministic rendering; ledger and spec digests stamped on every artifact", "pytest tests/test_resume_engine.py"),
        ("A5", "On-disk artifacts match re-derivation; hand-patching is detected", "python3 -m resume_engine check"),
        ("A6", "No private entries, no phone, no superseded entries in any output", "pytest tests/test_resume_engine.py"),
        ("A7", "Every projection renders work entries, footnotes, and skills", "pytest tests/test_resume_engine.py"),
    ]
    pred_rows = "".join(
        f"<tr><td class='mono'>{pid}</td><td>{esc(desc)}</td><td class='mono'>{esc(cmd)}</td></tr>"
        for pid, desc, cmd in predicates
    )
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>The Resume Engine — {esc(person['name'])}</title>
<!-- Derived from {LEDGER_REL.as_posix()} sha256:{ledger_sha} and {SPEC_REL.as_posix()} sha256:{spec_sha}. Never hand-edit. -->
<style>
  body {{ font-family: Georgia, 'Times New Roman', serif; margin: 0; background: #fdfdfb; color: #1c1c22; }}
  .wrap {{ max-width: 900px; margin: 0 auto; padding: 40px 28px; }}
  h1 {{ font-weight: normal; letter-spacing: .5px; }}
  h2 {{ font-weight: normal; border-bottom: 1px solid #d8d4c8; padding-bottom: 4px; margin-top: 36px; }}
  .muted {{ color: #6b6b72; font-size: .9em; }}
  .mono {{ font-family: ui-monospace, monospace; font-size: .82em; }}
  table {{ border-collapse: collapse; width: 100%; font-size: .92em; }}
  th {{ text-align: left; border-bottom: 1px solid #c8c4b8; padding: 6px 8px; font-weight: normal; }}
  td {{ border-bottom: 1px solid #e8e4d8; padding: 7px 8px; vertical-align: top; }}
  .pipeline {{ background: #f4f2ea; border: 1px solid #d8d4c8; border-radius: 6px;
              padding: 16px 20px; font-family: ui-monospace, monospace; font-size: .85em; white-space: pre; overflow-x: auto; }}
  .claim {{ font-size: 1.1em; border-left: 3px solid #8a6d1a; padding-left: 16px; }}
  .stamp {{ border-top: 1px solid #d8d4c8; margin-top: 40px; padding-top: 10px;
           font-family: ui-monospace, monospace; font-size: .72em; color: #8a8a92; }}
  @media print {{ body {{ background: #fff; }} .wrap {{ padding: 0; }} }}
</style></head><body><div class="wrap">
<h1>The Resume Engine</h1>
<p class="muted">{esc(person['name'])} · Hearth &amp; Code · ledger updated {esc(ledger['updated'])}</p>
<p class="claim">My resume is generated from a provenance-bearing work ledger; here is the code.</p>
<p>Most resumes are assertions. This one is a derivation. Work experience lives in one
append-only ledger where every entry carries its evidence locators: repositories, commits,
file digests, canonical fact ids. Targeted resumes are projections of that ledger, one per
audience. The ledger is canonical; the resume is generated, digest-stamped, and never
hand-patched. When a rendered resume and the ledger disagree, the ledger is right and the
resume is re-derived.</p>

<h2>The pipeline</h2>
<div class="pipeline">experience-ledger.v1.yaml (append-only, evidence-bearing)
        │  validate: schema · evidence · git-prefix append-only check
        ▼
projections.v1.yaml (audience selection; never edits the ledger)
        │  render: deterministic, no wall-clock
        ▼
artifacts/resume-engine/&lt;audience&gt;/ (resume.md · resume.html · manifest.json)
        │  check: re-derive and compare bytes
        ▼
drift fails loudly → the artifact is re-derived, never patched</div>

<h2>The ledger, right now</h2>
<p>{len(entries)} live entries: {len(self_directed)} self-directed work, {len(footnotes)} professional
footnotes. Span: {esc(span)}. Maturity: {esc(maturity_line)}. {len(skills)} distinct skills exercised.
Every entry carries at least one evidence locator; imported records and untracked-file
evidence carry their honesty notes into the rendered output.</p>

<h2>The projections</h2>
<table>
<tr><th>id</th><th>audience</th><th>selection</th><th>outputs</th></tr>
{proj_rows}
</table>

<h2>The acceptance predicates</h2>
<table>
<tr><th>id</th><th>predicate</th><th>check</th></tr>
{pred_rows}
</table>
<p class="muted">Recorded results, including pre-existing failures honestly attributed, live in the
build receipts under docs/operations/ (verified:false, non-self-authorizing). This page
states the predicates and their commands; it embeds no unrun measurement.</p>

<h2>The code map</h2>
<table>
<tr><th>path</th><th>role</th></tr>
<tr><td class="mono">profile/experience-ledger.v1.yaml</td><td>canonical append-only ledger</td></tr>
<tr><td class="mono">resume_engine/projections.v1.yaml</td><td>audience specs (headline, summary, selection)</td></tr>
<tr><td class="mono">resume_engine/ledger.py</td><td>validation, git-prefix append-only check, byte-preserving append</td></tr>
<tr><td class="mono">resume_engine/render.py</td><td>deterministic md/html/manifest rendering, drift check, this page</td></tr>
<tr><td class="mono">resume_engine/__main__.py</td><td>CLI: validate · render · check · append</td></tr>
<tr><td class="mono">tests/test_resume_engine.py</td><td>acceptance tests A1 to A7</td></tr>
<tr><td class="mono">docs/DESIGN.md</td><td>schema, discipline, seed provenance, boundaries</td></tr>
</table>

<h2>Boundaries</h2>
<p>The engine submits nothing, sends nothing, and changes no public profile. Phone numbers
never render; private-sensitivity entries never render; superseded entries never render.
Outputs are review drafts until the owner approves them. Evidence locators are
recording-time snapshots: a digest that drifts later means the source moved, and
re-verification is a separate recorded act.</p>

<div class="stamp">ledger sha256:{ledger_sha[:16]} · spec sha256:{spec_sha[:16]} · derived, never hand-edited · re-render: python3 -m resume_engine render</div>
</div></body></html>
"""
    manifest = {
        "schema": "resume-projection-manifest/v1",
        "projection": "engine-portfolio",
        "renderer_version": __version__,
        "ledger_path": LEDGER_REL.as_posix(),
        "ledger_sha256": ledger_sha,
        "ledger_updated": ledger["updated"],
        "spec_path": SPEC_REL.as_posix(),
        "spec_sha256": spec_sha,
        "outputs": {"engine-portfolio.html": sha256_bytes(doc.encode("utf-8"))},
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return {
        "engine-portfolio.html": doc.encode("utf-8"),
        "engine-portfolio.manifest.json": manifest_bytes,
    }


def render_all(root: Path) -> tuple[list[str], list[str]]:
    """Validate, then write every projection. Returns (messages, errors)."""
    ledger = load_ledger(root)
    spec = load_spec(root)
    from .ledger import validate_ledger

    errors = validate_ledger(ledger) + validate_spec(spec, ledger)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((root / SPEC_REL).read_bytes())
    messages = []
    for proj in spec["projections"]:
        outputs = render_projection(root, proj, ledger, person, ledger_sha, spec_sha)
        out_dir = root / OUT_REL / proj["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, data in outputs.items():
            (out_dir / name).write_bytes(data)
        messages.append(
            f"rendered {proj['id']}: {len(outputs)} files, ledger {ledger_sha[:16]}, spec {spec_sha[:16]}"
        )
    portfolio = render_portfolio(root, ledger, spec, person, ledger_sha, spec_sha)
    out_root = root / OUT_REL
    out_root.mkdir(parents=True, exist_ok=True)
    for name, data in portfolio.items():
        (out_root / name).write_bytes(data)
    messages.append(f"rendered engine-portfolio: {len(portfolio)} files (the self-demonstration surface)")
    return messages, []


def check_all(root: Path) -> tuple[list[str], list[str]]:
    """Re-derive in memory and compare with the bytes on disk."""
    ledger = load_ledger(root)
    spec = load_spec(root)
    from .ledger import validate_ledger

    errors = validate_ledger(ledger) + validate_spec(spec, ledger)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((root / SPEC_REL).read_bytes())
    messages = []
    drift = []
    for proj in spec["projections"]:
        outputs = render_projection(root, proj, ledger, person, ledger_sha, spec_sha)
        out_dir = root / OUT_REL / proj["id"]
        for name, expected in outputs.items():
            path = out_dir / name
            if not path.exists():
                drift.append(f"{proj['id']}/{name}: missing (run render)")
            elif path.read_bytes() != expected:
                drift.append(f"{proj['id']}/{name}: DRIFT (hand-edited or stale; re-render)")
            else:
                messages.append(f"{proj['id']}/{name}: ok")
    portfolio = render_portfolio(root, ledger, spec, person, ledger_sha, spec_sha)
    for name, expected in portfolio.items():
        path = root / OUT_REL / name
        if not path.exists():
            drift.append(f"engine-portfolio/{name}: missing (run render)")
        elif path.read_bytes() != expected:
            drift.append(f"engine-portfolio/{name}: DRIFT (hand-edited or stale; re-render)")
        else:
            messages.append(f"engine-portfolio/{name}: ok")
    return messages, drift
