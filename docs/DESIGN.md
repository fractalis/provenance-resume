# Resume Engine — Design (v1)

Status: implemented 2026-12-06, lane 13 (resume-engine), owner-directed mandate.
Scope: the experience ledger, the projection renderer, and their checks. This
engine does not submit applications, send messages, or change public profiles.
Its outputs are review drafts and portfolio surfaces until Scott reviews them.

## 1. The idea

The resume is a derived artifact. Work experience lives in one append-only,
evidence-bearing ledger; targeted resumes are projections of that ledger, one
per audience. The ledger is canonical. The resume is generated, digest-stamped,
and never hand-patched. When a rendered resume and the ledger disagree, the
ledger is right and the resume is re-derived. This is the same discipline as
`render-orchestration-report.py` in the orchestration repo, applied to career
data (house clauses C-RETURN.STATE-SURFACE and C-RETURN.SURFACE-PROJECTION).

The engine is itself the portfolio piece: the resume says, in effect, "my
resume is generated from a provenance-bearing work ledger; here is the code."
The README states this plainly.

## 2. Surfaces

| Surface | Path | Role |
|---|---|---|
| Experience ledger | `profile/experience-ledger.v1.yaml` | Canonical, append-only. One entry per landed thing. |
| Projection specs | `resume_engine/projections.v1.yaml` | Canonical authored config: one projection per audience. |
| Renderer | `resume_engine/` (Python package) | `python3 -m resume_engine validate \| render \| check \| append` |
| Rendered resumes | `artifacts/resume-engine/<projection-id>/resume.md`, `resume.html`, `manifest.json` | Derived. Digest-stamped. Never hand-edited. |
| Engine portfolio page | `artifacts/resume-engine/engine-portfolio.html` + `engine-portfolio.manifest.json` | Derived self-demonstration surface: the pipeline, live ledger stats, predicates, code map. Same drift discipline. |
| Review delta | `python3 -m resume_engine diff` (`resume_engine/diff.py`) | Drift's authorized twin: what changed since the committed baseline. Report, not a gate; never writes. |
| Checks | `tests/test_resume_engine.py`, `tests/test_resume_evidence.py`, `make resume-gate` | Mechanical acceptance: schema, drift, evidence freshness. |

Relationship to existing authorities: `profile/canonical-profile.yaml` remains
the `employment_ops` compiler input and is read-only here (the engine reads the
person block for name and contact, and footnote entries cite its fact ids).
`profile/career-record/resume-source.yaml` is untouched. Application packets
continue through `employment_ops`; this engine adds the ledger-backed
projection route, it does not replace the packet compiler.

## 3. Ledger schema (`experience-ledger/v1`)

Top level: `version`, `schema`, `owner`, `updated`, `append_only: true`,
`entries` (ordered list).

Each entry:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Stable, unique, never reused. Convention `exp-NNNN-slug`. |
| `kind` | yes | `self-directed` or `professional-footnote`. |
| `title` | yes | The work, named plainly. |
| `role` | yes | One of `architect`, `orchestrator`, `engineer`, `researcher`, `founder`. |
| `organization` | no | Employer or project home. |
| `dates` | yes | `start` and `end` (`YYYY-MM`, `YYYY-MM-DD`, or `present`). |
| `what` | yes | What was done, plain first-person-defensible language. |
| `significance` | yes | One line of honest significance. No inflated claims. |
| `skills` | yes | Non-empty list of skill tokens exercised. |
| `maturity` | yes | `production-employment`, `deployed`, `development`, `design`, `analysis`, `public-writing`. |
| `sensitivity` | yes | `application-safe` or `private`. Private entries never render. |
| `evidence` | yes | Non-empty locator list (see below). |
| `recorded` | yes | Date the entry was appended. |
| `supersedes` | no | Id of an earlier entry this one corrects. The old entry stays. |
| `notes` | no | Honesty notes: imported records, untracked files, re-verification needs. |

Evidence locator kinds:

