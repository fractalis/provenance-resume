"""Generic cover-letter rendering: authored prose -> md (review) + PDF (Nebula skin).

The letters are canonical authored prose in cover-letters.v1.yaml (the Hearthside
Meta-Architect register). They are review candidates, not per-company, and never
submitted by this engine. The PDF uses the same Stellar Nursery print skin as the
resumes; the markdown is the review surface. Digest-stamped; semantic drift check.
"""

from __future__ import annotations

import html
from pathlib import Path

import yaml

from .ledger import LEDGER_REL
from .pdf import _normalize_pdf_dates
from .render import SPEC_REL, sha256_bytes

LETTER_CSS_REL = Path("artifacts/stellar-nursery-resume/nursery-letter.css")

LETTERS_REL = Path("resume_engine/cover-letters.v1.yaml")
OUT_REL = Path("artifacts/cover-letters")


def _esc(s: object) -> str:
    return html.escape(str(s))


def load_letters(root: Path) -> dict:
    return yaml.safe_load((root / LETTERS_REL).read_text(encoding="utf-8"))


def validate_letters(data: dict) -> list[str]:
    errors = []
    if data.get("schema") != "cover-letters/v1":
        errors.append("letters: schema must be cover-letters/v1")
    letters = data.get("letters")
    if not isinstance(letters, list) or not letters:
        return errors + ["letters: letters must be a non-empty list"]
    seen = set()
    for letter in letters:
        lid = letter.get("id", "?")
        if lid in seen:
            errors.append(f"letters: duplicate id '{lid}'")
        seen.add(lid)
        for field in ("audience", "salutation", "close"):
            if not letter.get(field):
                errors.append(f"letters[{lid}]: missing '{field}'")
        paras = letter.get("paragraphs")
        if not isinstance(paras, list) or not (3 <= len(paras) <= 5):
            errors.append(f"letters[{lid}]: paragraphs must be 3 to 5")
    return errors


def render_letter_md(letter: dict, person: dict, data: dict) -> str:
    lines = [f"# {person['name']}", "", f"*{letter['audience']}*", ""]
    contact = [person.get("location", ""), person.get("email", "")]
    lines.append(" · ".join(c for c in contact if c))
    lines.append("")
    lines.append(letter["salutation"])
    lines.append("")
    for para in letter["paragraphs"]:
        lines.append(para.strip())
        lines.append("")
    lines.append(letter["close"])
    lines.append(person["name"])
    lines.append("")
    lines.append("---")
    lines.append(f"Authored candidate in the {data.get('voice_register', '')} register; review required before external use. "
                 f"Gap framing: {data.get('gap_framing', '')}")
    lines.append("")
    return "\n".join(lines)


def render_letter_pdf(root: Path, letter: dict, person: dict, data: dict,
                      ledger_sha: str, letters_sha: str) -> bytes:
    from weasyprint import HTML

    css = (root / LETTER_CSS_REL).read_text(encoding="utf-8")
    contact = [f'<li><a href="mailto:{_esc(person["email"])}">{_esc(person["email"])}</a></li>']
    if person.get("location"):
        contact.append(f"<li>{_esc(person['location'])}</li>")
    paras = "".join(f"<p>{_esc(p.strip())}</p>" for p in letter["paragraphs"])
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{_esc(person['name'])} — Cover Letter</title>
<!-- Derived from {LETTERS_REL.as_posix()} sha256:{letters_sha}. Authored candidate; review required. -->
<style>{css}</style></head><body>
<article class="letter">
  <header class="hood">
    <h1>{_esc(person['name'])}</h1>
    <ul class="contact">{''.join(contact)}</ul>
  </header>
  <section class="body">
    <p class="salutation">{_esc(letter['salutation'])}</p>
    {paras}
    <p class="close">{_esc(letter['close'])}</p>
    <p class="signature">{_esc(person['name'])}</p>
  </section>
  <footer class="seam">
    <p class="note">Authored candidate in the {_esc(data.get('voice_register', ''))} register; review required before external use. letters sha256:{letters_sha[:16]} · ledger sha256:{ledger_sha[:16]} · derived, never hand-edited.</p>
  </footer>
</article></body></html>"""
    pdf = HTML(string=doc, base_url=str(root)).write_pdf()
    return _normalize_pdf_dates(pdf, "2026-12-07")


def render_all_letters(root: Path) -> tuple[list[str], list[str]]:
    from .ledger import load_ledger
    from .render import load_person

    data = load_letters(root)
    errors = validate_letters(data)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    letters_sha = sha256_bytes((root / LETTERS_REL).read_bytes())
    messages = []
    for letter in data["letters"]:
        out_dir = root / OUT_REL / letter["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "letter.md").write_text(render_letter_md(letter, person, data), encoding="utf-8")
        pdf = render_letter_pdf(root, letter, person, data, ledger_sha, letters_sha)
        (out_dir / "letter.pdf").write_bytes(pdf)
        messages.append(f"rendered {letter['id']}: letter.md + letter.pdf ({len(pdf)} bytes)")
    return messages, []


def check_all_letters(root: Path) -> tuple[list[str], list[str]]:
    import io
    from pypdf import PdfReader
    from .ledger import load_ledger
    from .render import load_person

    data = load_letters(root)
    errors = validate_letters(data)
    if errors:
        return [], errors
    person = load_person(root)
    ledger_sha = sha256_bytes((root / LEDGER_REL).read_bytes())
    letters_sha = sha256_bytes((root / LETTERS_REL).read_bytes())
    messages, drift = [], []
    for letter in data["letters"]:
        out_dir = root / OUT_REL / letter["id"]
        md_path, pdf_path = out_dir / "letter.md", out_dir / "letter.pdf"
        if not md_path.exists() or not pdf_path.exists():
            drift.append(f"{letter['id']}: missing (run render-letters)")
            continue
        if md_path.read_text(encoding="utf-8") != render_letter_md(letter, person, data):
            drift.append(f"{letter['id']}/letter.md: DRIFT")
            continue
        old = PdfReader(pdf_path)
        old_text = "\n".join(pg.extract_text() for pg in old.pages)
        new = PdfReader(io.BytesIO(render_letter_pdf(root, letter, person, data, ledger_sha, letters_sha)))
        new_text = "\n".join(pg.extract_text() for pg in new.pages)
        if old_text != new_text:
            drift.append(f"{letter['id']}/letter.pdf: TEXT DRIFT")
        elif letters_sha[:16] not in new_text:
            drift.append(f"{letter['id']}/letter.pdf: stamp missing")
        else:
            messages.append(f"{letter['id']}: ok (md + pdf, {len(new.pages)} page(s))")
    return messages, drift
