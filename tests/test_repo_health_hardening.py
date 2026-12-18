import contextlib
import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
import sys

sys.path.insert(0, str(ROOT))

from tools import repo_health  # noqa: E402

PROFILE_BYTES = b"# test learning profile\n"


class RepoHealthHardeningTests(unittest.TestCase):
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
        self.acceptance.write_text(json.dumps(self.valid_record(), indent=2) + "\n")

    def write_record(self, record):
        self.acceptance.write_text(json.dumps(record, indent=2) + "\n")

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = repo_health.main(list(args))
        except SystemExit as exc:
            code = exc.code
        return code, out.getvalue(), err.getvalue()

    def assert_plain_failure(self, code, out, err, needle, *, json_out=True):
        self.assertNotEqual(code, 0)
        self.assertNotIn("Traceback", out + err)
        lines = err.strip().splitlines()
        self.assertEqual(len(lines), 1, err)
        self.assertTrue(lines[0].startswith("Error: "), err)
        self.assertIn(needle, lines[0])
        if json_out and out.strip():
            report = json.loads(out)
            self.assertFalse(report["profile"]["ok"])
            self.assertIn(needle, report["profile"]["error"])
            self.assertNotIn("Traceback", report["profile"]["error"])

    def test_bad_acceptance_files_fail_with_one_plain_line(self):
        cases = {
            "missing": lambda: self.acceptance.unlink(),
            "empty": lambda: self.acceptance.write_text(""),
            "garbage": lambda: self.acceptance.write_text("not json at all"),
            "truncated": lambda: self.acceptance.write_text('{"status": "ACCEPTED_DESIGN"'),
            "huge": lambda: self.acceptance.write_text("{" + " " * 2_000_000 + "}"),
            "list": lambda: self.acceptance.write_text("[]"),
            "null": lambda: self.acceptance.write_text("null"),
        }
        expected = {
            "missing": "No such file",
            "empty": "empty",
            "garbage": "invalid JSON",
            "truncated": "invalid JSON",
            "huge": "too large",
            "list": "JSON object",
            "null": "JSON object",
        }
        for name, mutate in cases.items():
            with self.subTest(case=name):
                self.write_valid()
                mutate()
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_failure(code, out, err, expected[name])
                self.assertIn(self.acceptance.name, err)

    def test_wrong_shapes_and_bad_fields_fail_plainly(self):
        cases = []
        record = self.valid_record()
        record["sha256"] = 123
        cases.append(("number_sha", record, "sha256"))
        record = self.valid_record()
        record["status"] = 123
        cases.append(("number_status", record, "status"))
        record = self.valid_record()
        record["scope_limits"] = [["nested"]]
        cases.append(("nested_scope", record, "scope_limits"))
        record = self.valid_record()
        record["supersedes"] = ["not", "a", "map"]
        cases.append(("list_supersedes", record, "supersedes"))
        record = self.valid_record()
        record["unexpected"] = True
        cases.append(("extra_field", record, "unknown"))
        record = self.valid_record()
        del record["sha256"]
        cases.append(("missing_sha", record, "sha256"))
        record = self.valid_record()
        del record["status"]
        cases.append(("missing_status", record, "status"))
        record = self.valid_record()
        record["status"] = "PENDING"
        cases.append(("not_accepted", record, "not_accepted"))
        record = self.valid_record()
        record["profile_id"] = "../escape"
        cases.append(("bad_profile_id", record, "profile_id"))
        record = self.valid_record()
        record["profile_path"] = "../../etc/passwd"
        cases.append(("bad_profile_path", record, "profile_path"))
        record = self.valid_record()
        record["score"] = -5
        cases.append(("negative_score", record, "unknown"))
        record = self.valid_record()
        record["count"] = 10**100
        cases.append(("huge_count", record, "unknown"))
        for name, value, needle in cases:
            with self.subTest(case=name):
                self.write_valid()
                self.write_record(value)
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_failure(code, out, err, needle)
                self.assertIn(self.acceptance.name, err)

    def test_bad_dates_fail_plainly(self):
        cases = {
            "unparseable": ("not-a-date", "approved_at"),
            "future": ("2999-01-01T00:00:00+00:00", "future"),
            "before_baseline": ("2020-01-01T00:00:00+00:00", "baseline"),
        }
        for name, (value, needle) in cases.items():
            with self.subTest(case=name):
                self.write_valid()
                record = self.valid_record()
                record["approved_at"] = value
                self.write_record(record)
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_failure(code, out, err, needle)
                self.assertIn(self.acceptance.name, err)

    def test_unicode_identifier_is_treated_as_opaque_text(self):
        record = self.valid_record()
        record["profile_id"] = "プロファイル-001"
        self.write_record(record)
        code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(json.loads(out)["profile"]["ok"])

    def test_bad_profile_files_fail_plainly(self):
        cases = [
            ("missing", lambda: self.profile.unlink(), "No such file"),
            ("empty", lambda: self.profile.write_bytes(b""), "empty"),
            ("garbage", lambda: self.profile.write_bytes(b"not markdown json"), "mismatch"),
            ("truncated", lambda: self.profile.write_bytes(PROFILE_BYTES[:-5]), "mismatch"),
            ("huge", lambda: self.profile.write_bytes(b"x" * 2_000_000), "too large"),
        ]
        for name, mutate, needle in cases:
            with self.subTest(case=name):
                self.write_valid()
                mutate()
                code, out, err = self.run_cli("--once", "--json")
                self.assert_plain_failure(code, out, err, needle)
                self.assertIn(self.profile.name, err)

    def test_missing_and_unwritable_state_folder_fail_without_partial_report(self):
        self.git_dir.rmdir()
        code, out, err = self.run_cli("--once", "--json")
        self.assert_plain_failure(code, out, err, "state folder", json_out=False)
        self.assertFalse(self.report.exists())
        self.git_dir.mkdir()
        old = b"OLD REPORT\n"
        self.report.write_bytes(old)
        self.report.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        try:
            self.git_dir.chmod(0o555)
            code, out, err = self.run_cli("--once", "--json")
            if os.geteuid() != 0:
                self.assert_plain_failure(code, out, err, "cannot write report", json_out=False)
                self.assertEqual(self.report.read_bytes(), old)
                self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])
            else:
                self.assertNotIn("Traceback", out + err)
        finally:
            self.git_dir.chmod(0o755)
            self.report.chmod(0o644)

    def test_atomic_report_write_failure_leaves_previous_report_intact(self):
        old = b"KEEP OLD\n"
        self.report.write_bytes(old)
        with mock.patch.object(repo_health.os, "replace", side_effect=OSError("disk full")):
            error = repo_health.write_report({"status": "OK"})
        self.assertIsInstance(error, str)
        self.assertIn("cannot write report", error)
        self.assertEqual(self.report.read_bytes(), old)
        self.assertEqual([p.name for p in self.git_dir.iterdir()], [self.report.name])

    def test_watch_missing_state_folder_is_plain(self):
        self.git_dir.rmdir()
        code, out, err = self.run_cli("--watch")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertTrue(err.startswith("Error: "))
        self.assertNotIn("Traceback", err)

    def test_many_baseline_files_do_not_hide_the_configured_profile(self):
        (self.baselines / "other-profile.acceptance.json").write_text("not json")
        (self.baselines / "other-profile.md").write_text("other")
        code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        report = json.loads(out)
        self.assertTrue(report["profile"]["ok"])
        self.assertEqual(list(report.keys()), sorted(report.keys()))

    def test_output_is_stable_and_json_only(self):
        fixed = {
            "time": "2026-12-18T00:00:00+00:00",
            "profile": repo_health.check_profile(),
            "disk_free_bytes": 123,
            "load_per_cpu": 0.5,
            "pressure": [],
            "git": {"ok": True, "clean": True, "changed_paths": 0},
            "status": "OK",
        }
        with mock.patch.object(repo_health, "run_check", return_value=fixed):
            first = self.run_cli("--once", "--json")
            second = self.run_cli("--once", "--json")
        self.assertEqual(first, second)
        self.assertEqual(first[2], "")
        self.assertNotIn("Warning", first[1])
        report = json.loads(first[1])
        self.assertEqual(list(report.keys()), sorted(report.keys()))
        self.assertEqual(self.report.read_text(), first[1])
        direct_a = json.dumps(repo_health.check_profile(), indent=2)
        direct_b = json.dumps(repo_health.check_profile(), indent=2)
        self.assertEqual(direct_a, direct_b)

    def test_bad_arguments_print_one_plain_error_line(self):
        cases = [
            ["--unknown-flag"],
            ["--once", "--watch"],
            ["--once=1"],
            ["--once", "extra-positional"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, out, err = self.run_cli(*argv)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                lines = err.strip().splitlines()
                self.assertEqual(len(lines), 1, err)
                self.assertTrue(lines[0].startswith("Error: "), err)
                self.assertNotIn("usage", err.lower())
                self.assertNotIn("Traceback", err)

    def test_writes_only_documented_report_and_reads_no_token_or_network(self):
        self.profile.chmod(0o444)
        self.acceptance.chmod(0o444)
        before = {
            p: (p.read_bytes(), p.stat().st_mode)
            for p in self.baselines.iterdir() if p.is_file()
        }
        sentinel = "SECRET_TOKEN_SENTINEL"
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": sentinel, "GH_TOKEN": sentinel}):
            with mock.patch("socket.socket", side_effect=AssertionError("network used")):
                code, out, err = self.run_cli("--once", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertNotIn(sentinel, out + err + self.report.read_text())
        after = {
            p: (p.read_bytes(), p.stat().st_mode)
            for p in self.baselines.iterdir() if p.is_file()
        }
        self.assertEqual(after, before)
        files = sorted(p.name for p in self.git_dir.iterdir())
        self.assertEqual(files, [self.report.name])
        report = json.loads(self.report.read_text())
        self.assertEqual(list(report.keys()), sorted(report.keys()))
        self.assertEqual(list(json.loads(out).keys()), list(report.keys()))


if __name__ == "__main__":
    unittest.main()
