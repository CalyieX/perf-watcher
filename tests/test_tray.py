"""Tests for the tray dot: settings, autostart toggle, icon, and the tray window starting and closing."""
import os
import sys
import tempfile
import threading
import time
import unittest
import uuid
import winreg
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["PERF_WATCHER_NAME"] = "-test-" + uuid.uuid4().hex[:8]  # never touch the real Run value
os.environ["PERF_WATCHER_STARTUP_DIR"] = tempfile.mkdtemp()      # nor the real Startup folder
import tray  # noqa: E402


class SettingsTest(unittest.TestCase):
    def test_default_on_and_round_trip(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        s = tray.Settings(p)
        self.assertTrue(s.notices)
        s.notices = False
        s.save()
        self.assertFalse(tray.Settings(p).notices)

    def test_language_round_trip_and_kept_by_tray_toggles(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        self.assertEqual(tray.Settings(p).language, "auto")
        with open(p, "w") as f:
            f.write('{"language": "en"}')
        s = tray.Settings(p)
        self.assertEqual(s.language, "en")
        s.notices = False
        s.save()  # a tray toggle must not drop the language
        self.assertEqual(tray.Settings(p).language, "en")
        with open(p, "w") as f:
            f.write('{"language": "fr"}')
        self.assertEqual(tray.Settings(p).language, "auto")  # unknown value: default

    def test_broken_file_falls_back_to_default(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        with open(p, "w") as f:
            f.write("{kaputt")
        self.assertTrue(tray.Settings(p).notices)


class AutostartTest(unittest.TestCase):
    def test_windows_disabled_shortcut_reports_off(self):
        with patch.object(tray.os.path, 'exists', return_value=True), \
             patch.object(tray, '_startup_approved', return_value=False):
            self.assertFalse(tray.autostart_get())

    def test_enabling_clears_windows_disabled_state(self):
        exe, args = tray.autostart_command(os.path.join(ROOT, 'perf_watcher.py'), [])
        with patch.object(tray, '_enable_startup_approval') as enable:
            tray.autostart_set(True, (exe, args))
            enable.assert_called_once()

    def test_windows_disabled_state_round_trip(self):
        path = tray._APPROVED_KEY + r'\StartupFolder'
        name = os.path.basename(tray.shortcut_path())
        exe, args = tray.autostart_command(os.path.join(ROOT, 'perf_watcher.py'), [])
        try:
            tray.autostart_set(True, (exe, args))
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, bytes([3]) + bytes(11))
            self.assertFalse(tray.autostart_get())
            tray.autostart_set(True, (exe, args))
            self.assertTrue(tray.autostart_get())
        finally:
            tray._enable_startup_approval()

    def tearDown(self):
        if "-test-" in tray.run_value_name():  # (never remove the real "perf-watcher" value)
            tray.autostart_set(False, "")

    def test_toggle_creates_and_removes_only_our_shortcut(self):
        self.assertIn("-test-", tray.run_value_name())
        self.assertFalse(tray.autostart_get())
        exe, args = tray.autostart_command(os.path.join(ROOT, "perf_watcher.py"), ["--cpu", "95"])
        self.assertIn('"--cpu" "95"', args)
        tray.autostart_set(True, (exe, args))
        self.assertTrue(os.path.exists(tray.shortcut_path()))
        self.assertTrue(tray.shortcut_path().endswith(tray.run_value_name() + ".lnk"))
        self.assertTrue(tray.autostart_get())
        tray.autostart_set(False, (exe, args))
        self.assertFalse(tray.autostart_get())
        tray.autostart_set(False, (exe, args))  # removing twice is fine

    def test_old_run_value_is_replaced_never_kept_twice(self):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, tray.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, tray.run_value_name(), 0, winreg.REG_SZ, "x")
        self.assertTrue(tray.autostart_get())
        tray.autostart_set(True, tray.autostart_command(os.path.join(ROOT, "perf_watcher.py"), []))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, tray.RUN_KEY) as k:
            self.assertRaises(OSError, winreg.QueryValueEx, k, tray.run_value_name())
        self.assertTrue(tray.autostart_get())

    def test_shortcut_target_and_arguments_round_trip(self):
        exe, args = tray.autostart_command(os.path.join(ROOT, "perf_watcher.py"), ["--cpu", "95"])
        tray.autostart_set(True, (exe, args))
        self.assertEqual(tray.read_shortcut(tray.shortcut_path()), (exe, args))

    def test_shortcut_starts_the_windowless_exe_that_runs_now(self):
        # the setup runs as perf-watcher.exe (its own name in Task Manager and Settings): the tray keeps that exe
        old = sys.executable
        d = tempfile.mkdtemp()
        for n in ("perf-watcher.exe", "pythonw.exe", "python.exe"):
            open(os.path.join(d, n), "wb").close()
        try:
            for running, expected in (("perf-watcher.exe", "perf-watcher.exe"), ("pythonw.exe", "pythonw.exe"),
                                      ("python.exe", "pythonw.exe")):
                sys.executable = os.path.join(d, running)
                self.assertEqual(tray.autostart_command("s.py", [])[0], os.path.join(d, expected), running)
        finally:
            sys.executable = old

    def test_any_folder_name_works(self):
        # Spock 08.12.2026: the PowerShell way failed outside the ANSI code page and on U+2019 (parsed as a quote)
        old = os.environ["PERF_WATCHER_STARTUP_DIR"]
        odd = os.path.join(tempfile.mkdtemp(), "ユーザー Пётр D’Angelo O'Brien Ä")
        os.environ["PERF_WATCHER_STARTUP_DIR"] = odd
        try:
            exe = os.path.join(odd, "pythonw.exe")
            tray.autostart_set(True, (exe, f'"{os.path.join(odd, "perf_watcher.py")}"'))
            self.assertTrue(tray.autostart_get())
            self.assertEqual(tray.read_shortcut(tray.shortcut_path()),
                             (exe, f'"{os.path.join(odd, "perf_watcher.py")}"'))
            tray.autostart_set(False, None)
            self.assertFalse(os.path.exists(tray.shortcut_path()))
        finally:
            os.environ["PERF_WATCHER_STARTUP_DIR"] = old


