import ctypes
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import perf_watcher as pw  # noqa: E402


def sample(t, **kw):
    base = dict(ram_free_gb=8.0, ram_total_gb=16.0, commit_pct=40.0, cpu_pct=5.0,
                disk_busy_pct=1.0, gpu_pct=0.0, drives={"C:": (100.0, 500.0)})
    base.update(kw)
    return pw.Sample(t=t, **base)


def kinds(alerts):
    return [k for k, _ in alerts]


class LanguageTest(unittest.TestCase):
    def test_setting_wins_auto_follows_windows(self):
        self.assertEqual(pw.pick_language("en"), "en")
        self.assertEqual(pw.pick_language("de"), "de")
        self.assertEqual(pw.pick_language("auto"), "de" if pw._is_german() else "en")


class HelperTest(unittest.TestCase):
    def test_repeated_names_are_summed(self):
        # regression 08.12.2026: PDH repeats 'claude' for each process; a dict kept only one
        rows = [("claude", 100.0), ("claude", 900.0), ("chrome", 50.0), ("chrome#1", 25.0),
                ("_Total", 9999.0), ("Idle", 5.0)]
        self.assertEqual(pw.merge_instances(rows), {"claude": 1000.0, "chrome": 75.0})

    def test_gpu_takes_busiest_engine_type(self):
        rows = [("pid_1_luid_x_phys_0_eng_0_engtype_3D", 40.0),
                ("pid_2_luid_x_phys_0_eng_0_engtype_3D", 30.0),
                ("pid_1_luid_x_phys_0_eng_5_engtype_Copy", 90.0)]
        self.assertEqual(pw.gpu_percent(rows), 90.0)
        self.assertIsNone(pw.gpu_percent([]))

    def test_busiest_single_disk_not_the_average(self):
        # Spock 5: two disks, one at 100 %: the _Total average would say 50 %
        rows = [("0 C:", 0.0), ("1 E:", 100.0), ("_Total", 50.0)]
        self.assertEqual(pw.busiest_disk(rows), 100.0)
        self.assertIsNone(pw.busiest_disk([("_Total", 50.0)]))

    def test_every_text_formats_with_real_alert_values(self):
        # Spock 20: a typo in a placeholder would only show up when an alert fires
        d = pw.Detector(pw.Limits(sustain_s=0, cooldown_s=0))
        alerts = d.check(sample(0, ram_free_gb=0.5, commit_pct=99, cpu_pct=99, disk_busy_pct=99,
                                drives={"C:": (1.0, 500.0)}))
        self.assertEqual(sorted(kinds(alerts)), ["commit", "cpu", "disk_busy", "disk_free", "ram"])
        for lang in ("en", "de"):
            for kind, vals in alerts:
                self.assertTrue(pw.TEXTS[lang][kind].format(**vals))

    def test_status_line_with_and_without_drives(self):
        self.assertIn("C:=100GB", pw.status_line(sample(0)))
        self.assertIn("cpu=-", pw.status_line(sample(0, cpu_pct=None, drives=None)))


