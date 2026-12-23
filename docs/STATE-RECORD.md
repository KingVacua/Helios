# Project State Record

> Distilled from the canonical Helios sessions (see `SESSIONS.md` for sources). Status projection as of the migration to GitHub, 2026-10-31. This record keeps confirmed decisions visible and distinguishes them from proposals, reported prototypes, and unverified claims.
>
> Amendment 2026-11-29: status appended only. Confirmed decisions, immutable baselines, and the 2026-11-18 section are preserved. Prior blob on `main`: `dfc74b604ddc14e581f60d6b68a57223283be4bc`. This amendment is not owner approval of a new baseline.

## Confirmed decisions

- **One outward voice** — Apollyon adapts presentation without identity drift; bounded commitments; claims separated from verified outcomes.
- **Separation of powers** — Apollyon recommends and observes. Enforcement authority lives below the application, outside Apollyon's reasoning surface (SEEL). Apollyon must not hold or grant enforcement authority.
- **Default-deny boundary** — untrusted or intrusive connections denied; future admission requires explicit approval and complete technical controls. No untrusted or intrusive connections.
- **Logical immutability** — confirmed baselines are never silently overwritten; changes preserve prior versions and require Vacua's approval.
- **Context separation** — each body of knowledge stays in its own context; nothing is copied across contexts unless Vacua names both. BOOK-VACUA knowledge stays in BOOK-VACUA's context.
- **Status honesty** — requested, designed, built, tested, and deployed are distinct states. A design approval is not technical authentication; a branch test is not a recorded CI run; `witness: missing` reflects absent evidence, not independent verification.

## Current architecture and workflows

- **Session Mesh Manifest v1.1** — the coordination baseline for cross-session handoff (entity IDs, decisions, statuses, source pointers, unresolved conflicts, smallest relevant working state).
- **SEEL v0.5 (accepted design, not built)** — independent host-level guarding, default-deny routes, protected backend operations, bounded containment, forensic-evidence-preserving residue control, nine required acceptance tests.
- **Workflow Controls v0.2 (session-accepted; project-wide approval pending)** — ambiguity gates, canonical evidence events, least-precision location rules, states/status/metrics/specs/confirmation-bias checks.
- **Workflow Capability Register v0.1 (present on `main`; status `PROPOSED`)** — `docs/Apollyon_Workflow_Capability_Register_v0_1.md`, blob `d13375a0a621a4a53ffc43224c58f1b3310f9130`, merged through Helios PR #3. Presence on `main` is not owner approval as a controlling project record.
- **GitHub Edit Lane (proposal, not a standing connection)** — named repositories, SHA-bound branch edits, confirmation gate, pull requests. Review date 2026-11-19 has passed. Individually confirmed writes do not renew it.
- **Communication contract** — one Apollyon voice, adaptive presentation, confidence earned by clear language and kept commitments.
- **ApollyonCore review kernel (on GitHub)** — local Python workflow for task/evidence review, operator-labeled decisions, CLI, append-only hash-chained ledger. Recommendation-only by documented scope; Board integration deferred.
- **BOOK-VACUA MCP snapshot bridge (deployed, read-only)** — the communication line to The Book; see `BOOK-VACUA-BRIDGE.md`.

## Immutable baselines

- Inner Workings Checkpoint 1.0 (preserved; partly superseded in-session)
- Session Mesh Manifest v1.1
- SEEL v0.5 accepted design direction
- VacuaInterval Apollyon Inheritance Atlas v1.0 (original portable onboarding/governance reference)
- Evidence-Linked Learning Baseline Profile v0.1 (`AP-LEARN-BASELINE-001`), reconstruction r1 — `ACCEPTED_DESIGN`, re-approved by Vacua 2026-11-18 (`docs/baselines/learning-profile-v0.1-r1.acceptance.json`). Original 2026-11-01 artifact (`fa809aee…`) not recovered; its acceptance record is preserved unchanged.

## Active work

- **Orca (KingVacua/Orca, created 2026-10-31)** — the connective operating layer established as Apollyon's true building blocks: seven-block architecture, three-tier boundary model (constitutional / governed / adaptive), self-awareness model (self-state, status taxonomy, epistemic honesty, self-checking loops), governance authority matrix, and machine-readable engine registry. Architecture accepted; running service not deployed.
- ApollyonCore branch `apollyon/ledger-checkpoint-and-board-export`: ledger sidecar checkpoint, conflict-state handling, unwitnessed status reporting, inheritance quarantine path. Known limit: removing both the ledger and sidecar is not detected.
- Repository-backed continuity, review, recovery, and monitoring workflows for BOOK-VACUA (in KingVacua/VacuaInterval).
- ApollyonCore CI watch automation (created 2026-10-31): 30-minute timed check reporting pass/failure once per completed CI run.
- VacuaInterval PR #2 merged (BOOK-VACUA context structure); PR #1 remains open and unmerged (index overclaimed absent governance records).
- Owner decision pending: whether to approve the Capability Register as a project record, and whether to renew the GitHub Edit Lane.