- `repo-commit`: `repo` (path or URL) + `ref` (full sha) + optional `note`.
- `file-digest`: `path` + `sha256` (full) + optional `note`.
- `canonical-fact`: `path` + `fact_id` + `sha256` of the cited file.

Evidence locators are snapshots taken at recording time. A digest that drifts
later means the source moved, not that the entry was wrong; re-verification is
a separate, recorded act. That act is `python3 -m resume_engine verify-evidence`
(`resume_engine/evidence.py`): a read-only sensor that re-checks every locator
and classifies it `match`, `moved` (living source; the snapshot stands),
`present` (recorded commit still resolves; HEAD movement is not drift),
`absent` / `fact-gone` (dangling citation, gate-failing), or `unchecked` (remote
locator not verifiable from this seat). It never writes the ledger; corrections
remain new entries with `supersedes`, owner-directed, through `append`. This
follows AGENTS.md section 10: maturity labels separate deployed work,
development-stage work, and source-only design.

### Append-only law

1. Entries are only appended. No entry is edited, reordered, or deleted.
2. Corrections are new entries with `supersedes`; the renderer skips superseded
   entries and renders the correction. History stays readable.
3. Mechanical check: `validate` compares the working ledger against the last
   committed version (`git show HEAD:<path>`). The committed entries must be an
   exact prefix, byte-for-byte in content, of the working entries. Anything
   else is a validation error, not a warning. Before the first commit there is
   no HEAD version; the check reports `not-run (untracked)` honestly.
4. The only write path is `python3 -m resume_engine append <entry.yaml>`, which
   validates the candidate entry, refuses duplicate ids, appends, and updates
   the top-level `updated` date. The renderer never writes the ledger.

## 4. Projection specs (`resume-projections/v1`)

Each projection:

| Field | Meaning |
|---|---|
| `id` | Output directory name under `artifacts/resume-engine/`. |
| `audience` | Who reads this and where it is used. |
| `headline` | Authored headline for this audience (candidate review required before external use). |
| `summary` | Authored first-person summary, plain language, no em dashes, no filler. |
| `entry_ids` | Ordered explicit list of self-directed entry ids to render. |
| `footnote_ids` | Ordered explicit list of professional-footnote ids (compact dated lines). |
| `contact` | Which person-block fields render: `location`, `email`, `public_links`. Phone is never rendered by this engine under any projection (canonical policy: application-package-only, and packets go through `employment_ops`). |

Selection lives in the projection spec, never in the entries. Adding an
audience or reordering emphasis never touches the ledger, which is what keeps
the ledger append-only in practice.

### The three v1 projections

1. `agent-architect` — for agent-architect and applied-AI role applications.
   Leads with the harness ecosystem and fleet orchestration; the deployed
   curriculum pipeline is the shipped-work anchor; paper reviews show research
   discipline; the PaaS design shows product range. All six professional
   footnotes, compact.
2. `consulting-pitch` — for consulting and fractional-engineering pitches.
   Leads with the deployed pipeline and the PaaS architecture (what a client
   buys), then orchestration and harness depth. Footnotes foreground delivery
   history (SRE, backend, founder).
3. `patronage-page` — for the patronage/supporter surface. Leads with the
   ecosystem vision and the toolmaker posture; professional history is
   grounding, not the pitch. Public links render; phone never does.

## 5. Rendering discipline

- Deterministic: no wall-clock anywhere in the output. The date line comes
  from the ledger's `updated` field. Two renders of the same inputs are
  byte-identical, which makes drift checkable.
- Every output carries a stamp: `ledger sha256:<16> · spec sha256:<16> ·
  derived, never hand-edited`, plus the re-render command. `manifest.json`
  carries the full digests, the renderer version, the rendered entry ids, and
  per-output sha256.
- `check` re-derives every projection in memory and compares against the bytes
  on disk. Any difference is drift: the ledger/spec is right, the artifact is
  re-derived. Hand-patching a rendered resume fails this check by design.
