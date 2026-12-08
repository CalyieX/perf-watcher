"""Tray dot for perf-watcher: a small coloured dot in the notification area.

Right-click (or left-click): Status | Options > (Show notices, Start with Windows, Open log folder) | Quit.
Green = all fine, red = an alert in the last few minutes. Pure ctypes (Shell_NotifyIconW), runs in its own
thread with its own message loop, so the watcher's main loop stays as it was. Costs no CPU while idle.

Technique as in infi.systray (BSD-3, github.com/Infinidat/infi.systray): hidden window + Shell_NotifyIconW,
popup menu via TrackPopupMenu, icon re-added on the 'TaskbarCreated' message after an Explorer restart.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import winreg
from ctypes import wintypes as wt

u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32", use_last_error=True)
s32 = ctypes.WinDLL("shell32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_USER = 0x0002, 0x0010, 0x0111, 0x0400
WM_APP_TRAY = WM_USER + 20
WM_APP_REFRESH = WM_USER + 21
WM_LBUTTONUP, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0205, 0x007B
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
MF_STRING, MF_SEPARATOR, MF_POPUP, MF_CHECKED = 0x0, 0x800, 0x10, 0x8
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
CMD_STATUS, CMD_NOTICES, CMD_AUTOSTART, CMD_FOLDER, CMD_QUIT = 1, 2, 3, 4, 5

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("xHotspot", wt.DWORD), ("yHotspot", wt.DWORD),
                ("hbmMask", wt.HBITMAP), ("hbmColor", wt.HBITMAP)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("message", wt.UINT), ("wParam", wt.WPARAM), ("lParam", wt.LPARAM),
                ("time", wt.DWORD), ("pt", POINT)]


u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = LRESULT
u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
u32.RegisterClassW.restype = wt.ATOM
u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
u32.CreateWindowExW.restype = wt.HWND
u32.DestroyWindow.argtypes = [wt.HWND]
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT]
u32.GetMessageW.restype = wt.BOOL
u32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
u32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
u32.DispatchMessageW.restype = LRESULT
u32.PostQuitMessage.argtypes = [ctypes.c_int]
u32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
u32.RegisterWindowMessageW.restype = wt.UINT
u32.CreatePopupMenu.restype = wt.HMENU
u32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
u32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.LPVOID]
u32.TrackPopupMenu.restype = wt.BOOL
u32.DestroyMenu.argtypes = [wt.HMENU]
u32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
u32.SetForegroundWindow.argtypes = [wt.HWND]
u32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
u32.CreateIconIndirect.restype = wt.HICON
u32.DestroyIcon.argtypes = [wt.HICON]
g32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFOHEADER), wt.UINT,
                                 ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
g32.CreateDIBSection.restype = wt.HBITMAP
g32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wt.UINT, wt.UINT, wt.LPVOID]
g32.CreateBitmap.restype = wt.HBITMAP
g32.DeleteObject.argtypes = [wt.HANDLE]
s32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
s32.Shell_NotifyIconW.restype = wt.BOOL
s32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
s32.ShellExecuteW.restype = wt.HINSTANCE
k32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
k32.GetModuleHandleW.restype = wt.HMODULE

GREEN, RED = (46, 160, 67), (218, 54, 51)

MENU = {
    "en": {"status": "Status", "options": "Options", "notices": "Show notices",
           "autostart": "Start with Windows", "folder": "Open log folder", "quit": "Quit"},
    "de": {"status": "Status", "options": "Optionen", "notices": "Einblendungen anzeigen",
           "autostart": "Mit Windows starten", "folder": "Log-Ordner öffnen", "quit": "Beenden"},
}


# ---------------------------------------------------------------- settings and autostart (testable without a window)

LANGUAGES = ("auto", "en", "de")


class Settings:
    """settings.json in the data folder: the one place for options (tray toggles and the language).

    language: "auto" (German on German Windows, else English), "en" or "de"; read at start."""

    def __init__(self, path):
        self.path = path
        self.notices = True
        self.language = "auto"
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.notices = bool(data.get("notices", True))
            if data.get("language") in LANGUAGES:
                self.language = data["language"]
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"notices": self.notices, "language": self.language}, f)
        except OSError:
            pass


def run_value_name():
    return "perf-watcher" + os.environ.get("PERF_WATCHER_NAME", "")


def startup_dir():
    """The user's Startup folder. A shortcut there shows as "perf-watcher" in Task Manager's startup list;
    a Run value pointing at pythonw.exe shows only as "Python" (the exe's file description)."""
    return os.environ.get("PERF_WATCHER_STARTUP_DIR") or os.path.join(
        os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def shortcut_path():
    return os.path.join(startup_dir(), run_value_name() + ".lnk")


def autostart_command(script, extra_args):
    """(exe, arguments) for the shortcut, the same install.ps1 creates: pythonw "script" "arg" ..."""
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(exe):
        exe = sys.executable
    return exe, " ".join([f'"{script}"'] + [f'"{a}"' for a in extra_args])


def _remove_run_value():
    """Older versions started from the Run key; never keep both (it would start twice)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, run_value_name())
    except OSError:
        pass


def autostart_get():
    if os.path.exists(shortcut_path()):
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, run_value_name())
            return True
    except OSError:
        return False


class _GUID(ctypes.Structure):
    _fields_ = [("d1", wt.DWORD), ("d2", wt.WORD), ("d3", wt.WORD), ("d4", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        h = text.replace("-", "")
        super().__init__(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16),
                         (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:])))


CLSID_ShellLink = "00021401-0000-0000-C000-000000000046"
IID_IShellLinkW = "000214F9-0000-0000-C000-000000000046"
IID_IPersistFile = "0000010b-0000-0000-C000-000000000046"
_ole32 = ctypes.WinDLL("ole32")
_ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wt.DWORD]
_ole32.CoInitializeEx.restype = ctypes.c_long
_ole32.CoUninitialize.argtypes = []
_ole32.CoUninitialize.restype = None
_ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_GUID),
                                    ctypes.POINTER(ctypes.c_void_p)]
_ole32.CoCreateInstance.restype = ctypes.c_long


def _check(hr):
    if hr < 0:
        raise OSError(f"COM error 0x{hr & 0xFFFFFFFF:08X}")
    return hr


def _com(ptr, index, *types):
    """Method number `index` of the COM object `ptr` (from its vtable), callable with the remaining arguments."""
    vtbl = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(vtbl[index])
    return lambda *args: _check(fn(ptr, *args))


class _ShellLink:
    """IShellLinkW + IPersistFile through ctypes: Unicode all the way, so every user and folder name works (the old
    PowerShell/WScript.Shell way failed for names outside the ANSI code page and for a typographic apostrophe)."""
    # vtable slots (shobjidl_core.h, objidl.h)
    GET_PATH, SET_DESC, SET_WORKDIR, GET_ARGS, SET_ARGS, SET_ICON, SET_PATH = 3, 7, 9, 10, 11, 17, 20
    PF_LOAD, PF_SAVE = 5, 6

    def __enter__(self):
        self.co = _ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED; S_FALSE / RPC_E_CHANGED_MODE are fine
        self.link, self.file = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            _check(_ole32.CoCreateInstance(ctypes.byref(_GUID(CLSID_ShellLink)), None, 1,  # CLSCTX_INPROC_SERVER
                                           ctypes.byref(_GUID(IID_IShellLinkW)), ctypes.byref(self.link)))
            _com(self.link, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
                ctypes.byref(_GUID(IID_IPersistFile)), ctypes.byref(self.file))
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        for p in (self.file, self.link):
            if p.value:
                _com(p, 2)()  # Release
                p.value = None
        if self.co >= 0:
            _ole32.CoUninitialize()
            self.co = -1

    def save(self, path, exe, args, workdir, icon=None, description="perf-watcher"):
        _com(self.link, self.SET_PATH, wt.LPCWSTR)(exe)
        _com(self.link, self.SET_ARGS, wt.LPCWSTR)(args)
        _com(self.link, self.SET_WORKDIR, wt.LPCWSTR)(workdir)
        _com(self.link, self.SET_DESC, wt.LPCWSTR)(description)
        if icon:
            _com(self.link, self.SET_ICON, wt.LPCWSTR, ctypes.c_int)(icon, 0)
        _com(self.file, self.PF_SAVE, wt.LPCWSTR, wt.BOOL)(path, True)

    def load(self, path):
        """(target, arguments) of an existing shortcut."""
        _com(self.file, self.PF_LOAD, wt.LPCWSTR, wt.DWORD)(path, 0)
        buf = ctypes.create_unicode_buffer(32768)
        _com(self.link, self.GET_PATH, wt.LPWSTR, ctypes.c_int, ctypes.c_void_p, wt.DWORD)(buf, len(buf), None, 4)  # SLGP_RAWPATH
        target = buf.value
        _com(self.link, self.GET_ARGS, wt.LPWSTR, ctypes.c_int)(buf, len(buf))
        return target, buf.value


def read_shortcut(path):
    """(target, arguments) of a shortcut file."""
    with _ShellLink() as sl:
        return sl.load(path)


def autostart_set(on, command):
    """On: create the Startup shortcut (the same one the setup and install.ps1 make, with the setup's icon when it
    is there). Off: remove it. Either way an old Run value goes, so it never starts twice."""
    _remove_run_value()
    path = shortcut_path()
    if not on:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return
    exe, args = command
    os.makedirs(os.path.dirname(path), exist_ok=True)
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "perf-watcher.ico")
    with _ShellLink() as sl:
        sl.save(path, exe, args, os.path.dirname(exe), icon if os.path.exists(icon) else None)
    if not os.path.exists(path):
        raise OSError(f"shortcut not created: {path}")


NOTIFY_SETTINGS = r"Control Panel\NotifyIconSettings"


def promote_tray_icon(exe=None, root_key=None):
    """Windows 11 puts a new tray icon into the overflow (^), so after the setup the user would see nothing at all.
    Show ours on the taskbar once, only where Windows has no choice stored yet (IsPromoted missing): a user who moved
    it back keeps that. True if an entry was promoted. Best effort, never raises. (install.ps1 does the same.)"""
    exe = os.path.normcase(exe or sys.executable)
    done = False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, root_key or NOTIFY_SETTINGS) as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i), 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                        values = dict(winreg.EnumValue(k, j)[:2] for j in range(winreg.QueryInfoKey(k)[1]))
                        if (os.path.normcase(str(values.get("ExecutablePath", ""))) == exe
                                and str(values.get("InitialTooltip", "")).startswith("perf-watcher")
                                and "IsPromoted" not in values):
                            winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
                            done = True
                except OSError:
                    continue
    except OSError:
        pass
    return done


# ---------------------------------------------------------------- the dot

PULSE = [(0.10, 0.55), (0.34, 0.55), (0.44, 0.30), (0.56, 0.78), (0.66, 0.48), (0.90, 0.48)]  # heartbeat line


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def icon_pixels(rgb, size):
    """ARGB (premultiplied) pixels of the icon: a round badge in the state colour with a slight top light,
    a thin dark rim and a white heartbeat line. 4x4 supersampling, so it is smooth at every size."""
    out = []
    n = 4
    rim, line_w = 0.06, max(0.075, 1.3 / size)
    for y in range(size):
        for x in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(n):
                for sx in range(n):
                    u, v = (x + (sx + 0.5) / n) / size, (y + (sy + 0.5) / n) / size
                    d = ((u - 0.5) ** 2 + (v - 0.5) ** 2) ** 0.5
                    if d > 0.48:
                        continue
                    light = 1.0 + 0.35 * max(0.0, 0.5 - v)          # lighter at the top
                    r, g, b = (min(255.0, c * light) for c in rgb)
                    if d > 0.48 - rim:                               # dark rim
                        r, g, b = r * 0.55, g * 0.55, b * 0.55
                    if min(_seg_dist(u, v, *PULSE[i], *PULSE[i + 1]) for i in range(len(PULSE) - 1)) < line_w / 2:
                        r = g = b = 255.0                            # the pulse line
                    acc[0] += 1
                    acc[1] += r
                    acc[2] += g
                    acc[3] += b
            cov = acc[0] / (n * n)
            if cov == 0:
                out.append(0)
                continue
            R, G, B = (int(c / acc[0]) for c in acc[1:])             # straight (not premultiplied) alpha, as icons expect
            out.append((int(cov * 255) << 24) | (R << 16) | (G << 8) | B)
    return out


def make_dot_icon(rgb, size=None):
    """The tray icon as a 32-bit icon with alpha, drawn for the system's small-icon size (sharp on high DPI)."""
    if not size:  # SM_CXSMICON at the real screen scale (the tray thread is per-monitor DPI aware, see Tray._loop)
        try:
            size = u32.GetSystemMetricsForDpi(49, u32.GetDpiForSystem())
        except (AttributeError, OSError):
            size = u32.GetSystemMetrics(49)
        size = max(16, min(64, size or 16))
    bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    color = g32.CreateDIBSection(None, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    if not color or not bits.value:
        return None
    buf = (ctypes.c_uint32 * (size * size)).from_address(bits.value)
    for i, p in enumerate(icon_pixels(rgb, size)):
        buf[i] = p
    zeros = ctypes.create_string_buffer(((size + 15) // 16) * 2 * size)  # (a defined, empty AND mask)
    mask = g32.CreateBitmap(size, size, 1, 1, zeros)
    info = ICONINFO(True, 0, 0, mask, color)
    icon = u32.CreateIconIndirect(ctypes.byref(info))
    g32.DeleteObject(mask)
    g32.DeleteObject(color)
    return icon


class Tray:
    """Runs in its own thread. on_quit / on_status are called from that thread."""

    def __init__(self, texts, settings, on_quit, on_status, folder, autostart_cmd, log_error):
        self.t = texts
        self.settings = settings
        self.on_quit = on_quit
        self.on_status = on_status
        self.folder = folder
        self.autostart_cmd = autostart_cmd
        self.log_error = log_error
        self.hwnd = None
        self.alert = False
        self.tip = "perf-watcher"
        self.icons = {}
        self._proc = WNDPROC(self._wndproc)  # keep a reference: ctypes callbacks die with it
        self._thread = threading.Thread(target=self._loop, name="perf-watcher-tray", daemon=True)
        self._ready = threading.Event()
        self.taskbar_created = u32.RegisterWindowMessageW("TaskbarCreated")

    # called from the watcher thread
    def start(self):
        self._thread.start()
        self._ready.wait(5)

    def update(self, alert, tip):
        self.alert, self.tip = bool(alert), (tip or "perf-watcher")[:127]
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_APP_REFRESH, 0, 0)

    def close(self):
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        self._thread.join(3)

    # tray thread
    def _nid(self, flags):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID, nid.uFlags = self.hwnd, 1, flags
        nid.uCallbackMessage = WM_APP_TRAY
        nid.hIcon = self.icons["red" if self.alert else "green"]
        nid.szTip = self.tip
        return nid

    def _add(self):
        if not s32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP))):
            self.log_error(RuntimeError("tray icon could not be added"))
        elif not getattr(self, "_promoting", False):
            self._promoting = True
            threading.Thread(target=self._promote, name="perf-watcher-promote", daemon=True).start()

    @staticmethod
    def _promote():
        """Windows writes the icon's NotifyIconSettings entry a moment after it is added: look for it for a minute."""
        for _ in range(30):
            if promote_tray_icon():
                return
            k32.Sleep(2000)

    def _loop(self):
        try:
            try:  # only this thread: the real DPI, so the icon is drawn sharp at 125/150 % scaling
                u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
            except (AttributeError, OSError):
                pass
            hinst = k32.GetModuleHandleW(None)
            cls = WNDCLASSW()
            cls.lpfnWndProc = self._proc
            cls.hInstance = hinst
            cls.lpszClassName = "PerfWatcherTray" + os.environ.get("PERF_WATCHER_NAME", "")
            u32.RegisterClassW(ctypes.byref(cls))
            self.hwnd = u32.CreateWindowExW(0, cls.lpszClassName, "perf-watcher", 0, 0, 0, 0, 0,
                                            None, None, hinst, None)
            self.icons = {"green": make_dot_icon(GREEN), "red": make_dot_icon(RED)}
            self._add()
        except Exception as e:
            self.log_error(e)
            self._ready.set()
            return
        self._ready.set()
        msg = MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))
        for icon in self.icons.values():
            if icon:
                u32.DestroyIcon(icon)

    def _menu(self):
        t = self.t
        sub = u32.CreatePopupMenu()
        u32.AppendMenuW(sub, MF_STRING | (MF_CHECKED if self.settings.notices else 0), CMD_NOTICES, t["notices"])
        u32.AppendMenuW(sub, MF_STRING | (MF_CHECKED if autostart_get() else 0), CMD_AUTOSTART, t["autostart"])
        u32.AppendMenuW(sub, MF_STRING, CMD_FOLDER, t["folder"])
        menu = u32.CreatePopupMenu()
        u32.AppendMenuW(menu, MF_STRING, CMD_STATUS, t["status"])
        u32.AppendMenuW(menu, MF_POPUP, sub, t["options"])
        u32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        u32.AppendMenuW(menu, MF_STRING, CMD_QUIT, t["quit"])
        pt = POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(self.hwnd)  # (required, or the menu does not close on a click outside)
        cmd = u32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, self.hwnd, None)
        u32.PostMessageW(self.hwnd, 0, 0, 0)
        u32.DestroyMenu(menu)  # (destroys the submenu too)
        self._command(cmd)

    def _command(self, cmd):
        try:
            if cmd == CMD_STATUS:
                self.on_status()
            elif cmd == CMD_NOTICES:
                self.settings.notices = not self.settings.notices
                self.settings.save()
            elif cmd == CMD_AUTOSTART:
                autostart_set(not autostart_get(), self.autostart_cmd)
            elif cmd == CMD_FOLDER:
                s32.ShellExecuteW(None, "open", self.folder, None, None, 1)
            elif cmd == CMD_QUIT:
                self.on_quit()
        except Exception as e:
            self.log_error(e)

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_APP_TRAY and (lp & 0xFFFF) in (WM_RBUTTONUP, WM_LBUTTONUP, WM_CONTEXTMENU):
                self._menu()
                return 0
            if msg == WM_APP_REFRESH:
                s32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid(NIF_ICON | NIF_TIP)))
                return 0
            if msg == self.taskbar_created:  # Explorer restarted: the icon is gone, add it again
                self._add()
                return 0
            if msg == WM_CLOSE:
                s32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid(0)))
                u32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
        except Exception as e:
            self.log_error(e)
        return u32.DefWindowProcW(hwnd, msg, wp, lp)
