import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import repo_health  # noqa: E402

PROFILE = ROOT / "docs/baselines/learning-profile-v0.1.md"
ACCEPTANCE = ROOT / "docs/baselines/learning-profile-v0.1.acceptance.json"
R1_ACCEPTANCE = ROOT / "docs/baselines/learning-profile-v0.1-r1.acceptance.json"


class ProfileIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(ACCEPTANCE.read_text())

    def test_profile_matches_recorded_reconstruction_hash(self):
        actual = hashlib.sha256(PROFILE.read_bytes()).hexdigest()
        self.assertEqual(actual, self.record["reconstruction"]["sha256"])

    def test_acceptance_links_profile_and_preserves_original_hash(self):
        self.assertEqual(self.record["profile_id"], "AP-LEARN-BASELINE-001")
        self.assertEqual(self.record["profile_path"], "docs/baselines/learning-profile-v0.1.md")
        self.assertEqual(
            self.record["original_artifact"]["sha256"],
            "fa809aeeb31a4f9fcac60a5ec280f31f81ed93a537dd76c9f4bd8a31d23cb731",
        )
        self.assertFalse(self.record["reconstruction"]["matches_original"])

    def test_original_record_preserved_unchanged(self):
        self.assertEqual(self.record["reconstruction"]["acceptance"], "PENDING_REACCEPTANCE")


class ReacceptanceTests(unittest.TestCase):
    def setUp(self):
        self.r1 = json.loads(R1_ACCEPTANCE.read_text())
        self.original = json.loads(ACCEPTANCE.read_text())

    def test_r1_accepts_the_current_profile_text(self):
        actual = hashlib.sha256(PROFILE.read_bytes()).hexdigest()
        self.assertEqual(self.r1["sha256"], actual)
        self.assertEqual(self.r1["sha256"], self.original["reconstruction"]["sha256"])
        self.assertEqual(self.r1["status"], "ACCEPTED_DESIGN")
        self.assertEqual(self.r1["approved_by"], "Vacua")

    def test_r1_links_superseded_record_and_original_hash(self):
        sup = self.r1["supersedes"]
        self.assertEqual(sup["record"], "docs/baselines/learning-profile-v0.1.acceptance.json")
        self.assertEqual(sup["original_sha256"], self.original["original_artifact"]["sha256"])

    def test_monitor_reads_r1_record(self):
        self.assertEqual(repo_health.ACCEPTANCE, R1_ACCEPTANCE)
        self.assertTrue(repo_health.check_profile()["ok"])


class CadenceTests(unittest.TestCase):
    def test_normal_interval_without_pressure(self):
        self.assertEqual(repo_health.next_interval(False, 0), (300, 0))

    def test_backoff_steps_cap_at_thirty_minutes(self):
        level, seen = 0, []
        for _ in range(5):
            interval, level = repo_health.next_interval(True, level)
            seen.append(interval)
        self.assertEqual(seen, [600, 1200, 1800, 1800, 1800])

    def test_recovery_returns_to_normal(self):
        self.assertEqual(repo_health.next_interval(False, 3), (300, 0))

    def test_pressure_detection(self):
        self.assertEqual(repo_health.detect_pressure(10**12, 0.1), [])
        self.assertEqual(repo_health.detect_pressure(1, 9.0), ["low_disk", "high_load"])
        self.assertEqual(repo_health.detect_pressure(10**12, None), [])


class LockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lock = Path(self.tmp.name) / "repo-health.lock"
        patcher = mock.patch.object(repo_health, "LOCK", self.lock)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def dead_pid() -> int:
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        return proc.pid

    def test_acquire_writes_pid_and_timestamp(self):
        self.assertTrue(repo_health.acquire_lock())
        pid, stamp = self.lock.read_text().split()
        self.assertEqual(int(pid), os.getpid())
        self.assertLess(abs(float(stamp) - time.time()), 60)

    def test_live_lock_is_respected(self):
        self.lock.write_text(f"{os.getpid()} {time.time():.0f}")
        self.assertFalse(repo_health.acquire_lock())
        self.assertTrue(self.lock.exists())

    def test_dead_holder_pid_is_broken(self):
        self.lock.write_text(f"{self.dead_pid()} {time.time():.0f}")
        self.assertTrue(repo_health.acquire_lock())
        self.assertEqual(int(self.lock.read_text().split()[0]), os.getpid())

    def test_lock_older_than_limit_is_broken(self):
        old = time.time() - repo_health.LOCK_STALE_AFTER - 60
        self.lock.write_text(f"{os.getpid()} {old:.0f}")
        self.assertTrue(repo_health.acquire_lock())

    def test_unparsed_lock_falls_back_to_mtime(self):
        self.lock.write_text("garbage")
        old = time.time() - repo_health.LOCK_STALE_AFTER - 60
        os.utime(self.lock, (old, old))
        self.assertTrue(repo_health.acquire_lock())

    def test_staleness_reason_names_the_cause(self):
        self.lock.write_text(f"{self.dead_pid()} {time.time():.0f}")
        stale, reason = repo_health.lock_staleness(self.lock)
        self.assertTrue(stale)
        self.assertIn("not running", reason)


if __name__ == "__main__":
    unittest.main()
