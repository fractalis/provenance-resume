"""PDF rendering: the Stellar Nursery / Nebula print skin over projection content.

Source-bound to artifacts/stellar-nursery-resume/nursery-print.css (EC-II rev 2.1
light-ground derivation). One semantic HTML source; the print skin is ATS-first
(single column, semantic order, standard section vocabulary, selectable text,
no tables/images in the flow) while carrying the Nebula visual grammar (the hood
negative space, gold seam hairlines, starfire ignition, ritual small-caps kickers).

The PDF is a derived artifact: ledger -> projection -> nursery HTML -> PDF,
digest-stamped. weasyprint embeds timestamps; they are normalized to the ledger's
updated date so re-rendering is byte-identical and the drift check holds.

Phone is never rendered (engine floor). Education degree is read read-only from
the retained import source; the independent-study line is authored framing per
AGENTS.md section 9 (independent research/study, never an accredited degree).
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

from .ledger import LEDGER_REL, active_entries
from .render import SPEC_REL, sha256_bytes

PRINT_CSS_REL = Path("artifacts/stellar-nursery-resume/nursery-print.css")
EDU_SOURCE_REL = Path("profile/career-record/resume-source.yaml")
PUBLIC_EDU_REL = Path("profile/public-education.yaml")


def _esc(s: object) -> str:
    return html.escape(str(s))


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=\.)\s+(?=[A-Z])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _dates(entry: dict) -> str:
    start, end = entry["dates"]["start"], entry["dates"]["end"]
    if start == end:
        return start
    return f"{start} – {end}" if end != "present" else f'{start} – <span class="present">present</span>'


def _load_degree(root: Path) -> dict:
    # Private canonical import first; public-repo mode falls back to the
    # public-safe education projection so the public repo re-derives its PDFs
    # without the private resume-source.yaml.
    if (root / EDU_SOURCE_REL).exists():
        data = yaml.safe_load((root / EDU_SOURCE_REL).read_text(encoding="utf-8"))
    elif (root / PUBLIC_EDU_REL).exists():
        data = yaml.safe_load((root / PUBLIC_EDU_REL).read_text(encoding="utf-8"))
    else:
        raise FileNotFoundError(
            f"no education source: neither {EDU_SOURCE_REL} nor {PUBLIC_EDU_REL} exists"
        )
    edu = data.get("education", [{}])[0]
    return {
        "degree": edu.get("degree", ""),
        "institution": edu.get("institution", ""),
        "location": edu.get("location", ""),
        "year": edu.get("graduation_year", ""),
        "notes": edu.get("notes", ""),
    }


def _skill_groups(spec: dict, skills: list[str]) -> list[tuple[str, list[str]]]:
    groups = spec.get("skill_groups", [])
    assigned: set[str] = set()
    out = []
    for g in groups:
        members = [s for s in g.get("skills", []) if s in skills]
        assigned.update(members)
        if members:
            out.append((g["label"], members))
    leftover = [s for s in skills if s not in assigned]
    if leftover:
        out.append(("Other", leftover))
    return out


def build_nursery_html(root: Path, proj: dict, ledger: dict, person: dict,
                       spec: dict, ledger_sha: str, spec_sha: str) -> str:
    by_id = {e["id"]: e for e in active_entries(ledger)}
    entries = [by_id[eid] for eid in proj["entry_ids"]]
    footnotes = [by_id[fid] for fid in proj["footnote_ids"]]
    skills: list[str] = []
    for e in entries + footnotes:
        for s in e["skills"]:
            if s not in skills:
                skills.append(s)
    css = (root / PRINT_CSS_REL).read_text(encoding="utf-8")
    degree = _load_degree(root)
    indep = spec.get("education", {}).get("independent_study", {})
    projects = spec.get("selected_projects", [])

    contact = [f'<li><a href="mailto:{_esc(person["email"])}">{_esc(person["email"])}</a></li>']
    if person.get("location"):
        contact.append(f"<li>{_esc(person['location'])}</li>")
    pp = person.get("public_profiles", {})
    for key, label in (("website", "Web"), ("github", "GitHub"), ("linkedin", "LinkedIn")):
        if pp.get(key):
            url = pp[key].split(" and ")[0]
            contact.append(f'<li><a href="{_esc(url)}">{_esc(label)}</a></li>')

    lead_html = []
    compact_html = []
    compression = spec.get("pdf_compression")
    if compression:
        # Owner ruling: 2 pages. The house as proof — concrete bullets with artifact
        # links; earlier career as achievement lines. Narrative lives in the letters.
        bullets = []
        for b in compression.get("recent_work_bullets", []):
            link = b.get("link")
            tail = f' <span class="meta"><a href="{_esc(link)}">{_esc(link.replace("https://", ""))}</a></span>' if link else ""
            bullets.append(f"<li>{_esc(b['text'].strip())}{tail}</li>")
        lead_html.append(f"""
    <article class="role lead">
      <h3>{_esc(compression.get('recent_work_heading', 'Recent Independent Work'))}</h3>
      <p class="org">Hearth &amp; Code <span class="sep">·</span> <span class="meta">independent, 2020 – <span class="present">present</span></span></p>
      <ul>{''.join(bullets)}</ul>
    </article>""")
        for c in compression.get("earlier_career", []):
            compact_html.append(f"""
    <article class="role compact">
      <h3>{_esc(c['title'])}</h3>
      <p class="org">{_esc(c['org'])} <span class="sep">·</span> <span class="meta">{_esc(c['dates'])}</span></p>
      <p class="clause">{_esc(c['achievement'])}</p>
    </article>""")
    else:
        for e in entries:
            bullets = "".join(f"<li>{_esc(s)}</li>" for s in _sentences(e["what"]))
            org = _esc(e.get("organization", ""))
            lead_html.append(f"""
    <article class="role lead">
      <h3>{_esc(e['title'])}</h3>
      <p class="org">{org} <span class="sep">·</span> <span class="meta">{_esc(e['role'])}, {_esc(e['maturity'])}</span></p>
      <p class="when">{_dates(e)}</p>
      <ul>{bullets}</ul>
      <p class="clause"><em>{_esc(e['significance'].strip())}</em></p>
    </article>""")
        for fn in footnotes:
            compact_html.append(f"""
    <article class="role compact">
      <h3>{_esc(fn['title'])}</h3>
      <p class="org">{_esc(fn['organization'])}</p>
      <p class="when">{_dates(fn)}</p>
      <p class="clause">{_esc(fn['what'].strip())}</p>
    </article>""")

    skills_html = "".join(
        f"<dt>{_esc(label)}</dt><dd>{_esc(', '.join(members))}</dd>"
        for label, members in _skill_groups(spec, skills)
    )

    edu_html = f"""
    <article class="role compact">
      <h3>{_esc(degree['degree'])}</h3>
      <p class="org">{_esc(degree['institution'])} <span class="sep">·</span> <span class="meta">{_esc(degree['location'])}, {_esc(degree['year'])}</span></p>
      <p class="clause">{_esc(degree['notes'])}</p>
    </article>"""
    if indep:
        edu_html += f"""
    <article class="role compact">
      <h3>{_esc(indep.get('title', ''))}</h3>
      <p class="org">{_esc(indep.get('institution', ''))} <span class="sep">·</span> <span class="meta">{_esc(indep.get('years', ''))}</span></p>
      <p class="clause">{_esc(indep.get('note', ''))}</p>
    </article>"""

    proj_html = "".join(
        f"""
    <article class="role compact">
      <h3>{_esc(p['name'])} <span class="meta">{_esc(p.get('status', ''))}</span></h3>
      <p class="clause">{_esc(p.get('description', ''))} <span class="meta">{_esc(p.get('url', ''))}</span></p>
    </article>"""
        for p in projects
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{_esc(person['name'])} — Résumé</title>
<!-- Derived from {LEDGER_REL.as_posix()} sha256:{ledger_sha} and {SPEC_REL.as_posix()} sha256:{spec_sha}. Never hand-edit. -->
<style>{css}</style></head><body>
<article class="resume">
  <header class="hood">
    <h1>{_esc(person['name'])}</h1>
    <p class="headline">{_esc(proj['headline'].strip())}</p>
    <ul class="contact">{''.join(contact)}</ul>
  </header>
  <section data-house-section="summary">
    <h2><span class="kicker">01</span> Professional Summary</h2>
    <p>{_esc(proj['summary'].strip())}</p>
  </section>
  <section data-house-section="skills">
    <h2><span class="kicker">02</span> Core Skills</h2>
    <dl class="skills">{skills_html}</dl>
  </section>
  <section data-house-section="experience">
    <h2><span class="kicker">03</span> Professional Experience</h2>
    {''.join(lead_html)}
    {''.join(compact_html)}
  </section>
  <section data-house-section="education">
    <h2><span class="kicker">04</span> Education</h2>
    {edu_html}
  </section>
  <section data-house-section="projects">
    <h2><span class="kicker">05</span> Selected Projects</h2>
    {proj_html}
  </section>
  <footer class="seam">
    <p class="note">Full chronology and references available on request. Generated from a provenance-bearing work ledger; ledger sha256:{ledger_sha[:16]} · spec sha256:{spec_sha[:16]} · derived, never hand-edited.</p>
  </footer>
</article></body></html>
"""


