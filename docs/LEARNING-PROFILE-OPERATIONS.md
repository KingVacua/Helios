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

## Verify the profile

```bash
python3 -m unittest discover -s tests -v
```

The integrity test compares the profile's SHA-256 with `sha256` in the r1 acceptance record. Any edit to the profile fails that test until a new version is created and accepted. Edit by adding a new version file, not by changing v0.1.

## Health monitor

```bash
python3 tools/repo_health.py --once     # one check, prints JSON, exit 0 = OK
python3 tools/repo_health.py --watch    # periodic loop
```

Checks: profile hash vs. the r1 acceptance record (and that it is `ACCEPTED_DESIGN`), free disk space, system load, and `git status`.

"Reducing stress" means the monitor reduces **its own** workload under pressure:

- Normal interval: 5 minutes.
- Under detected pressure (low disk or high load): backs off to 10, 20, then at most 30 minutes, and skips the `git status` call.
- After recovery: returns to 5 minutes.
- A lock file (`.git/repo-health.lock`) prevents overlapping instances.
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