## Unresolved questions

1. No selected runtime host or operating system for SEEL enforcement.
2. Source integrity: prototype packages (0.1–0.6) and Checkpoint 1.1 are reported/approved in-thread but not source-verifiable in any current inventory.
3. Authenticated owner/workload identities and protected keys not established.
4. Independent network, process, and IPC enforcement uninstalled.
5. Protected ledger, policy reference, and recovery procedure not deployed.
6. End-to-end containment tests (descendants, restart, replay, false-positive recovery) not run.
7. Legacy `AP-SRC` identifier collisions between documents — use filenames and current file references until an approved mapping resolves them.
8. Capability Register v0.1 is on `main` but not approved as a controlling project record.
9. GitHub Edit Lane v0.1 expired on 2026-11-19. A standing connection remains unapproved.
10. Secret scanning is unavailable on this repository (GitHub Advanced Security not enabled). Writes made through the connector were not scanned by GitHub.

## Status update — 2026-11-18

Confirmed from GitHub (merged and CI-green on `main`):

- Helios #1 — learning profile r1, acceptance records, bounded repo health monitor, tests. Local Gitleaks 8.21.2 scan clean; pre-push audit passing.
- Orca #1 — recommendation-only build and learning loop plus transactional SQLite review store; CI recorded on Python 3.10–3.12 (74 tests).
- VacuaInterval #22 — Story Council escalates margins below 0.05 to Vacua; supersedes #16.
- ApollyonCore #1 merged 2026-11-16; branches `ledger-checkpoint-and-board-export` and `ops-board-integration` have no commits missing from `main`.

Still open: SEEL is designed, not built; no persistent runtime host is selected; the health monitor is not scheduled on any host.

## Status update — 2026-11-29

Read from GitHub on 2026-11-29. Repository facts only; no deployment or verification claim.

- Helios PR #3 ("Add proposed Workflow Capability Register v0.1") is merged. GitHub reports it closed and merged at 2026-11-28 04:06 UTC by `KingVacua`. Head commit `3281f30465739eae608f54b553a247a9d15eb5e5`.
- `main` contains `docs/Apollyon_Workflow_Capability_Register_v0_1.md` at blob `d13375a0a621a4a53ffc43224c58f1b3310f9130`.
- An earlier state-record edit (commit `89f184b33588599b80ade2669db7320fc7d2a5ba`) was pushed to `apollyon/capability-register-v0-1` after the merge. It never reached `main`, and its "unmerged" wording was out of date. This amendment replaces it.
- The register's own status remains `PROPOSED`. It does not supersede this record, Session Mesh Manifest v1.1, or Workflow Controls v0.2.
- The Perplexity Project File inventory on 2026-11-21 did not contain the register filename. That copy is unverified.
- GitHub Advanced Security secret scanning was unavailable. That is not a clean scan.

## Superseded decisions

- Blanket no-connection position (superseded by the approved admission policy, which itself authorizes no particular connection).
- Combined identity-and-code-wellbeing draft (withdrawn; superseded by context-separation decision).
- 2026-11-23 branch wording that listed the register as "unmerged" and PR #3 as open (superseded by the 2026-11-29 status; the branch commit is preserved).

## Next milestone

One integrated, inspectable release candidate — not another isolated prototype: bring actual source and host configuration together, reconcile records, then demonstrate one full path:

`critical breach → denial → containment → process/access stop → independent verification → protected evidence → controlled recovery`

Until that passes, the accurate project status remains: **accepted architecture, reported prototypes, deployment unverified.**

## Source links

- Canonical thread (Inner Workings): `archive/sessions/2026-10-12_2026-10-18/ff351753/`
- Workflow and Operations: `archive/sessions/2026-10-12_2026-10-18/caaa463f/`
- SEEL: `archive/sessions/2026-10-05_2026-10-11/cb9b8877/`
- ApollyonCore review: `archive/sessions/2026-10-26_2026-11-01/7a8cf8a2/`
- GitHub migration checks: `archive/sessions/2026-10-26_2026-11-01/d6bbb665/`
- Perplexity Project: https://www.perplexity.ai/projects/apollyon-helios-BIy7cVFHR2OSFFpyD6cCUw
- Capability register on `main`: `docs/Apollyon_Workflow_Capability_Register_v0_1.md`
- Helios PR #3: https://github.com/KingVacua/Helios/pull/3
