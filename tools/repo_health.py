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
import re
import shutil
import subprocess
import sys
import tempfile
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
LOCK_STALE_AFTER = 1800  # seconds; a --watch lock older than this is stale
MAX_FILE_BYTES = 1024 * 1024
MAX_BASELINE_FILES = 256
BASELINE_APPROVED_AT = datetime(2026, 11, 1, tzinfo=timezone.utc)
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
SAFE_LABEL_RE = re.compile(r"[^A-Za-z0-9_.-]")
LONG_LABEL_RUN = re.compile(r"[A-Za-z0-9_-]{24,}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]{8,}|"
    r"sk-[A-Za-z0-9_-]{8,}|[A-Za-z0-9_-]{32,})\b"
)
ABS_PATH_RE = re.compile(r"(?<![\w.-])(?:/[A-Za-z0-9._-]+){2,}|[A-Za-z]:\\[^\s]+")
REQUIRED_ACCEPTANCE_FIELDS = ("status", "sha256")
ALLOWED_ACCEPTANCE_FIELDS = frozenset({
    "profile_id", "profile_title", "profile_path", "revision", "sha256",
    "status", "approved_by", "approval_reference", "approved_at",
    "approval_session", "approved_text_commit", "supersedes", "scope_limits",
})
ALLOWED_SUPERSEDES_FIELDS = frozenset({"record", "original_sha256", "relationship"})


class InputError(ValueError):
    """A profile or acceptance input cannot be read or validated."""


class PlainArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"Error: {message}", file=sys.stderr)
        raise SystemExit(2)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(ROOT.resolve()).as_posix()
        except (OSError, ValueError):
            return path.name or "path"


def _safe_label(value, limit: int = 64) -> str:
    if not isinstance(value, str):
        value = str(value)
    safe = SAFE_LABEL_RE.sub("?", value[:limit])
    safe = LONG_LABEL_RUN.sub("[redacted]", safe)
    if len(value) > limit:
        safe += "..."
    return safe or "[empty]"


def _field_list(names) -> str:
    shown = [_safe_label(name) for name in list(names)[:8]]
    text = ", ".join(shown)
    extra = len(names) - 8
    return text + (f" (+{extra} more)" if extra > 0 else "")


def _redact_text(text: str) -> str:
    text = EMAIL_RE.sub("[email]", text)
    text = TOKEN_RE.sub("[token]", text)
    return ABS_PATH_RE.sub("[path]", text)


def _read_limited(path: Path, limit: int = MAX_FILE_BYTES) -> bytes:
    shown = _display_path(path)
    try:
        info = path.stat()
    except OSError as exc:
        raise InputError(f"{shown}: cannot read ({type(exc).__name__}: {exc.strerror or exc})")
    if not path.is_file():
        raise InputError(f"{shown}: not a regular file")
    if info.st_size > limit:
        raise InputError(f"{shown}: file too large ({info.st_size} bytes; limit {limit})")
    if info.st_size == 0:
        raise InputError(f"{shown}: file is empty")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise InputError(f"{shown}: cannot read ({type(exc).__name__}: {exc.strerror or exc})")


