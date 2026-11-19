# Apollyon / Orca — Evidence-Linked Learning Baseline Profile v0.1

| Field | Value |
|---|---|
| Profile ID | `AP-LEARN-BASELINE-001` |
| Version | v0.1 — **reconstruction r1** |
| Status | `ACCEPTED_DESIGN` (approval recorded 2026-11-01 02:59 CST); this file is a reconstruction pending re-acceptance |
| Owner | Vacua (VacuaInterval) |
| Contexts | Helios (governing profile), Orca (execution-method lessons), BOOK-VACUA (Book-specific findings, kept in its own context) |

## Provenance notice

The originally accepted document (SHA-256 `fa809aeeb31a4f9fcac60a5ec280f31f81ed93a537dd76c9f4bd8a31d23cb731`) was delivered as a session attachment in the Perplexity session "Apollyon, whats new" (https://www.perplexity.ai/search/6b9a41b0-8223-4687-9d9b-10cb5b94ca4f). That attachment is no longer retrievable, and it is not in GitHub or Google Drive.

This file reconstructs the profile from that session's recorded description. It is **not** byte-identical to the accepted artifact and does not claim the accepted hash. If the original is recovered, add it beside this file as `learning-profile-v0.1.original.md`; do not overwrite this reconstruction. Until Vacua re-accepts this reconstruction, the binding acceptance refers to the original's content as described here.

## Core commitment

> Every meaningful interaction is eligible to improve our working method or system. Relevant lessons must influence subsequent work, while evidence, context, permissions, and uncertainty remain explicit.

## The loop

```text
Observe
  → assess relevance
  → classify the lesson
  → preserve necessary evidence
  → apply within authority or propose a change
  → verify the outcome
  → record
  → retrieve it when relevant
```

Not every interaction needs a new permanent rule. Valid outcomes include: reinforce a proven approach, correct an assumption, reveal a missing requirement or failure mode, improve an implementation/test/workflow/explanation, investigate further, simplify, or discard an irrelevant finding.

## Three levels of application

| Level | What happens | Authority |
|---|---|---|
| Working-method correction | Improve planning, explanations, retrieval, and tool sequencing | Within existing instructions and permissions |
| Scoped experiment | Test a relevant hypothesis in an authorized, isolated environment with stated limits and evidence | Within an approved scope |
| Protected change | Propose a versioned amendment for policy, permissions, connections, shared records, baselines, or production behavior | Requires Vacua's approval before applying |

This prevents two failures: not acting on an obvious correction, and using "learning" as a reason to expand authority.

## What makes a lesson actionable

A durable lesson records:

- What happened and where the evidence lives.
- What the lesson claims, and where it applies.
- Counterevidence and limitations.
- The proposed response and its authority requirement.
- How we will verify whether the change helped.
- Its state: `PROPOSED`, `APPLIED`, or `VERIFIED` (within a stated scope).

"Learned", "saved", "applied", and "verified" cannot substitute for one another.

## Initial candidate lessons

| # | Lesson | Application |
|---|---|---|
| L1 | Execution lifetime | Retrieve, verify, materialize, execute, and report together when feasible; use durable workers for cross-session jobs. |
| L2 | Source provenance | Identify the actual tested revision and verify source integrity before claiming repository reproduction. |
| L3 | Authorized results | Independently derive expected publication outcomes rather than trusting a consistent chain of API responses. |
| L4 | Policy outages | Fail closed, preserve the cause, and require fresh evaluation after recovery. |
| L5 | Integration over accumulation | Prioritize a tested end-to-end workflow over disconnected prototypes. |
| L6 | Attachment lifetime (added in reconstruction) | Session attachments are not durable storage. Commit accepted artifacts to the canonical repository in the same working session that accepts them. Evidence: this file had to be reconstructed. |

These remain scoped candidates. Reported local evidence is distinct from production integration.

## Persistence and continuity limits

- Storage that is unavailable must be reported as unavailable.
- No claim of guaranteed retention, automatic synchronization, model-weight updates, or technical immutability.
- Context boundaries, connection admissions, and exact-action approval requirements are unchanged by this profile.
- Accepting this profile installs no learning service and authorizes no future protected writes.
