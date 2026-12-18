# Repo health hardening audit

Scope: `tools/repo_health.py`, `docs/LEARNING-PROFILE-OPERATIONS.md`,
`docs/STATE-RECORD.md`, `tests/test_profile_health.py`.
New tests: `tests/test_repo_health_hardening.py` (temp folders, mocked
clock/network checks, no external network).

| Risk | Check | Result |
| --- | --- | --- |
| Missing, empty, garbage, non-JSON, truncated, or very large acceptance file | Temp acceptance files are removed, emptied, corrupted, truncated, or grown past 1 MiB | Fixed — bounded read and JSON/UTF-8 parsing produce one `Error: <acceptance path>: <problem>` stderr line, nonzero exit, JSON report without traceback |
| Missing, empty, garbage, truncated, or very large profile file | Temp Markdown profile is removed, emptied, changed, or grown past 1 MiB | Fixed — missing/empty/too-large are refused; changed garbage/truncated text gives an explicit hash-mismatch error naming the profile; nonzero exit |
| Valid JSON with the wrong shape: list instead of map, null, number as string, nested list in a field | Acceptance root and field types are validated against the r1 schema | Fixed — non-object root, non-string `status`/`sha256`, nested `scope_limits`, and list `supersedes` are refused with a plain file/problem line |
| Unknown extra fields and missing required fields | Required `status`/`sha256`, allowed r1 fields, and nested `supersedes` fields are checked | Fixed — unknown fields and missing required fields are named in one error line; nonzero exit |
| Unparseable date, future date, date before baseline | `approved_at` is parsed as ISO-8601, compared with now UTC and the 2026-11-01 baseline date | Fixed — each bad date is refused with a plain acceptance-file line naming the problem; documented in operations doc |
| Odd/Unicode identifier and identifier/path separator or `..` | `profile_id` accepts opaque Unicode text but rejects `/`, `\`, `..`, NUL, controls; `profile_path` and `supersedes.record` must be safe relative paths | Fixed — unsafe names/paths refused; Unicode identifier accepted without crash or special interpretation; no repo list exists, documented |
| Negative, non-numeric, or absurdly large score/count | No score or count fields exist in the acceptance schema | Checked — pass by schema (not applicable): such fields are unknown fields and refused; documented |
| Missing baseline for the day | The tool has one fixed profile baseline, not a per-day baseline | Checked — pass (not applicable): missing configured profile or acceptance is handled by the file checks above; documented |
| Missing or read-only state folder; half-written report | Missing `.git`, read-only `.git` with an existing report, and simulated `os.replace` failure are tested | Fixed — plain error line, nonzero exit, no traceback; report is written to a temp file in `.git` and atomically replaced; previous report stays intact and temp files are removed |
| Many profiles | Tool has one configured profile; extra files in `docs/baselines/` are tested beside it | Checked — pass (single-profile design): one bad extra file does not hide the configured profile; report has stable keys/order; no multi-profile list exists, documented |
| Stable output and JSON-only mode | Two runs with pinned report inputs are byte-compared; keys are checked sorted; `--json` stdout is parsed with no stderr/warning lines on success | Fixed — added `--json`; all JSON reports use sorted keys; profile results/errors are deterministic; live `time`, disk, and load measurements are documented as changing |
| Bad arguments: unknown flag, mutually exclusive flags, bad syntax, extra argument | CLI parser errors are exercised in-process | Fixed — custom argparse error prints one `Error:` line, exits 2, prints no usage dump, and never shows a traceback |
| Writes only documented paths; read-only baselines unchanged; no token or network | Snapshot `docs/baselines/` bytes and modes, inspect `.git` files after a run, set token sentinels, and block Python sockets | Checked — pass: only `.git/repo-health-latest.json` is written for `--once` (lock only during `--watch`), baselines stay unchanged, no token appears, and no socket is opened |

## Verification notes

- Local: `python3 -m unittest discover -s tests -v` — 28 tests pass.
- Local: `python3 tools/repo_health.py --once --json` against the real Helios profile exits 0 with `status: OK`.
- CI: the repository's `pre-push audit` workflow runs the full suite on the PR and `main`.
