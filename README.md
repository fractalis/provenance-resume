# provenance-resume

My resume is generated from a provenance-bearing work ledger; here is the code.

I'm Scott Rallya. This repository is the engine that generates my resume, the
ledger it generates from, and the checks that keep both honest. It exists so
that every claim on my resume resolves to something you can inspect, and so
that the claim "I build systems with provenance built in" is demonstrated by
the artifact you are reading rather than asserted by it.

## What this is

Work experience lives in one append-only ledger
(`profile/experience-ledger.v1.yaml`). Every entry carries its role, dates,
skills, an honest maturity label, and evidence locators: repositories,
commits, file digests, canonical fact ids. Entries are appended as work lands;
history is never edited. Corrections are new entries that supersede old ones,
and the old ones stay readable.

Targeted resumes are derived projections of that ledger, one per audience:

| Projection | Audience |
|---|---|
| `agent-architect` | Agent-architect and applied-AI role applications |
| `consulting-pitch` | Consulting and fractional-engineering pitches |
| `patronage-page` | The patronage surface for the Hearth & Code ecosystem |

The renderer (`resume_engine/`) is deterministic: no wall-clock anywhere in
the output, two renders of the same inputs are byte-identical. Every artifact
carries the ledger and spec digests. `check` re-derives everything and compares
against disk; a hand-patched resume fails the check by design. When a rendered
resume and the ledger disagree, the ledger is right and the resume is
re-derived.

## Verify it yourself

```sh
make resume-gate     # schema + append-only prefix + drift + evidence freshness
make resume-test     # 23 acceptance tests (needs uv; or: pytest tests/ -q)
make resume-render   # re-derive every artifact
make resume-check    # confirm the artifacts on disk match re-derivation
```

The only dependency is PyYAML (Python 3.11+). The pre-rendered resumes are in
`artifacts/resume-engine/` if you just want to read them.

## The honesty machinery

- **Append-only enforcement**: `validate` compares the working ledger against
  the last committed version; committed entries must be an exact prefix.
  Edits, reorders, and deletions fail.
- **Evidence freshness sensor**: `verify-evidence` re-checks every locator.
  A living source whose digest moved is informational (the recording-time
  snapshot stands); a dangling citation fails the gate. Locators that point
  at private infrastructure are marked `unchecked` with an honesty note and
  their preserved identity, never replaced with fabricated URLs.
- **Review delta**: `diff` reports what changed since the committed baseline:
  digest movement, selection changes, voice changes. Drift is unauthorized
  divergence; diff is authorized evolution. Same machinery, opposite purposes.
- **Privacy floors**: phone numbers never render; private-sensitivity entries
  never render; superseded entries never render. Tests enforce all three.

## What this repo does not contain

The private career record, application packets, intake responses, and the
packet compiler stay in their own repository. This public ledger is a curated
derivative: its `derived_from` block records the source digest and the
curation rules. The public contact address is hello@hearthandcode.dev.

## Design and boundaries

`docs/DESIGN.md` carries the full schema, the acceptance predicates, the
rendering discipline, and the voice register (the Hearthside Meta-Architect:
the architect who designs from the hearth). The engine submits nothing, sends
nothing, and changes no public profile. It prepares evidence; a human decides
what leaves the house.

## License

Dual: MIT for the code (`LICENSE-MIT`), CC-BY-4.0 for the prose and ledger
content (`LICENSE-CC-BY-4.0`). See `LICENSE`.

## Mirrors

This repository is mirrored on GitHub and on the house Forgejo
(git.hearthandcode.dev): the reach and the sovereignty. Both carry the same
commits.

## PDF resumes and cover letters

The engine also derives Nebula-branded PDF resumes (`make resume-pdf`) using the
Stellar Nursery print skin: the house visual grammar on a light, single-column,
ATS-respecting ground, settled at two pages per resume. The PDF drift guarantee
is semantic (extracted text + page count + digest stamp); the markdown and HTML
stay byte-identical. A generic cover-letter set (`make resume-letters`) renders
to markdown and a one-page Nebula PDF. Both are authored candidates flagged for
review; the engine never submits them.