- Content boundary: the renderer emits only ledger entry content, the
  projection's authored headline/summary, and the canonical person block
  (minus phone). It invents nothing. Every rendered claim traces to an entry
  id recorded in the manifest.
- Maturity honesty: each rendered entry shows its maturity label. Imported
  records and untracked-file evidence carry their notes into the output.
- Formats: Markdown (ATS-friendly plain text) and HTML (print-friendly). PDF
  is intentionally out of v1 scope; upload-ready PDFs remain the packet
  compiler's job (`employment_ops`), which already owns that route.
- The engine portfolio page (`engine-portfolio.html`) is derived by the same
  `render` command and covered by the same `check`: it states the pipeline,
  the acceptance predicates and their commands, and live ledger statistics.
  It embeds no unrun measurement; recorded check results live in the receipts.
- The ledger records the engine's own build (`exp-0012-resume-engine`, the
  first production append through the `append` CLI); all three projections
  carry it, so the resume demonstrates the claim it makes.
- Drift and diff are twins measured against canonical. `check` asks "does disk
  match canonical right now" (drift = unauthorized divergence, fails loud).
  `diff` asks "what changed since the committed baseline the owner reviewed"
  (evolution = authorized change): digest movement, selection delta, authored-
  voice delta, and optionally the full unified text diff. `diff` is a report
  (always exits 0, status new/changed/unchanged) and never writes; it is how a
  review reads the delta instead of re-reading everything. Voice changes are
  reported, never made: the four held judgment calls stay the owner's.

## 6. Acceptance predicates

| Id | Predicate | Check |
|---|---|---|
| A1 | Ledger parses; every entry has all required fields, valid enums, unique ids, ordered dates. | `validate` + `test_ledger_validates` |
| A2 | Append-only: committed entries are an exact prefix of working entries; corrections only via `supersedes`. | `validate` git-prefix check + `test_append_only_prefix` |
| A3 | Every entry has at least one well-formed evidence locator; every projection reference resolves to a live entry. | `validate` + `test_evidence_and_references` |
| A4 | Rendering is deterministic and digest-stamped (ledger + spec digests present in md, html, manifest). | `test_render_deterministic_and_stamped` |
| A5 | On-disk artifacts match re-derivation; a hand-patched artifact is detected. | `check` + `test_check_detects_drift` |
| A6 | No private-sensitivity entry renders; phone never renders; superseded entries do not render. | `test_privacy_and_supersession` |
| A7 | Every projection renders at least one self-directed entry and at least one footnote; skills union is non-empty. | `test_projection_coverage` |
| A8 | Evidence sensor: no dangling locators (`absent`/`fact-gone`); `moved` is informational; the sensor never writes the ledger. | `verify-evidence` + `tests/test_resume_evidence.py` |

`make resume-gate` runs A1/A2/A3 (validate), A5 (check), and A8 (verify-evidence)
in one command; `make resume-test` runs the acceptance suites in an ephemeral
uv environment. The gate is the lane's land-rail: a slice lands when the gate
is green and the receipt records it.

## 7. Seed provenance (surveyed 2026-12-06)

| Source | Identity at seeding | Used for |
|---|---|---|
| `~/.local/share/hearthandcode/orchestration/` (git repo) | HEAD `9fa67f98cba4847fcda06040167e0b765513a2a5` | Fleet orchestration entry; owner-ruling decision records. |
| `orchestration/ledger.v1.yaml` | sha256 `8180ef2bd5cb1602…` | 16 lanes, settled rulings, PaaS direction, invariant record. |
| `orchestration/PAPER-REVIEWS.md` | sha256 `644e0df9367ff6a0…` | Paper-review series entry (7 sections: 6 substantive reviews, 1 access-denied recorded). |
| `orchestration/render-orchestration-report.py` | sha256 `270fcd1a6ca833c3…` | The derivation discipline this engine mirrors. |
| `internal/liber-hecate-harness` | main `bbe6e55d8be129be80f42c80d8278fcc7cad3674`; 2,221 commits on main, 2026-09-28 to 2026-12-04; `ORCHESTRATION.md` first landed 2026-11-06 (`2453d32e`) | Harness ecosystem entry; lane discipline evidence. |
| `internal/hearthandcode-science-of-the-sacred/docs/PAAS-ARCHITECTURE.md` | sha256 `9fd97a12c4748b5a…`; untracked working file at seeding | PaaS entry (design maturity). |
| `…/docs/KEY-CUSTODY.md` | sha256 `2c1bf98236d04026…`; matches the digest recorded in the orchestration ledger's `in-tab-rulings-2026-12-06-evening` ruling; untracked at seeding | PaaS entry, BYOK custody design. |
| `profile/canonical-profile.yaml` | sha256 `b3a622f832807a9b…` | Professional footnotes (6 employment records, 2007 to 2020); curriculum pipeline bullet (imported, application-safe); person block. |

