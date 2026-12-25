# AGENTS.md - KingVacua/Helios

## Process rules

- Work on a branch; never commit to `main`.
- Open a pull request; merge only when every job passed (green). Never merge red.
- Never weaken, skip or remove a check, a guard or a gate count.
- Leave deploy workflows, other workflows and branch protection alone unless the task names them.
- This repository has no `plans/knowledge/ci-causes.md`; record a CI cause in the pull request description and in `README.md` when a check changes.
- Follow the Helios constitution (`docs/CONSTITUTION.md`) and state record (`docs/STATE-RECORD.md`) for content changes; do not edit session archive files by hand.
- No bypass, no token in argv, no force-push, no `--no-verify` in CI, no `|| true` on a push.

## Local checks before push

- Tests: `make test` (runs `python3 -m unittest discover -s tests -v`).
- Audit gates: `bash hooks/pre-push-audit.sh --check`.

## When a job fails

- Read the failing job log (Actions -> the red job), reproduce locally with `make test` or the audit gate, fix the cause, never silence the job, then push and wait for every job to pass.
- `audit` runs the pre-push audit gates; `alert-guard` is the weekly read-only security alert check.

## Required checks on main

- `audit`.