class OverflowTest(unittest.TestCase):
    def test_icon_is_never_pinned_to_the_taskbar(self):
        # Calyie 08.12.2026: the icon belongs in the overflow (^) with the other programs, as Windows places it;
        # neither the tray nor install.ps1 may set IsPromoted
        for name in ("tray.py", "install.ps1", "perf_watcher.py"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                self.assertNotIn("IsPromoted", f.read(), name)


class IconTest(unittest.TestCase):
    def test_badge_colour_transparent_corner_white_pulse(self):
        size = 32
        px = tray.icon_pixels(tray.GREEN, size)
        self.assertEqual(px[0] >> 24, 0)                       # corner transparent
        below = px[int(size * 0.75) * size + int(size * 0.25)]  # inside the badge, under the line
        self.assertEqual(below >> 24, 255)
        self.assertGreater((below >> 8) & 255, (below >> 16) & 255)  # green dominates
        y = int(0.55 * size)
        on_line = px[y * size + int(0.20 * size)]
        self.assertTrue(all(((on_line >> k) & 255) > 230 for k in (0, 8, 16)))  # white pulse line
        red = tray.icon_pixels(tray.RED, size)[int(size * 0.75) * size + int(size * 0.25)]
        self.assertGreater((red >> 16) & 255, (red >> 8) & 255)

    def test_real_icon_handle(self):
        h = tray.make_dot_icon(tray.GREEN)
        self.assertTrue(h)
        tray.u32.DestroyIcon(h)


class TrayWindowTest(unittest.TestCase):
    def test_starts_updates_and_closes(self):
        errors, quit = [], threading.Event()
        t = tray.Tray(tray.MENU["en"], tray.Settings(os.path.join(tempfile.mkdtemp(), "s.json")),
                      quit.set, lambda: None, tempfile.gettempdir(), "x", errors.append)
        t.start()
        self.assertTrue(t.hwnd)
        t.update(True, "perf-watcher\ntest")
        t._command(tray.CMD_QUIT)
        self.assertTrue(quit.is_set())
        t._command(tray.CMD_NOTICES)
        self.assertFalse(t.settings.notices)
        t.close()
        self.assertFalse(t._thread.is_alive())
        self.assertEqual([e for e in errors if "tray icon could not be added" not in str(e)], [])


if __name__ == "__main__":
    unittest.main()