class DetectorTest(unittest.TestCase):
    def setUp(self):
        self.d = pw.Detector(pw.Limits())

    def test_quiet_machine_no_alert(self):
        self.assertEqual(self.d.check(sample(0)), [])

    def test_ram_default_is_ten_percent_of_installed(self):
        self.assertEqual(self.d.check(sample(0, ram_free_gb=1.5)), [])
        for t in range(10, 60, 10): self.d.check(sample(t, ram_free_gb=1.5))
        self.assertEqual(kinds(self.d.check(sample(60, ram_free_gb=1.5))), ["ram"])
        self.assertEqual(pw.Detector(pw.Limits()).check(sample(0, ram_free_gb=1.7)), [])

    def test_ram_minimum_one_gb_on_small_machines(self):
        d = pw.Detector(pw.Limits())
        self.assertEqual(d.check(sample(0, ram_total_gb=4.0, ram_free_gb=1.2)), [])
        for t in range(1, 61, 10): self.assertEqual(d.check(sample(t, ram_total_gb=4.0, ram_free_gb=0.9)), [])
        self.assertEqual(kinds(d.check(sample(61, ram_total_gb=4.0, ram_free_gb=0.9))), ["ram"])

    def test_cpu_needs_to_stay_high(self):
        for t in range(0, 60, 10):
            self.assertEqual(self.d.check(sample(t, cpu_pct=99)), [])
        a = self.d.check(sample(60, cpu_pct=99))
        self.assertEqual(kinds(a), ["cpu"])
        self.assertEqual(a[0][1]["secs"], 60)

    def test_cpu_dip_resets_the_timer(self):
        self.d.check(sample(0, cpu_pct=99))
        self.d.check(sample(10, cpu_pct=20))
        for t in range(20, 80, 10):
            self.assertEqual(self.d.check(sample(t, cpu_pct=99)), [])
        self.assertEqual(kinds(self.d.check(sample(80, cpu_pct=99))), ["cpu"])

    def test_sleep_gap_resets_the_timer(self):
        # Spock 14: after standby it must not say 'CPU high for 8 hours'
        self.d.check(sample(0, cpu_pct=99))
        self.assertEqual(self.d.check(sample(8 * 3600, cpu_pct=99)), [])

    def test_cooldown_per_alert(self):
        d = pw.Detector(pw.Limits())
        for t in range(0, 670, 10):
            got = kinds(d.check(sample(t, ram_free_gb=0.5)))
            self.assertEqual(got, ["ram"] if t in (60, 660) else [], t)

    def test_drive_alert_only_when_it_becomes_low(self):
        # Spock 3: a nearly full drive must not alert every 10 minutes forever
        low = {"C:": (2.0, 500.0)}
        self.assertEqual(kinds(self.d.check(sample(0, drives=low))), ["disk_free"])
        for t in range(10, 3000, 10):
            self.assertEqual(self.d.check(sample(t, drives=low)), [])
        self.d.check(sample(3000, drives={"C:": (100.0, 500.0)}))
        self.assertEqual(kinds(self.d.check(sample(3010, drives=low))), ["disk_free"])

    def test_drive_hovering_at_the_limit_alerts_once_per_cooldown(self):
        low, ok = {"C:": (4.9, 500.0)}, {"C:": (5.1, 500.0)}
        fired = 0
        for t in range(0, 600, 60):
            fired += len(self.d.check(sample(t, drives=low if (t // 60) % 2 == 0 else ok)))
        self.assertEqual(fired, 1)

    def test_drive_percent_rule(self):
        # 40 GB free of 1000 GB is under 5 %, although more than 5 GB
        got = self.d.check(sample(0, drives={"E:": (40.0, 1000.0)}))
        self.assertEqual(got, [("disk_free", {"drive": "E:", "free": 40.0})])

    def test_drives_not_checked_this_round_keep_state(self):
        self.d.check(sample(0, drives={"C:": (2.0, 500.0)}))
        self.d.check(sample(10, drives=None))
        self.assertEqual(self.d.check(sample(20, drives={"C:": (2.0, 500.0)})), [])

    def test_missing_counters_never_alert(self):
        self.assertEqual(self.d.check(sample(0, cpu_pct=None, disk_busy_pct=None, gpu_pct=None)), [])


class LogTest(unittest.TestCase):
    def test_log_never_raises_and_rotates(self):
        # Spock 2: a full or broken disk must not kill the watcher
        with tempfile.TemporaryDirectory() as d:
            bad = pw.Log(os.path.join(d, "missing-dir", "x", "alerts.log"))
            bad.write("line")  # must not raise
            log = pw.Log(os.path.join(d, "alerts.log"))
            with open(log.path, "w") as f:
                f.write("x" * (pw.LOG_MAX_BYTES + 1))
            log.write("new")
            self.assertTrue(os.path.exists(log.path + ".old"))
            self.assertLess(os.path.getsize(log.path), 100)

    def test_same_error_logged_once_per_hour(self):
        with tempfile.TemporaryDirectory() as d:
            log = pw.Log(os.path.join(d, "alerts.log"))
            for _ in range(5):
                log.error(OSError("disk full"))
            with open(log.path, encoding="utf-8") as f:
                self.assertEqual(f.read().count("ERROR"), 1)

    def test_interval_must_be_positive(self):
        with self.assertRaises(SystemExit):
            pw.parse(["--interval", "0"])


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsSmokeTest(unittest.TestCase):
    def test_counters_and_top_processes_work(self):
        p = pw.Pdh(pw.SYSTEM_COUNTERS)
        time.sleep(1)
        s = pw.take_sample(p, with_drives=True)
        p.close()
        self.assertIsNotNone(s.cpu_pct)
        self.assertGreater(s.ram_total_gb, 0.5)
        self.assertTrue(s.drives)
        self.assertTrue(pw.top_processes("ram"))

    def setUp(self):
        # private object names, so an installed watcher on this PC does not interfere
        self.suffix = f"-test{os.getpid()}"
        self.env = dict(os.environ, LOCALAPPDATA=tempfile.mkdtemp(), PERF_WATCHER_NAME=self.suffix)
        self.cmd = [sys.executable, os.path.join(ROOT, "perf_watcher.py"), "--no-overlay", "--no-tray", "--interval", "2"]

    def _event(self, access):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenEventW.restype = ctypes.c_void_p
        return k, k.OpenEventW(access, False, f"Local\\perf-watcher{self.suffix}-stop")

    def _stop(self):
        k, h = self._event(0x0002)
        if h:
            k.SetEvent(ctypes.c_void_p(h))
            k.CloseHandle(ctypes.c_void_p(h))
        return bool(h)

    def test_start_twice_then_stop(self):
        # Spock 1: second copy exits, stop works at once
        first = subprocess.Popen(self.cmd, env=self.env)
        try:
            time.sleep(3)
            self.assertIsNone(first.poll(), "first copy must keep running")
            second = subprocess.run(self.cmd, env=self.env, timeout=20)
            self.assertEqual(second.returncode, 0)
            t0 = time.time()
            self.assertTrue(self._stop())
            first.wait(timeout=10)
            self.assertLess(time.time() - t0, 5, "stop must not wait for the interval")
            status = os.path.join(self.env["LOCALAPPDATA"], "perf-watcher", "status.txt")
            self.assertTrue(os.path.exists(status))
        finally:
            if first.poll() is None:
                first.kill()

    def test_new_copy_survives_a_stop_signal_left_set(self):
        # Spock, 2nd review: an installer that set the stop event and still holds the
        # handle keeps it alive and set; the next copy must not quit at once
        first = subprocess.Popen(self.cmd, env=self.env)
        time.sleep(2)  # the event exists only once the watcher runs
        k, held = self._event(0x001F0003)  # EVENT_ALL_ACCESS, kept open on purpose
        self.assertTrue(held, "watcher did not create its stop event")
        try:
            k.SetEvent(ctypes.c_void_p(held))
            first.wait(timeout=10)
            second = subprocess.Popen(self.cmd, env=self.env)
            time.sleep(6)
            self.assertIsNone(second.poll(), "new copy quit because of the old stop signal")
            self._stop()
            second.wait(timeout=10)
        finally:
            k.CloseHandle(ctypes.c_void_p(held))
            for p in (first, locals().get("second")):
                if p is not None and p.poll() is None:
                    p.kill()

    def test_runs_on_an_isolated_python(self):
        # the setup's embeddable Python runs isolated (its ._pth file): the script's folder is not on sys.path,
        # yet "import tray" must work, from any working folder
        cmd = [sys.executable, "-I", os.path.join(ROOT, "perf_watcher.py"), "--once", "--no-overlay", "--no-tray"]
        r = subprocess.run(cmd, env=self.env, cwd=tempfile.gettempdir(), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