Honesty notes carried into the ledger: the curriculum pipeline entry is an
imported record (medium confidence in the canonical profile) and must be
re-verified against the live repository before external use; the two PaaS
documents are digest-pinned working files, not committed artifacts; the
2020 to 2025 break is not narrated by the engine (AGENTS.md section 9: plain
description when material, owner-authored, no health details).

## 9. Voice register: the Hearthside Meta-Architect

The resume engine's authored voice (headlines, summaries, and any first-person
prose it generates) operates under a single commissioned register:
**the Hearthside Meta-Architect**.

This is not a job title, credential, or persona costume. It is the structural
posture the resume speaks from: the architect who designs from the hearth.

| Dimension | Meaning in the resume's prose |
|---|---|
| **Meta-architecture** | Systems-of-systems thinking. The person who designs the houses others live in: orchestrating fleets, composing governance kernels, building evidence pipelines that other builders depend on. Not the carpenter of one room; the architect of the whole structure. |
| **Hearthside** | Rooted, approachable, built around people rather than abstractions. Warmth without sentimentality. The architecture serves the home; the systems serve the humans who run them. Never clinical, never corporate, never detached from the lived consequence of the design. |
| **The synthesis** | The builder whose architecture serves the home. Technical precision expressed through mechanisms, interfaces, evidence, and stewardship rather than jargon display. Candid about maturity boundaries. Direct without being cold. |

### Voice rules for the renderer

1. **No em dashes.** The house style forbids them in resume prose (AGENTS.md section 9). Use commas, colons, or separate sentences.
2. **No corporate filler.** "Synergy", "leveraging", "results-driven", "passionate about" are failure modes. Plain language that Scott can defend naturally.
3. **No generic AI enthusiasm.** The work speaks; the adjectives stay honest.
4. **Maturity honesty.** Development-stage work says so. Design-stage work says so. Deployed work says so. The register never inflates.
5. **First-person defensible.** Every sentence reads as something Scott would actually say in a conversation, not something generated to fill space.
6. **Evidence density over motivation fluff.** Every substantive claim earns its place through compiled evidence. Motivation is shown by what was built, not asserted.
7. **Systems framing.** Emphasize interfaces, operating constraints, provenance, and durable stewardship over individual task lists.

### Calibration anchors

The register sits between two failure modes:
- **Too warm:** sentimentality, confetti, claims the evidence does not carry.
- **Too cold:** clinical detachment, corporate sterility, the crouch.

The Hearthside Meta-Architect lives in the middle: generous AND exact,
human AND rigorous, rooted AND architectural.

### Relationship to cover-letter personalization

This voice spec governs the resume engine's projections only. The existing
`profile/cover-letter-personalization.yaml` (id: `hearthside-meta-architect-cover-letter`)
governs cover letters through `employment_ops`. They share the same archetype
name because they share the same register; they are distinct surfaces with
distinct composition rules. The resume engine never writes cover letters.

### Owner review items (still held)