def _validate_relative_path(value, field: str, prefix: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise InputError(prefix + f"{field} must be a non-empty relative path string")
    if (
        value.startswith("/") or value.startswith("~") or "\\" in value
        or "\x00" in value or re.match(r"^[A-Za-z]:", value)
    ):
        raise InputError(prefix + f"{field} must be a safe relative path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise InputError(prefix + f"{field} must be a safe relative path")


def _validate_identifier(value, field: str, prefix: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise InputError(prefix + f"{field} must be a non-empty string")
    if "/" in value or "\\" in value or "\x00" in value or ".." in value or any(ord(ch) < 32 for ch in value):
        raise InputError(prefix + f"{field} must not contain path separators, '..', NUL, or control characters")


def _validate_approved_at(value, prefix: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise InputError(prefix + "approved_at must be an ISO-8601 date string")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    time_part = ""
    if "T" in text:
        time_part = text.split("T", 1)[1]
    elif " " in text:
        time_part = text.split(" ", 1)[1]
    if time_part:
        sign = max(time_part.rfind("+"), time_part.rfind("-"))
        if sign != -1:
            offset = time_part[sign:]
            match = re.fullmatch(r"([+-])(\d{2})(?::?(\d{2}))?", offset)
            if not match or int(match.group(2)) > 23 or int(match.group(3) or 0) > 59:
                raise InputError(prefix + "approved_at is not a valid ISO-8601 date")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise InputError(prefix + "approved_at is not a valid ISO-8601 date")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if parsed > datetime.now(timezone.utc):
        raise InputError(prefix + "approved_at is in the future")
    if parsed < BASELINE_APPROVED_AT:
        raise InputError(prefix + f"approved_at is before the baseline ({BASELINE_APPROVED_AT.date().isoformat()})")


def _validate_acceptance(record) -> None:
    prefix = f"{_display_path(ACCEPTANCE)}: "
    if not isinstance(record, dict):
        raise InputError(prefix + f"expected a JSON object, got {type(record).__name__}")
    unknown = sorted(set(record) - ALLOWED_ACCEPTANCE_FIELDS)
    if unknown:
        raise InputError(prefix + "unknown field(s): " + _field_list(unknown))
    missing = [field for field in REQUIRED_ACCEPTANCE_FIELDS if field not in record]
    if missing:
        raise InputError(prefix + "missing required field(s): " + ", ".join(missing))
    for field in (
        "profile_title", "revision", "approved_by", "approval_reference",
        "approval_session", "approved_text_commit",
    ):
        if field in record:
            value = record[field]
            if not isinstance(value, str) or not value.strip():
                raise InputError(prefix + f"{field} must be a non-empty string")
    if "profile_id" in record:
        _validate_identifier(record["profile_id"], "profile_id", prefix)
    if "profile_path" in record:
        _validate_relative_path(record["profile_path"], "profile_path", prefix)
    status = record["status"]
    if not isinstance(status, str):
        raise InputError(prefix + "status must be a string")
    if status != "ACCEPTED_DESIGN":
        raise InputError(
            prefix + f"not_accepted (status={_safe_label(status)!r}, expected 'ACCEPTED_DESIGN')"
        )
    expected = record["sha256"]
    if not isinstance(expected, str) or not HEX64.match(expected):
        raise InputError(prefix + "sha256 must be a 64-character hex string")
    if "approved_at" in record:
        _validate_approved_at(record["approved_at"], prefix)
    if "supersedes" in record:
        supersedes = record["supersedes"]
        if supersedes is not None:
            if not isinstance(supersedes, dict):
                raise InputError(prefix + "supersedes must be an object or null")
            unknown = sorted(set(supersedes) - ALLOWED_SUPERSEDES_FIELDS)
            if unknown:
                raise InputError(prefix + "unknown supersedes field(s): " + _field_list(unknown))
            if "record" in supersedes:
                _validate_relative_path(supersedes["record"], "supersedes.record", prefix)
            if "original_sha256" in supersedes:
                original = supersedes["original_sha256"]
                if not isinstance(original, str) or not HEX64.match(original):
                    raise InputError(prefix + "supersedes.original_sha256 must be a 64-character hex string")
            if "relationship" in supersedes:
                relationship = supersedes["relationship"]
                if not isinstance(relationship, str) or not relationship.strip():
                    raise InputError(prefix + "supersedes.relationship must be a non-empty string")
    if "scope_limits" in record:
        limits = record["scope_limits"]
        if not isinstance(limits, list) or not all(isinstance(item, str) and item.strip() for item in limits):
            raise InputError(prefix + "scope_limits must be a list of non-empty strings")


def _parse_json_object(path: Path):
    try:
        raw = _read_limited(path)
        text = raw.decode("utf-8")
        data = json.loads(text)
    except (InputError, UnicodeDecodeError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _check_duplicate_profile_id(record: dict) -> None:
    profile_id = record.get("profile_id")
    if not isinstance(profile_id, str):
        return
    baselines = ACCEPTANCE.parent
    try:
        entries = sorted(baselines.iterdir())
    except OSError:
        return
    if len(entries) > MAX_BASELINE_FILES:
        raise InputError(
            f"{_display_path(baselines)}: too many baseline files (limit {MAX_BASELINE_FILES})"
        )
    superseded = set()
    sup = record.get("supersedes")
    if isinstance(sup, dict) and isinstance(sup.get("record"), str):
        superseded.add(sup["record"])
    own = _display_path(ACCEPTANCE)
    for path in entries:
        if path.name == ACCEPTANCE.name or not path.name.endswith(".acceptance.json"):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        other_rel = _display_path(path)
        if other_rel == own or other_rel in superseded:
            continue
        other = _parse_json_object(path)
        if other is None or other.get("profile_id") != profile_id:
            continue
        raise InputError(
            f"{own}: duplicate profile_id {_safe_label(profile_id)!r} "
            f"also claimed by {_safe_label(path.name)}"
        )


def _load_acceptance() -> dict:
    raw = _read_limited(ACCEPTANCE)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{_display_path(ACCEPTANCE)}: invalid UTF-8 ({exc.reason})")
    try:
        record = json.loads(text)
    except RecursionError:
        raise InputError(f"{_display_path(ACCEPTANCE)}: invalid JSON (nesting too deep)")
    except ValueError as exc:
        if isinstance(exc, json.JSONDecodeError):
            detail = f"{exc.msg} at line {exc.lineno} column {exc.colno}"
        else:
            detail = str(exc)
        raise InputError(f"{_display_path(ACCEPTANCE)}: invalid JSON ({detail})")
    _validate_acceptance(record)
    _check_duplicate_profile_id(record)
    return record


def _profile_sha256() -> str:
    raw = _read_limited(PROFILE)
    return hashlib.sha256(raw).hexdigest()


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
        record = _load_acceptance()
        expected = record["sha256"]
        actual = _profile_sha256()
    except InputError as exc:
        return {"ok": False, "error": _redact_text(str(exc))}
    except Exception as exc:
        return {"ok": False, "error": _redact_text(f"{_display_path(ACCEPTANCE)}: unexpected error ({type(exc).__name__})")}
    if actual != expected.lower():
        return {
            "ok": False,
            "expected": expected,
            "actual": actual,
            "error": f"{_display_path(PROFILE)}: sha256 mismatch",
        }
    return {"ok": True, "expected": expected, "actual": actual}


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
    try:
        free = shutil.disk_usage(ROOT).free
    except OSError:
        free = 0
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


def write_report(report: dict) -> str | None:
    if not GIT_DIR.is_dir():
        return _redact_text(f"{_display_path(GIT_DIR)}: state folder is missing")
    try:
        text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    except (TypeError, ValueError) as exc:
        return f"{_display_path(REPORT)}: cannot encode report ({type(exc).__name__})"
    tmp: Path | None = None
    try:
        fd, name = tempfile.mkstemp(prefix=f".{REPORT.name}.", suffix=".tmp", dir=str(GIT_DIR))
        tmp = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, REPORT)
        tmp = None
        return None
    except OSError as exc:
        return _redact_text(
            f"{_display_path(REPORT)}: cannot write report ({type(exc).__name__}: {exc.strerror or exc})"
        )
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def lock_staleness(lock: Path, now: float | None = None) -> tuple[bool, str]:
    """Return (is_stale, reason) for a lock file.

    A lock is stale when its holder PID is gone or when it is older than
    LOCK_STALE_AFTER seconds. The file holds "<pid> <unix time>". Content that
    does not parse falls back to the file modification time.
    """
    try:
        raw = lock.read_text(encoding="utf-8").strip()
    except OSError as exc:
        return False, f"unreadable ({type(exc).__name__})"
    now = time.time() if now is None else now
    pid: int | None = None
    created: float | None = None
    parts = raw.split()
    if len(parts) == 2:
        try:
            pid, created = int(parts[0]), float(parts[1])
        except ValueError:
            pid, created = None, None
    if created is None:
        try:
            created = lock.stat().st_mtime
        except OSError:
            return False, "unreadable"
    age = now - created
    if age < -1.0:
        if pid is not None and _pid_alive(pid):
            return False, ""
        return True, f"timestamp is in the future by {int(-age)}s (clock moved back)"
    if age > LOCK_STALE_AFTER:
        return True, f"held for {int(age)}s (limit {LOCK_STALE_AFTER}s)"
    if pid is not None and not _pid_alive(pid):
        return True, f"holder pid {pid} is not running"
    return False, ""


def acquire_lock() -> bool:
    for _ in range(2):
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            stale, reason = lock_staleness(LOCK)
            if not stale:
                return False
            print(f"breaking stale repo_health lock: {reason}", file=sys.stderr)
            LOCK.unlink(missing_ok=True)
            continue
        try:
            os.write(fd, f"{os.getpid()} {time.time():.0f}".encode())
        finally:
            os.close(fd)
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = PlainArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="run one check (default)")
    mode.add_argument("--watch", action="store_true", help="run periodically")
    parser.add_argument("--json", action="store_true", help="print JSON report only on stdout")
    args = parser.parse_args(argv)

    if not args.watch:
        report = run_check()
        report_error = None
        if report["profile"]["ok"]:
            report_error = write_report(report)
        if report_error:
            print(f"Error: {_redact_text(report_error)}", file=sys.stderr)
        profile_error = report["profile"].get("error")
        if profile_error:
            print(f"Error: {_redact_text(profile_error)}", file=sys.stderr)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["status"] == "OK" and report_error is None else 1

    if not GIT_DIR.is_dir():
        print(f"Error: {_display_path(GIT_DIR)}: state folder is missing", file=sys.stderr)
        return 2
    try:
        acquired = acquire_lock()
    except OSError as exc:
        print(
            f"Error: {_display_path(LOCK)}: cannot create lock ({type(exc).__name__}: {exc.strerror or exc})",
            file=sys.stderr,
        )
        return 2
    if not acquired:
        print("another repo_health instance holds the lock", file=sys.stderr)
        return 2
    level = 0
    try:
        while True:
            report = run_check()
            interval, level = next_interval(bool(report["pressure"]), level)
            report["next_check_seconds"] = interval
            report_error = None
            if report["profile"]["ok"]:
                report_error = write_report(report)
            if report_error:
                print(f"Error: {_redact_text(report_error)}", file=sys.stderr)
            profile_error = report["profile"].get("error")
            if profile_error:
                print(f"Error: {_redact_text(profile_error)}", file=sys.stderr)
            if args.json:
                print(json.dumps(report, indent=2, sort_keys=True), flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        return 0
    finally:
        try:
            LOCK.unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
