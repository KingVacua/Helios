# Learning Profile — Operations

How to use, verify, and monitor the Evidence-Linked Learning Baseline Profile (`AP-LEARN-BASELINE-001`) in Helios.

## Files

| Path | Role |
|---|---|
| `docs/baselines/learning-profile-v0.1.md` | The profile (reconstruction r1; see its provenance notice) |
| `docs/baselines/learning-profile-v0.1-r1.acceptance.json` | **Current binding acceptance**: Vacua re-approved r1 on 2026-11-18 (`ACCEPTED_DESIGN`) |
| `docs/baselines/learning-profile-v0.1.acceptance.json` | Original 2026-11-01 acceptance record, preserved unchanged (original hash `fa809aee…`, not recovered) |
| `tools/repo_health.py` | Bounded health monitor for this repository |
| `tests/test_profile_health.py` | Profile integrity, acceptance linkage, and monitor cadence tests |
| `tests/test_repo_health_hardening.py` | Bad-input, state-folder, output-stability, and CLI hardening tests |
| `docs/audits/repo-health-hardening.md` | Adversarial audit record for the monitor |

## Verify the profile

```bash
python3 -m unittest discover -s tests -v
```

The integrity test compares the profile's SHA-256 with `sha256` in the r1 acceptance record. Any edit to the profile fails that test until a new version is created and accepted. Edit by adding a new version file, not by changing v0.1.

## Health monitor

```bash
python3 tools/repo_health.py --once     # one check, prints JSON, exit 0 = OK
python3 tools/repo_health.py --once --json  # same JSON-only stdout mode
python3 tools/repo_health.py --watch    # periodic loop
```

Checks: profile hash vs. the r1 acceptance record (and that it is `ACCEPTED_DESIGN`), free disk space, system load, and `git status`.

### Input rules and error output

- The acceptance record must be a JSON object up to 1 MiB with required `status: "ACCEPTED_DESIGN"` and a 64-character hex `sha256`. Only fields present in the r1 record are accepted; unknown fields, missing required fields, wrong types, nested lists in scalar/list fields, invalid UTF-8, invalid JSON, and oversized files are refused. The Markdown profile must be non-empty, at most 1 MiB, and match the recorded hash.
- `approved_at`, when present, must be an ISO-8601 date. It is refused if it is unparseable, has a malformed or out-of-range time zone offset, is in the future, or is before the original v0.1 baseline date `2026-11-01`. `profile_path` and `supersedes.record` must be safe relative paths without `..`; `profile_id` accepts opaque Unicode text but refuses path separators, `..`, NUL, and control characters.
- A second active `*.acceptance.json` record in `docs/baselines/` that claims the same `profile_id` is refused as a duplicate. A historical record named by the active record's `supersedes.record` is allowed. A directory with more than 256 baseline entries is refused.
- There is no repo list, score, count, or per-day baseline input in this tool. Extra JSON fields are refused as unknown; other files in `docs/baselines/` are ignored. The monitor checks the one configured profile (`AP-LEARN-BASELINE-001`), not a multi-profile list.
- A bad input exits nonzero, writes one plain `Error: <file>: <problem>` line to stderr, and writes no report file (an old report stays unchanged). Error labels escape untrusted field names, status values and paths, and redact emails, tokens and absolute paths. The JSON report stays on stdout and never contains a traceback. Bad arguments print one plain `Error:` line and exit 2 without a usage dump.
- The JSON report uses a fixed sorted key order. Profile results and error lines are deterministic; live measurements (`time`, disk free, load) change between runs. `--json` adds no warning lines to stdout.
- The monitor writes only `.git/repo-health-latest.json` (atomically through a temporary file in `.git`) and `.git/repo-health.lock` during `--watch`. A missing or read-only `.git` state folder gives one plain error line and no partial report. `docs/baselines/` is read-only input and is never written.
- It never reads a token or calls the network.

"Reducing stress" means the monitor reduces **its own** workload under pressure:

- Normal interval: 5 minutes.
- Under detected pressure (low disk or high load): backs off to 10, 20, then at most 30 minutes, and skips the `git status` call.
- After recovery: returns to 5 minutes.
- A lock file (`.git/repo-health.lock`) prevents overlapping instances. If the clock jumps back and a lock timestamp is in the future with no live holder, the lock is treated as stale.
- Only the latest report is kept (`.git/repo-health-latest.json`).

It never deletes files, runs git maintenance, resets, commits, uses the network, or kills processes.

## Scheduling

Publishing these files does not schedule anything. On a persistent host, either run `--watch` under a service manager, or schedule `--once` with cron:

```cron
*/5 * * * * cd /path/to/Helios && python3 tools/repo_health.py --once >/dev/null 2>&1
```

## Secret scanning

GitHub secret scanning is unavailable on this private personal repository. Before publishing changes, run a pinned Gitleaks binary locally:

```bash
gitleaks detect --source . --redact --no-banner          # full git history
gitleaks dir docs tools tests --redact --no-banner       # working files
```