def _normalize_pdf_dates(pdf: bytes, updated: str) -> bytes:
    """Fix weasyprint's embedded timestamps to the ledger date for determinism."""
    digits = re.sub(r"\D", "", updated)[:8].ljust(8, "0")
    fixed = f"D:{digits}000000".encode()
    pdf = re.sub(rb"D:\d{14}", fixed, pdf)
    return pdf


def render_pdf(root: Path, proj: dict, ledger: dict, person: dict, spec: dict,
               ledger_sha: str, spec_sha: str) -> bytes:
    from weasyprint import HTML

    html_doc = build_nursery_html(root, proj, ledger, person, spec, ledger_sha, spec_sha)
    pdf = HTML(string=html_doc, base_url=str(root)).write_pdf()
    return _normalize_pdf_dates(pdf, ledger.get("updated", "2026-12-07"))


def render_all_pdf(root: Path) -> tuple[list[str], list[str]]:
    from .ledger import load_ledger, validate_ledger
    from .render import load_person, load_spec, validate_spec

    ledger = load_ledger(root)
    spec = load_spec(root)
    errors = validate_ledger(ledger) + validate_spec(spec, ledger)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((root / SPEC_REL).read_bytes())
    messages = []
    out_root = root / "artifacts/resume-engine"
    for proj in spec["projections"]:
        pdf = render_pdf(root, proj, ledger, person, spec, ledger_sha, spec_sha)
        out_dir = out_root / proj["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "resume.pdf").write_bytes(pdf)
        messages.append(f"rendered {proj['id']}/resume.pdf ({len(pdf)} bytes, ledger {ledger_sha[:16]})")
    return messages, []


def check_all_pdf(root: Path) -> tuple[list[str], list[str]]:
    """Semantic drift check for PDFs: extracted text + page count + digest stamp.

    PDF binary encoding carries font-subset randomness, so the guarantee is
    semantic, not byte-identical (md/html remain byte-checked). Re-render and
    compare extracted text and page count; confirm the stamp is present.
    """
    import io
    from pypdf import PdfReader
    from .ledger import load_ledger, validate_ledger
    from .render import load_person, load_spec, validate_spec

    ledger = load_ledger(root)
    spec = load_spec(root)
    errors = validate_ledger(ledger) + validate_spec(spec, ledger)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    spec_sha = sha256_bytes((root / SPEC_REL).read_bytes())
    messages, drift = [], []
    for proj in spec["projections"]:
        path = root / "artifacts/resume-engine" / proj["id"] / "resume.pdf"
        if not path.exists():
            drift.append(f"{proj['id']}/resume.pdf: missing (run render-pdf)")
            continue
        old_reader = PdfReader(path)
        old_text = "\n".join(pg.extract_text() for pg in old_reader.pages)
        old_pages = len(old_reader.pages)
        pdf = render_pdf(root, proj, ledger, person, spec, ledger_sha, spec_sha)
        new_reader = PdfReader(io.BytesIO(pdf))
        new_text = "\n".join(pg.extract_text() for pg in new_reader.pages)
        new_pages = len(new_reader.pages)
        if old_text != new_text:
            drift.append(f"{proj['id']}/resume.pdf: TEXT DRIFT (re-render)")
        elif old_pages != new_pages:
            drift.append(f"{proj['id']}/resume.pdf: PAGE DRIFT ({old_pages} -> {new_pages})")
        elif ledger_sha[:16] not in new_text:
            drift.append(f"{proj['id']}/resume.pdf: digest stamp missing")
        else:
            messages.append(f"{proj['id']}/resume.pdf: ok ({new_pages} pages, text matches)")
    return messages, drift
