"""Tests for the tray dot: settings, autostart toggle, icon, and the tray window starting and closing."""
import os
import sys
import tempfile
import threading
import time
import unittest
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["PERF_WATCHER_NAME"] = "-test-" + uuid.uuid4().hex[:8]  # never touch the real Run value
import tray  # noqa: E402


class SettingsTest(unittest.TestCase):
    def test_default_on_and_round_trip(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        s = tray.Settings(p)
        self.assertTrue(s.notices)
        s.notices = False
        s.save()
        self.assertFalse(tray.Settings(p).notices)

    def test_broken_file_falls_back_to_default(self):
        p = os.path.join(tempfile.mkdtemp(), "settings.json")
        with open(p, "w") as f:
            f.write("{kaputt")
        self.assertTrue(tray.Settings(p).notices)


class AutostartTest(unittest.TestCase):
    def tearDown(self):
        if "-test-" in tray.run_value_name():  # (never remove the real "perf-watcher" value)
            tray.autostart_set(False, "")

    def test_toggle_writes_and_removes_only_our_value(self):
        self.assertIn("-test-", tray.run_value_name())
        self.assertFalse(tray.autostart_get())
        cmd = tray.autostart_command(os.path.join(ROOT, "perf_watcher.py"), ["--cpu", "95"])
        self.assertIn('"--cpu" "95"', cmd)
        tray.autostart_set(True, cmd)
        self.assertTrue(tray.autostart_get())
        tray.autostart_set(False, cmd)
        self.assertFalse(tray.autostart_get())
        tray.autostart_set(False, cmd)  # removing twice is fine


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
