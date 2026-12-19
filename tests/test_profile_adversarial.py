import contextlib
import errno
import hashlib
import io
import json
import os
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import repo_health  # noqa: E402

PROFILE_BYTES = b"# adversarial profile\n"
FIXED_NOW = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
HOSTILE = (
    "quote\" single' $(touch pwned) `echo hi`\n"
    "@mention [link](https://example.invalid) user@example.com "
    "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
)


def fixed_datetime(when):
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return when.replace(tzinfo=None)
            return when.astimezone(tz)

    return Fixed


class ProfileAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.baselines = self.root / "docs" / "baselines"
        self.baselines.mkdir(parents=True)
        self.profile = self.baselines / "learning-profile-v0.1.md"
        self.acceptance = self.baselines / "learning-profile-v0.1-r1.acceptance.json"
        self.git_dir = self.root / ".git"
        self.git_dir.mkdir()
        self.lock = self.git_dir / "repo-health.lock"
        self.report = self.git_dir / "repo-health-latest.json"
        self.patcher = mock.patch.multiple(
            repo_health,
            ROOT=self.root,
            PROFILE=self.profile,
            ACCEPTANCE=self.acceptance,
            GIT_DIR=self.git_dir,
            LOCK=self.lock,
            REPORT=self.report,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.write_valid()

    def valid_record(self):
        return {
            "profile_id": "AP-LEARN-BASELINE-001",
            "profile_title": "Test Profile",
            "profile_path": "docs/baselines/learning-profile-v0.1.md",
            "revision": "r1",
            "sha256": hashlib.sha256(PROFILE_BYTES).hexdigest(),
            "status": "ACCEPTED_DESIGN",
            "approved_by": "Vacua",
            "approval_reference": "test",
            "approved_at": "2026-11-18T18:09:16-06:00",
            "scope_limits": ["No learning service installed"],
        }

    def write_valid(self):
        self.profile.write_bytes(PROFILE_BYTES)
        self.write_record(self.valid_record())

    def write_record(self, record, path=None):
        target = path or self.acceptance
        target.write_text(json.dumps(record, indent=2) + "\n")

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = repo_health.main(list(args))
        except SystemExit as exc:
            code = exc.code
        return code, out.getvalue(), err.getvalue()

    @contextlib.contextmanager
    def frozen(self, now=FIXED_NOW):
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(repo_health, "datetime", fixed_datetime(now)))
            stack.enter_context(mock.patch.object(
                repo_health, "git_status",
                return_value={"ok": True, "clean": True, "changed_paths": 0},
            ))
            stack.enter_context(mock.patch.object(repo_health, "load_per_cpu", return_value=0.25))
            stack.enter_context(mock.patch.object(
                repo_health.shutil, "disk_usage",
                return_value=types.SimpleNamespace(free=10**12),
            ))
            yield

    def assert_plain_error(self, code, out, err, needle):
        self.assertNotEqual(code, 0)
        self.assertNotIn("Traceback", out + err)
        lines = err.strip().splitlines()
        self.assertEqual(len(lines), 1, err)
        self.assertTrue(lines[0].startswith("Error: "), err)
        self.assertIn(needle, lines[0])
        self.assertNotIn(str(self.root), out + err)
        if out.strip():
            report = json.loads(out)
            self.assertFalse(report["profile"]["ok"])
            self.assertNotIn("Traceback", report["profile"]["error"])
            self.assertNotIn(str(self.root), report["profile"]["error"])

    def assert_nothing_written(self, old=None):
        if old is None:
            self.assertFalse(self.report.exists())
        else:
            self.assertEqual(self.report.read_bytes(), old)
        leftovers = [p.name for p in self.git_dir.iterdir() if p.name != self.report.name]
        self.assertEqual(leftovers, [])

    # 1. Input

    def test_missing_and_empty_config_refused_plainly_and_nothing_written(self):
        for name, mutate, needle in (
            ("missing", lambda: self.acceptance.unlink(), "No such file"),
            ("empty", lambda: self.acceptance.write_text(""), "empty"),
        ):
            with self.subTest(case=name):
                self.write_valid()
                mutate()
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_error(code, out, err, needle)
                self.assertIn(self.acceptance.name, err)
                self.assert_nothing_written()

    def test_bad_types_refused_plainly_and_nothing_written(self):
        cases = [
            ("profile_id_list", "profile_id", ["id"], "profile_id"),
            ("profile_title_number", "profile_title", 7, "profile_title"),
            ("status_number", "status", 7, "status"),
            ("sha_bool", "sha256", True, "sha256"),
            ("approved_at_number", "approved_at", 20261118, "approved_at"),
            ("scope_limits_string", "scope_limits", "not a list", "scope_limits"),
            ("scope_limits_number", "scope_limits", [1, 2], "scope_limits"),
            ("supersedes_list", "supersedes", ["bad"], "supersedes"),
        ]
        for name, field, value, needle in cases:
            with self.subTest(case=name):
                self.write_valid()
                record = self.valid_record()
                record[field] = value
                self.write_record(record)
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_error(code, out, err, needle)
                self.assert_nothing_written()

    def test_bad_dates_and_bad_timezone_offsets_are_plain_errors(self):
        bad = [
            ("not_a_date", "not-a-date"),
            ("month_13", "2026-13-01T00:00:00+00:00"),
            ("feb_30", "2026-02-30T00:00:00+00:00"),
            ("hour_25", "2026-11-18T25:00:00+00:00"),
            ("offset_out_of_range", "2026-11-18T18:00:00+25:00"),
            ("offset_minutes_bad", "2026-11-18T18:00:00+05:99"),
            ("timezone_name", "2026-11-18T18:00:00 CST"),
            ("trailing_text", "2026-11-18T18:00:00+00:00 later"),
        ]
        for name, value in bad:
            with self.subTest(case=name):
                self.write_valid()
                self.report.unlink(missing_ok=True)
                record = self.valid_record()
                record["approved_at"] = value
                self.write_record(record)
                with self.frozen():
                    code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_error(code, out, err, "approved_at")
                self.assert_nothing_written()

    def test_valid_offsets_and_naive_date_are_accepted_as_current_rule(self):
        for name, value in (
            ("utc_offset", "2026-11-18T18:09:16+00:00"),
            ("negative_offset", "2026-11-18T18:09:16-06:00"),
            ("zulu", "2026-11-18T18:09:16Z"),
            ("naive", "2026-11-18T18:09:16"),
        ):
            with self.subTest(case=name):
                self.write_valid()
                record = self.valid_record()
                record["approved_at"] = value
                self.write_record(record)
                with self.frozen():
                    code, out, err = self.run_cli("--once", "--json")
                self.assertEqual(code, 0, err)
                self.assertEqual(err, "")
                self.assertTrue(json.loads(out)["profile"]["ok"])

    def test_unknown_profile_or_supersedes_field_refused_plainly(self):
        for name, mutate, needle in (
            ("top_unknown", lambda r: r.__setitem__("note", "x"), "unknown"),
            ("supersedes_unknown", lambda r: r.__setitem__("supersedes", {"other": "x"}), "unknown"),
        ):
            with self.subTest(case=name):
                self.write_valid()
                record = self.valid_record()
                mutate(record)
                self.write_record(record)
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_error(code, out, err, needle)
                self.assert_nothing_written()

    def test_two_records_with_same_profile_id_refused_unless_superseded(self):
        other = self.baselines / "other.acceptance.json"
        self.write_record(self.valid_record(), path=other)
        code, out, err = self.run_cli("--once", "--json")
        self.assert_plain_error(code, out, err, "duplicate")
        self.assertIn(self.acceptance.name, err)
        self.assert_nothing_written()

        other.unlink()
        self.write_valid()
        old = self.baselines / "old.acceptance.json"
        self.write_record({"profile_id": "AP-LEARN-BASELINE-001", "status": "ARCHIVED"}, path=old)
        record = self.valid_record()
        record["supersedes"] = {"record": "docs/baselines/old.acceptance.json"}
        self.write_record(record)
        code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(self.report.exists())

    def test_malformed_extra_acceptance_file_stays_ignored(self):
        (self.baselines / "other-profile.acceptance.json").write_text("not json")
        with self.frozen():
            code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(self.report.exists())

    # 2. Approval-date floor

    def test_before_floor_refused_with_same_plain_line_every_time(self):
        record = self.valid_record()
        record["approved_at"] = "2026-10-31T23:59:59+00:00"
        self.write_record(record)
        with self.frozen():
            first = self.run_cli("--once", "--json")
            second = self.run_cli("--once", "--json")
        self.assertEqual(first, second)
        self.assert_plain_error(*first, "baseline")
        self.assertIn("2026-11-01", first[2])
        self.assert_nothing_written()

    def test_exact_floor_is_accepted(self):
        for name, value in (
            ("utc_exact", "2026-11-01T00:00:00+00:00"),
            ("date_only", "2026-11-01"),
            ("offset_exact", "2026-10-31T19:00:00-05:00"),
        ):
            with self.subTest(case=name):
                self.write_valid()
                record = self.valid_record()
                record["approved_at"] = value
                self.write_record(record)
                with self.frozen():
                    code, out, err = self.run_cli("--once", "--json")
                self.assertEqual(code, 0, err)
                self.assertEqual(err, "")
                self.assertTrue(json.loads(out)["profile"]["ok"])

    def test_missing_approval_date_is_accepted_as_current_rule(self):
        record = self.valid_record()
        del record["approved_at"]
        self.write_record(record)
        with self.frozen():
            code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(json.loads(out)["profile"]["ok"])

    # 3. Writes

    def test_two_writers_at_once_end_with_one_complete_report(self):
        old = json.dumps({"old": True}, indent=2, sort_keys=True).encode() + b"\n"
        self.report.write_bytes(old)
        payloads = [
            {"writer": n, "status": "OK", "padding": "x" * 5000}
            for n in range(4)
        ]
        candidates = {
            (json.dumps(p, indent=2, sort_keys=True) + "\n").encode()
            for p in payloads
        }
        barrier = threading.Barrier(len(payloads))

        def worker(payload):
            barrier.wait()
            self.assertIsNone(repo_health.write_report(payload))

        threads = [threading.Thread(target=worker, args=(p,)) for p in payloads]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        final = self.report.read_bytes()
        self.assertIn(final, candidates | {old})
        json.loads(final)
        self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])

    def test_full_disk_during_write_or_replace_leaves_old_readable(self):
        old = b'{"old": true}\n'
        for name, patch_target in (("write_fsync", "fsync"), ("replace", "replace")):
            with self.subTest(case=name):
                self.report.write_bytes(old)
                error = OSError(errno.ENOSPC, "No space left on device")
                with mock.patch.object(repo_health.os, patch_target, side_effect=error):
                    result = repo_health.write_report({"status": "NEW"})
                self.assertIsInstance(result, str)
                self.assertIn("cannot write report", result)
                self.assertEqual(self.report.read_bytes(), old)
                self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])

    def test_read_only_folder_refuses_write_and_old_stays_readable(self):
        old = b'{"old": "readable"}\n'
        self.report.write_bytes(old)
        if os.geteuid() == 0:
            self.skipTest("root can write in a read-only folder")
        self.git_dir.chmod(0o555)
        try:
            with self.frozen():
                code, out, err = self.run_cli("--once", "--json")
            self.assertNotEqual(code, 0)
            self.assertNotIn("Traceback", out + err)
            lines = err.strip().splitlines()
            self.assertEqual(len(lines), 1, err)
            self.assertTrue(lines[0].startswith("Error: "), err)
            self.assertIn("cannot write report", lines[0])
            self.assertNotIn(str(self.root), out + err)
            self.assertEqual(self.report.read_bytes(), old)
            self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])
        finally:
            self.git_dir.chmod(0o755)

    def test_halfway_write_failure_leaves_old_report(self):
        old = b'{"old": "whole"}\n'
        self.report.write_bytes(old)
        real_fdopen = os.fdopen

        def half_fdopen(fd, *args, **kwargs):
            real = real_fdopen(fd, *args, **kwargs)

            class HalfWriter:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    real.close()
                    return False

                def write(self, text):
                    real.write(text[: max(1, len(text) // 2)])
                    real.flush()
                    raise OSError("write died halfway")

                def fileno(self):
                    return real.fileno()

            return HalfWriter()

        with mock.patch.object(repo_health.os, "fdopen", half_fdopen):
            result = repo_health.write_report({"status": "NEW"})
        self.assertIn("cannot write report", result)
        self.assertEqual(self.report.read_bytes(), old)
        self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])

    # 4. Time

    def test_clock_jumps_back_future_record_refused_plainly(self):
        with self.frozen(now=datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)):
            code, out, err = self.run_cli("--once", "--json")
        self.assert_plain_error(code, out, err, "future")
        self.assert_nothing_written()
        with self.frozen(now=FIXED_NOW):
            code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.report.exists())

    def test_clock_jumps_back_future_dated_lock_is_stale(self):
        self.lock.write_text("garbage")
        future = time.time() + 3600
        os.utime(self.lock, (future, future))
        stale, reason = repo_health.lock_staleness(self.lock, now=time.time())
        self.assertTrue(stale)
        self.assertIn("clock", reason)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(repo_health.acquire_lock())

    def test_two_records_same_second_stable_and_deduplicated(self):
        with self.frozen(now=FIXED_NOW.replace(microsecond=0)):
            first = self.run_cli("--once", "--json")
            second = self.run_cli("--once", "--json")
        self.assertEqual(first, second)
        self.assertEqual(first[2], "")
        report = json.loads(first[1])
        self.assertEqual(list(report.keys()), sorted(report.keys()))
        self.assertEqual(report["time"], "2026-12-19T12:00:00+00:00")
        self.assertEqual(self.report.read_text(), first[1])
        self.assertEqual(len(json.loads(self.report.read_text())), len(report))

    # 5. Hostile text

    def test_hostile_status_and_unknown_field_never_raw_in_report_or_error(self):
        cases = []
        record = self.valid_record()
        record["status"] = HOSTILE
        cases.append(("status", record, "not_accepted"))
        record = self.valid_record()
        record["bad" + HOSTILE] = 1
        cases.append(("unknown_key", record, "unknown"))
        for name, value, needle in cases:
            with self.subTest(case=name):
                self.write_valid()
                self.write_record(value)
                with self.frozen():
                    code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_error(code, out, err, needle)
                self.assert_nothing_written()
                combined = out + err
                for raw in (
                    "$(touch pwned)", "`echo hi`", "\n@mention", "[link]",
                    "user@example.com", "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
                ):
                    self.assertNotIn(raw, combined)
                report = json.loads(out)
                self.assertNotIn(HOSTILE, json.dumps(report))

    def test_hostile_fields_never_reach_shell_or_report(self):
        record = self.valid_record()
        record["profile_title"] = HOSTILE + " " + "A" * 4000
        record["approval_reference"] = HOSTILE
        record["scope_limits"] = [HOSTILE, "B" * 4000]
        self.write_record(record)
        calls = []

        def fake_run(*args, **kwargs):
            calls.append((args, kwargs))
            return types.SimpleNamespace(stdout="", returncode=0)

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(repo_health, "datetime", fixed_datetime(FIXED_NOW)))
            stack.enter_context(mock.patch.object(repo_health, "load_per_cpu", return_value=0.25))
            stack.enter_context(mock.patch.object(
                repo_health.shutil, "disk_usage",
                return_value=types.SimpleNamespace(free=10**12),
            ))
            stack.enter_context(mock.patch.object(repo_health.subprocess, "run", side_effect=fake_run))
            code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(calls)
        for args, kwargs in calls:
            self.assertFalse(kwargs.get("shell", False))
            command = args[0]
            self.assertIsInstance(command, list)
            joined = " ".join(str(part) for part in command)
            for raw in ("$(touch pwned)", "`echo hi`", "@mention", "user@example.com", "ghp_"):
                self.assertNotIn(raw, joined)
        combined = out + self.report.read_text()
        for raw in (
            "$(touch pwned)", "`echo hi`", "\n@mention", "[link]",
            "user@example.com", "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            "A" * 100, "B" * 100,
        ):
            self.assertNotIn(raw, combined)

    # 6. Output

    def test_two_runs_same_input_print_same_bytes(self):
        with self.frozen():
            first = self.run_cli("--once", "--json")
            second = self.run_cli("--once", "--json")
        self.assertEqual(first, second)
        self.assertEqual(first[2], "")
        self.assertEqual(self.report.read_text(), first[1])

    def test_invalid_input_report_has_no_local_path_token_or_email(self):
        record = self.valid_record()
        record["status"] = "PENDING user@example.com ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        self.write_record(record)
        with self.frozen():
            code, out, err = self.run_cli("--once", "--json")
        self.assertGreater(code, 0)
        report = json.loads(out)
        text = json.dumps(report) + err
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("/workspace/", text)
        self.assertNotIn("/tmp/", text)
        self.assertNotIn("user@example.com", text)
        self.assertNotIn("ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", text)

    # 7. CI wiring and guard

    def test_ci_step_and_guard_rules_are_present(self):
        workflow = (ROOT / ".github" / "workflows" / "pre-push-audit.yml").read_text()
        self.assertIn("jobs:\n  audit:", workflow)
        self.assertIn("bash hooks/pre-push-audit.sh --check", workflow)
        makefile = (ROOT / "Makefile").read_text()
        self.assertIn("unittest discover -s tests -v", makefile)
        source = (ROOT / "tools" / "repo_health.py").read_text()
        self.assertIn("BASELINE_APPROVED_AT = datetime(2026, 11, 1", source)
        self.assertIn("parsed < BASELINE_APPROVED_AT", source)
        self.assertIn("tempfile.mkstemp", source)
        self.assertIn("os.fsync", source)
        self.assertIn("os.replace(tmp, REPORT)", source)
        start = source.index("def write_report(")
        end = source.index("\ndef _pid_alive(", start)
        body = source[start:end]
        self.assertIn("os.replace(tmp, REPORT)", body)
        self.assertNotIn("REPORT.write", body)
        self.assertNotIn("open(REPORT", body)


if __name__ == "__main__":
    unittest.main()
