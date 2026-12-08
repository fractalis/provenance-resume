"""CLI: python3 -m resume_engine {validate|render|check|append|verify-evidence|diff} [--root PATH]

validate         schema, evidence, references, append-only prefix, orphan warning
render           derive every projection into artifacts/resume-engine/<id>/
check            re-derive and compare against disk; drift fails loudly
append           the only ledger write path: validate one candidate entry, append
verify-evidence  read-only freshness sensor over evidence locators (never writes)
diff             review delta vs the committed baseline (drift's authorized twin)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .evidence import format_report, verify_evidence
from .ledger import (
    append_entry,
    committed_prefix_status,
    load_ledger,
    validate_ledger,
)
from .render import SPEC_REL, check_all, load_spec, render_all, validate_spec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="resume_engine", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."), help="repository root")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="validate ledger, spec, and append-only prefix")
    sub.add_parser("render", help="derive all projections (fails loud on invalid input)")
    sub.add_parser("check", help="drift check: re-derive and compare with disk")
    p_append = sub.add_parser("append", help="append one validated entry to the ledger")
    p_append.add_argument("entry", type=Path, help="YAML file holding one entry mapping")
    p_evidence = sub.add_parser("verify-evidence", help="read-only freshness sensor over locators")
    p_evidence.add_argument("--json", action="store_true", help="machine-readable report")
    p_diff = sub.add_parser("diff", help="review delta vs the committed baseline (report, not a gate)")
    p_diff.add_argument("--text", action="store_true", help="include the full unified text diff")
    p_diff.add_argument("--json", action="store_true", help="machine-readable report")
    sub.add_parser("render-pdf", help="derive Nebula-branded PDF resumes (needs weasyprint)")
    sub.add_parser("check-pdf", help="semantic PDF drift check: text + pages + stamp (needs weasyprint, pypdf)")
    sub.add_parser("render-letters", help="derive generic cover letters md + PDF (needs weasyprint)")
    sub.add_parser("check-letters", help="letter drift check: md bytes + pdf text (needs weasyprint, pypdf)")
    args = parser.parse_args(argv)
    root = args.root.resolve()

    if args.command == "render-pdf":
        from .pdf import render_all_pdf
        messages, errors = render_all_pdf(root)
        if errors:
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        for msg in messages:
            print(msg)
        return 0

    if args.command == "check-pdf":
        from .pdf import check_all_pdf
        messages, drift = check_all_pdf(root)
        for msg in messages:
            print(msg)
        if drift:
            print("PDF DRIFT (re-render):", file=sys.stderr)
            for item in drift:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print("all PDFs match re-derivation (semantic: text + pages + stamp)")
        return 0

    if args.command == "render-letters":
        from .letters import render_all_letters
        messages, errors = render_all_letters(root)
        if errors:
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        for msg in messages:
            print(msg)
        return 0

    if args.command == "check-letters":
        from .letters import check_all_letters
        messages, drift = check_all_letters(root)
        for msg in messages:
            print(msg)
        if drift:
            print("LETTER DRIFT (re-render):", file=sys.stderr)
            for item in drift:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print("all letters match re-derivation")
        return 0

    if args.command == "diff":
        from .diff import diff_all, format_diff
        reports = diff_all(root, with_text=args.text)
        if args.json:
            print(json.dumps(reports, indent=2, sort_keys=True))
        else:
            print(format_diff(reports))
        return 0

    if args.command == "verify-evidence":
        report = verify_evidence(load_ledger(root))
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            print(format_report(report))
        return 0 if report["ok"] else 1

    if args.command == "append":
        ok, errors = append_entry(root, args.entry.resolve())
        if not ok:
            print("append FAILED (ledger unchanged):", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"appended entry from {args.entry}; ledger history preserved byte-for-byte")
        return 0

    ledger = load_ledger(root)
    spec = load_spec(root)
    errors = validate_ledger(ledger) + validate_spec(spec, ledger)
    status, prefix_errors = committed_prefix_status(root, ledger)
    errors += prefix_errors

    if args.command == "validate":
        print(f"ledger: {len(ledger['entries'])} entries; append-only prefix: {status}")
        if errors:
            print("VALIDATION FAILED:", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        selected = {eid for p in spec["projections"] for eid in p.get("entry_ids", []) + p.get("footnote_ids", [])}
        from .ledger import active_entries
        orphans = [e["id"] for e in active_entries(ledger) if e["id"] not in selected]
        if orphans:
            print(f"note: {len(orphans)} live entry(ies) selected by no projection: {', '.join(orphans)}")
        else:
            print("projection coverage: every live entry is selected by at least one projection")
        print("ledger and projection specs: valid")
        return 0

    if errors:
        print("cannot proceed; validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.command == "render":
        messages, render_errors = render_all(root)
        if render_errors:
            for err in render_errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        for msg in messages:
            print(msg)
        return 0

    if args.command == "check":
        messages, drift = check_all(root)
        for msg in messages:
            print(msg)
        if drift:
            print("DRIFT DETECTED (the ledger is right; re-render):", file=sys.stderr)
            for item in drift:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print(f"all projections match re-derivation ({SPEC_REL.as_posix()} + ledger canonical)")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