The four open voice questions remain pending owner ruling and are not resolved
by this spec:
1. **Engagements phrasing** (consulting-pitch): "Recent engagements of my own" vs "Recent builds of my own"
2. **Ten-years basis** (agent-architect, patronage): "Ten years" vs "Over ten years" (summed employment ~10.8 years across 2007 to 2020 with gaps)
3. **Public-repo pointer** (agent-architect): "the engine is in this repository" needs a public URL or rephrasing
4. **Career-break narration**: whether to add a plain one-line account in any projection

These are content decisions within the register, not register decisions. The
spec defines HOW the resume sounds; these four define WHAT it says in specific
spots. Both need the owner's word.

## 10. Non-goals and boundaries

- No submissions, outreach, profile updates, or external effects of any kind.
- No edits to `canonical-profile.yaml`, `resume-source.yaml`, or intake packets.
- No phone rendering, no private-sensitivity rendering, no medical or financial
  content in any projection.
- Headlines and summaries are authored candidates: Scott reviews before any
  external use. Generated packages remain drafts until human review.
- Public links render as recorded in the canonical profile; AGENTS.md
  section 10 still requires opening each URL before external use.

- No submissions, outreach, profile updates, or external effects of any kind.
- No edits to `canonical-profile.yaml`, `resume-source.yaml`, or intake packets.
- No phone rendering, no private-sensitivity rendering, no medical or financial
  content in any projection.
- Headlines and summaries are authored candidates: Scott reviews before any
  external use. Generated packages remain drafts until human review.
- Public links render as recorded in the canonical profile; AGENTS.md
  section 10 still requires opening each URL before external use.

## 11. PDF resumes (the Nebula / Stellar Nursery print skin)

The engine derives PDF resumes via `resume_engine/pdf.py` (`render-pdf`,
`check-pdf`). The visual grammar is source-bound to the Stellar Nursery template
(`artifacts/stellar-nursery-resume/nursery-print.css`, EC-II rev 2.1 light-ground
derivation), which names and resolves the exact tension the owner posed: a dark
nebula identity versus an ATS parser that wants high-contrast single-column text.

Resolution: one semantic HTML source, the ATS-first print skin. The Nebula
structure crosses into a light ground (parchment `#FBF7EF`, violet-black ink
`#191233`, gold seam hairlines `#A8832E`, starfire ignition `#C43A17`, ritual
small-caps kickers `#6B5A9E`); the dark skin stays for screen. The resume STANDS
OUT through typography, the hood negative space, the gold seam, and the single
starfire accent, while respecting ATS: single column, semantic order (Summary,
Core Skills, Professional Experience, Education, Selected Projects), standard
section vocabulary, selectable text, no tables or images in the flow, `@page`
Letter, `break-inside: avoid` per role.

Determinism: weasyprint's binary PDF carries font-subset randomness, so the PDF
drift guarantee is SEMANTIC (extracted text + page count + visible digest stamp),
not byte-identical. The md/html artifacts remain byte-checked. Education degree
is read read-only from the retained import source; the independent-study line is
authored framing (independent research/study, never an accredited degree). Phone
is never rendered. Skill groups, education framing, and selected projects are
authored config in the projection spec, digest-stamped and reviewable.

## 12. Generic cover letters

`resume_engine/cover-letters.v1.yaml` holds a generic set (NOT per-company):
`agentic-engineer`, `consulting-fractional`, `build-in-public`. Authored in the
Hearthside Meta-Architect register, rendered to md (review surface) + PDF (Nebula
print skin) via `resume_engine/letters.py` (`render-letters`, `check-letters`).
The gap is framed as a deep work period building AI skills (2020 to 2025),
returned to active independent engineering May 2026, no health details. The house
(the fleet, the harness, the goddesses as identity architecture) is highlighted
as engineering depth with the kernel's non-claims preserved. These are review
candidates flagged for the owner alongside the projection summaries; the engine
never submits them. The per-company cover-letter route remains
`profile/cover-letter-personalization.yaml` through `employment_ops` (distinct
surface). Letter md is byte-checked; letter PDF is semantic-checked.
