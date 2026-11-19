#!/usr/bin/env python3
"""Bounded health monitor for the Helios repository.

Checks profile integrity, free disk space, system load, and git status.
Under pressure it backs off its own polling and skips git status. It never
deletes, resets, commits, uses the network, or controls other processes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "docs/baselines/learning-profile-v0.1.md"
ACCEPTANCE = ROOT / "docs/baselines/learning-profile-v0.1-r1.acceptance.json"
GIT_DIR = ROOT / ".git"
LOCK = GIT_DIR / "repo-health.lock"
REPORT = GIT_DIR / "repo-health-latest.json"

NORMAL_INTERVAL = 300
BACKOFF_STEPS = (600, 1200, 1800)
MIN_FREE_BYTES = 500 * 1024 * 1024
MAX_LOAD_PER_CPU = 1.5


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def next_interval(pressure: bool, backoff_level: int) -> tuple[int, int]:
    """Return (interval_seconds, new_backoff_level)."""
    if not pressure:
        return NORMAL_INTERVAL, 0
    level = min(backoff_level + 1, len(BACKOFF_STEPS))
    return BACKOFF_STEPS[level - 1], level


def detect_pressure(free_bytes: int, load_per_cpu: float | None) -> list[str]:
    reasons = []
    if free_bytes < MIN_FREE_BYTES:
        reasons.append("low_disk")
    if load_per_cpu is not None and load_per_cpu > MAX_LOAD_PER_CPU:
        reasons.append("high_load")
    return reasons


def check_profile() -> dict:
    try:
        record = json.loads(ACCEPTANCE.read_text())
        if record["status"] != "ACCEPTED_DESIGN":
            return {"ok": False, "error": "not_accepted"}
        expected = record["sha256"]
        actual = sha256(PROFILE)
    except (OSError, KeyError, ValueError) as exc:
        return {"ok": False, "error": type(exc).__name__}
    return {"ok": actual == expected, "expected": expected, "actual": actual}


def load_per_cpu() -> float | None:
    try:
        return os.getloadavg()[0] / (os.cpu_count() or 1)
    except (OSError, AttributeError):
        return None


def git_status() -> dict:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": type(exc).__name__}
    changed = [l for l in out.splitlines() if l.strip()]
    return {"ok": True, "clean": not changed, "changed_paths": len(changed)}


def run_check() -> dict:
    free = shutil.disk_usage(ROOT).free
    load = load_per_cpu()
    pressure = detect_pressure(free, load)
    report = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile": check_profile(),
        "disk_free_bytes": free,
        "load_per_cpu": None if load is None else round(load, 3),
        "pressure": pressure,
        "git": {"skipped": "pressure"} if pressure else git_status(),
    }
    report["status"] = "OK" if report["profile"]["ok"] else "FAIL"
    return report


def write_report(report: dict) -> None:
    if GIT_DIR.is_dir():
        REPORT.write_text(json.dumps(report, indent=2) + "\n")


def acquire_lock() -> bool:
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="run one check (default)")
    mode.add_argument("--watch", action="store_true", help="run periodically")
    args = parser.parse_args(argv)

    if not args.watch:
        report = run_check()
        write_report(report)
        print(json.dumps(report, indent=2))
        return 0 if report["status"] == "OK" else 1

    if not acquire_lock():
        print("another repo_health instance holds the lock", file=sys.stderr)
        return 2
    level = 0
    try:
        while True:
            report = run_check()
            interval, level = next_interval(bool(report["pressure"]), level)
            report["next_check_seconds"] = interval
            write_report(report)
            time.sleep(interval)
    except KeyboardInterrupt:
        return 0
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
