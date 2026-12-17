"""perf-watcher: tiny, invisible performance watchdog for Windows.

Watches RAM, commit charge (RAM + page file), CPU, disk activity and free disk space.
When a limit is crossed (CPU and disk only if it lasts), it shows one short click-through
overlay that never takes focus and writes an alert line naming the heaviest programs.

Standard library only (ctypes). Counters are read through PDH with English counter
names, so it works on every Windows display language.

Run hidden:   pythonw perf_watcher.py
One check:    python perf_watcher.py --once
Stop:         python perf_watcher.py --stop
Files:        %LOCALAPPDATA%\\perf-watcher\\  (status.txt, alerts.log)
"""
from __future__ import annotations

import argparse
import ctypes
import os
import re
import sys
import time
from ctypes import wintypes as wt

__version__ = "1.1.9"  # the setup (setup/build.ps1) and the release tag take it from here
GB = 1024 ** 3
HERE = os.path.dirname(os.path.abspath(__file__))
# PERF_WATCHER_NAME lets tests run a private copy next to an installed one
_NAME = "perf-watcher" + os.environ.get("PERF_WATCHER_NAME", "")
STOP_EVENT = f"Local\\{_NAME}-stop"
RUN_MUTEX = f"Local\\{_NAME}-running"
LOG_MAX_BYTES = 1_000_000
STATUS_EVERY_S = 60       # status.txt and drive space are refreshed this often
MIN_DRIVE_GB = 16.0       # smaller volumes (recovery/OEM partitions) are ignored

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
k32.CreateEventW.restype = wt.HANDLE
k32.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
k32.OpenEventW.restype = wt.HANDLE
k32.SetEvent.argtypes = [wt.HANDLE]
k32.ResetEvent.argtypes = [wt.HANDLE]
k32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
k32.CreateMutexW.restype = wt.HANDLE
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.WaitForSingleObject.restype = wt.DWORD
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.GetDiskFreeSpaceExW.argtypes = [wt.LPCWSTR, ctypes.POINTER(ctypes.c_ulonglong),
                                    ctypes.POINTER(ctypes.c_ulonglong), ctypes.POINTER(ctypes.c_ulonglong)]
k32.GetDriveTypeW.argtypes = [wt.LPCWSTR]
ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0, WAIT_TIMEOUT = 0, 0x102


def stamp(t=None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


# ---------------------------------------------------------------- texts

def _is_german() -> bool:
    try:
        return (k32.GetUserDefaultUILanguage() & 0x3FF) == 0x07
    except (AttributeError, OSError):
        return False


def pick_language(setting: str) -> str:
    """settings.json "language": "en" or "de" as set; "auto" (default) follows the Windows display language."""
    if setting in ("en", "de"):
        return setting
    return "de" if _is_german() else "en"


TEXTS = {
    "en": {
        "ram": "RAM low: {free:.1f} GB free",
        "commit": "Memory (RAM + page file) almost full: {pct:.0f} % used",
        "cpu": "CPU at {pct:.0f} % for {secs} s",
        "disk_busy": "Disk busy {pct:.0f} % for {secs} s",
        "disk_free": "Drive {drive} almost full: {free:.1f} GB free",
        "top": "Top",
        "missing": "counter not available, check skipped",
        "tray": "RAM {free:.1f}/{total:.0f} GB free, CPU {cpu}, disk {disk}",
    },
    "de": {
        "ram": "RAM knapp: {free:.1f} GB frei",
        "commit": "Speicher (RAM + Auslagerung) fast voll: {pct:.0f} % belegt",
        "cpu": "CPU seit {secs} s bei {pct:.0f} %",
        "disk_busy": "Datenträger seit {secs} s zu {pct:.0f} % ausgelastet",
        "disk_free": "Laufwerk {drive} fast voll: {free:.1f} GB frei",
        "top": "Top",
        "missing": "Zähler nicht verfügbar, Prüfung übersprungen",
        "tray": "RAM {free:.1f}/{total:.0f} GB frei, CPU {cpu}, Datenträger {disk}",
    },
}


# ---------------------------------------------------------------- measuring

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def memory():
    """(ram_free_gb, ram_total_gb, commit_used_pct)."""
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if not k32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError("GlobalMemoryStatusEx failed")
    commit_pct = 100.0 * (1 - m.ullAvailPageFile / m.ullTotalPageFile) if m.ullTotalPageFile else 0.0
    return m.ullAvailPhys / GB, m.ullTotalPhys / GB, commit_pct


def drives_free() -> dict[str, tuple[float, float]]:
    """{'C:': (free_gb, total_gb)} for local fixed disks of at least MIN_DRIVE_GB."""
    out = {}
    mask = k32.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = f"{chr(65 + i)}:\\"
        if k32.GetDriveTypeW(root) != 3:  # DRIVE_FIXED
            continue
        free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if k32.GetDiskFreeSpaceExW(root, ctypes.byref(free), ctypes.byref(total), None):
            if total.value / GB >= MIN_DRIVE_GB:
                out[root[:2]] = (free.value / GB, total.value / GB)
    return out


class _FMT_VALUE(ctypes.Structure):
    _fields_ = [("CStatus", wt.DWORD), ("doubleValue", ctypes.c_double)]


class _FMT_ITEM(ctypes.Structure):
    _fields_ = [("szName", wt.LPWSTR), ("FmtValue", _FMT_VALUE)]


PDH_FMT_DOUBLE, PDH_FMT_NOCAP100 = 0x00000200, 0x00008000
PDH_MORE_DATA = 0x800007D2

_pdh = None


def _pdh_dll():
    global _pdh
    if _pdh is None:
        p = ctypes.WinDLL("pdh")
        p.PdhOpenQueryW.argtypes = [wt.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wt.HANDLE)]
        p.PdhAddEnglishCounterW.argtypes = [wt.HANDLE, wt.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wt.HANDLE)]
        p.PdhCollectQueryData.argtypes = [wt.HANDLE]
        p.PdhGetFormattedCounterArrayW.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                                   ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
        p.PdhCloseQuery.argtypes = [wt.HANDLE]
        for f in (p.PdhOpenQueryW, p.PdhAddEnglishCounterW, p.PdhCollectQueryData,
                  p.PdhGetFormattedCounterArrayW, p.PdhCloseQuery):
            f.restype = wt.DWORD
        _pdh = p
    return _pdh


class Pdh:
    """Minimal PDH wrapper: English counter paths, wildcard instances allowed."""

    def __init__(self, paths: dict[str, str]):
        self.pdh = _pdh_dll()
        self.query = wt.HANDLE()
        if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)) != 0:
            raise OSError("PdhOpenQuery failed")
        self.counters, self.missing = {}, []
        for key, path in paths.items():
            h = wt.HANDLE()
            if self.pdh.PdhAddEnglishCounterW(self.query, path, 0, ctypes.byref(h)) == 0:
                self.counters[key] = h
            else:
                self.missing.append(key)
        self.pdh.PdhCollectQueryData(self.query)

    def collect(self):
        self.pdh.PdhCollectQueryData(self.query)

    def values(self, key) -> list[tuple[str, float]]:
        """[(instance, value)]. A list, not a dict: PDH repeats the same name for
        several processes of one program (e.g. 'chrome' many times)."""
        h = self.counters.get(key)
        if h is None:
            return []
        flags = PDH_FMT_DOUBLE | PDH_FMT_NOCAP100
        for _ in range(3):  # instances can appear between the two calls -> retry
            size, count = wt.DWORD(0), wt.DWORD(0)
            rc = self.pdh.PdhGetFormattedCounterArrayW(h, flags, ctypes.byref(size), ctypes.byref(count), None)
            if rc != PDH_MORE_DATA or size.value == 0:
                return []
            buf = (ctypes.c_byte * size.value)()
            rc = self.pdh.PdhGetFormattedCounterArrayW(h, flags, ctypes.byref(size), ctypes.byref(count), buf)
            if rc == PDH_MORE_DATA:
                continue
            if rc != 0:
                return []
            items = ctypes.cast(buf, ctypes.POINTER(_FMT_ITEM))
            return [((items[i].szName or ""), items[i].FmtValue.doubleValue)
                    for i in range(count.value) if items[i].FmtValue.CStatus in (0, 1)]
        return []

    def total(self, key) -> float | None:
        """Value of the '_Total' instance, None if the counter is missing."""
        for name, v in self.values(key):
            if name == "_Total":
                return v
        return None

    def close(self):
        self.pdh.PdhCloseQuery(self.query)


SYSTEM_COUNTERS = {
    "cpu": r"\Processor(_Total)\% Processor Time",
    "disk_idle": r"\PhysicalDisk(*)\% Idle Time",
    "gpu": r"\GPU Engine(*)\Utilization Percentage",
}


def busiest_disk(idle: list[tuple[str, float]]) -> float | None:
    """Busy % of the busiest single disk (the _Total average hides one full disk)."""
    per_disk = [v for name, v in idle if name != "_Total"]
    if not per_disk:
        return None
    return max(0.0, min(100.0, 100.0 - min(per_disk)))


def gpu_percent(engines: list[tuple[str, float]]) -> float | None:
    """Busiest GPU engine type (3D, Copy, VideoDecode ...), summed over processes."""
    if not engines:
        return None
    per_type: dict[str, float] = {}
    for name, val in engines:
        m = re.search(r"engtype_(\w+)", name)
        t = m.group(1) if m else "?"
        per_type[t] = per_type.get(t, 0.0) + val
    return min(100.0, max(per_type.values()))


def merge_instances(values: list[tuple[str, float]]) -> dict[str, float]:
    """Sum all processes of one program ('chrome' repeated or 'chrome#1', ...)."""
    out: dict[str, float] = {}
    for name, v in values:
        if name in ("_Total", "Idle"):
            continue
        base = re.sub(r"#\d+$", "", name)
        out[base] = out.get(base, 0.0) + v
    return out


TOP_COUNTERS = {  # kind -> (counter, is rate counter, unit)
    "cpu": (r"\Process(*)\% Processor Time", True, "%"),
    "io": (r"\Process(*)\IO Data Bytes/sec", True, "MB/s"),
    "ram": (r"\Process(*)\Working Set - Private", False, "MB"),
    "commit": (r"\Process(*)\Private Bytes", False, "MB"),
}


def top_processes(kind: str, n: int = 5) -> list[tuple[str, float]]:
    """Heaviest programs for one kind (see TOP_COUNTERS)."""
    path, rate, _ = TOP_COUNTERS[kind]
    p = Pdh({"x": path})
    try:
        if rate:  # rate counters need two readings
            time.sleep(1.0)
            p.collect()
        vals = merge_instances(p.values("x"))
    finally:
        p.close()
    if kind == "cpu":
        cores = os.cpu_count() or 1
        vals = {k: v / cores for k, v in vals.items()}
    else:
        vals = {k: v / (1024 * 1024) for k, v in vals.items()}
    return sorted(vals.items(), key=lambda kv: -kv[1])[:n]


# ---------------------------------------------------------------- deciding

class Sample:
    __slots__ = ("t", "ram_free_gb", "ram_total_gb", "commit_pct", "cpu_pct",
                 "disk_busy_pct", "gpu_pct", "drives")

    def __init__(self, t, ram_free_gb, ram_total_gb, commit_pct, cpu_pct=None,
                 disk_busy_pct=None, gpu_pct=None, drives=None):
        self.t, self.ram_free_gb, self.ram_total_gb = t, ram_free_gb, ram_total_gb
        self.commit_pct, self.cpu_pct, self.disk_busy_pct = commit_pct, cpu_pct, disk_busy_pct
        self.gpu_pct = gpu_pct
        self.drives = drives  # None = not checked this round; else {'C:': (free_gb, total_gb)}


class Limits:
    def __init__(self, ram_free_gb=None, commit_pct=90.0, cpu_pct=90.0, disk_busy_pct=95.0,
                 sustain_s=60, drive_free_gb=5.0, drive_free_pct=5.0, cooldown_s=600, max_gap_s=30):
        self.ram_free_gb = ram_free_gb      # None -> 10 % of installed RAM, at least 1 GB
        self.commit_pct, self.cpu_pct, self.disk_busy_pct = commit_pct, cpu_pct, disk_busy_pct
        self.sustain_s = sustain_s          # CPU and disk must stay high this long
        self.drive_free_gb, self.drive_free_pct = drive_free_gb, drive_free_pct
        self.cooldown_s = cooldown_s        # same alert at most this often
        self.max_gap_s = max_gap_s          # longer gap (sleep/standby) restarts the sustain timers


class Detector:
    """Turns samples into alerts: sustained checks for CPU/disk, cooldown per alert,
    drive space only when a drive goes from ok to low."""

    def __init__(self, limits: Limits):
        self.lim = limits
        self.high_since: dict[str, float] = {}
        self.last_alert: dict[str, float] = {}
        self.drive_low: set[str] = set()
        self.last_t: float | None = None

    def _sustained(self, key, high, t):
        if not high:
            self.high_since.pop(key, None)
            return None
        start = self.high_since.setdefault(key, t)
        return int(t - start) if t - start >= self.lim.sustain_s else None

    def _fire(self, key, t):
        if t - self.last_alert.get(key, -1e18) < self.lim.cooldown_s:
            return False
        self.last_alert[key] = t
        return True

    def check(self, s: Sample) -> list[tuple[str, dict]]:
        lim, out = self.lim, []
        if self.last_t is not None and s.t - self.last_t > lim.max_gap_s:
            self.high_since.clear()  # PC was asleep: do not report 'CPU high for 8 hours'
        self.last_t = s.t
        ram_lim = lim.ram_free_gb if lim.ram_free_gb is not None else max(1.0, 0.10 * s.ram_total_gb)
        if self._sustained("ram", s.ram_free_gb < ram_lim, s.t) is not None and self._fire("ram", s.t):
            out.append(("ram", {"free": s.ram_free_gb}))
        if self._sustained("commit", s.commit_pct >= lim.commit_pct, s.t) is not None and self._fire("commit", s.t):
            out.append(("commit", {"pct": s.commit_pct}))
        if s.cpu_pct is not None:
            secs = self._sustained("cpu", s.cpu_pct >= lim.cpu_pct, s.t)
            if secs is not None and self._fire("cpu", s.t):
                out.append(("cpu", {"pct": s.cpu_pct, "secs": secs}))
        else:
            self.high_since.pop("cpu", None)
        if s.disk_busy_pct is not None:
            secs = self._sustained("disk_busy", s.disk_busy_pct >= lim.disk_busy_pct, s.t)
            if secs is not None and self._fire("disk_busy", s.t):
                out.append(("disk_busy", {"pct": s.disk_busy_pct, "secs": secs}))
        else:
            self.high_since.pop("disk_busy", None)
        if s.drives is not None:
            for drive, (free, total) in s.drives.items():
                low = free < lim.drive_free_gb or (total > 0 and 100.0 * free / total < lim.drive_free_pct)
                # report when a drive becomes low; the cooldown stops a drive that
                # hovers around the limit from alerting every minute
                if low and drive not in self.drive_low:
                    if self._fire("disk_free:" + drive, s.t):
                        out.append(("disk_free", {"drive": drive, "free": free}))
                        self.drive_low.add(drive)
                elif not low:
                    self.drive_low.discard(drive)
        return out


# ---------------------------------------------------------------- files

def data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "perf-watcher")
    os.makedirs(d, exist_ok=True)
    return d


class Log:
    """alerts.log with rotation at ~1 MB and repeated errors held back for an hour.
    Never raises: a full disk must not kill the watcher."""

    def __init__(self, path):
        self.path = path
        self.last_error: dict[str, float] = {}

    def write(self, line: str):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX_BYTES:
                os.replace(self.path, self.path + ".old")
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"{stamp()} {line}\n")
        except OSError:
            pass

    def error(self, e: BaseException):
        key = repr(e)
        now = time.time()
        if now - self.last_error.get(key, -1e18) >= 3600:
            self.last_error[key] = now
            self.write(f"ERROR {key}")


def write_status(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass


def status_line(s: Sample) -> str:
    def f(v):
        return "-" if v is None else f"{v:.0f}%"
    drives = " ".join(f"{d}={fr:.0f}GB" for d, (fr, _) in (s.drives or {}).items())
    return (f"{stamp(s.t)} ram_free={s.ram_free_gb:.1f}/{s.ram_total_gb:.1f}GB "
            f"commit={s.commit_pct:.0f}% cpu={f(s.cpu_pct)} disk_busy={f(s.disk_busy_pct)} "
            f"gpu={f(s.gpu_pct)} {drives}").rstrip()


TRAY_RED_S = 300  # the tray icon stays red this long after an alert


def tray_tip(s: Sample, texts: dict) -> str:
    """Short text for the tray tooltip / status (max 127 chars)."""
    cpu = "-" if s.cpu_pct is None else f"{s.cpu_pct:.0f} %"
    disk = "-" if s.disk_busy_pct is None else f"{s.disk_busy_pct:.0f} %"
    return texts["tray"].format(free=s.ram_free_gb, total=s.ram_total_gb, cpu=cpu, disk=disk)


# ---------------------------------------------------------------- running

def take_sample(pdh: Pdh, with_drives: bool) -> Sample:
    pdh.collect()
    free, total, commit = memory()
    return Sample(time.time(), free, total, commit, pdh.total("cpu"),
                  busiest_disk(pdh.values("disk_idle")), gpu_percent(pdh.values("gpu")),
                  drives_free() if with_drives else None)


TOP_FOR_ALERT = {"cpu": "cpu", "ram": "ram", "commit": "commit"}


def describe_top(kind: str, texts: dict) -> str:
    what = TOP_FOR_ALERT.get(kind)
    if what is None:
        return ""
    try:
        rows = top_processes(what)
    except Exception as e:  # report, never die
        return f"{texts['top']}: ? ({e!r})"
    unit = TOP_COUNTERS[what][2]
    return f"{texts['top']}: " + ", ".join(f"{n} {v:.0f} {unit}" for n, v in rows)


def presentation_active():
    """Windows notification state: avoid automatic notices during fullscreen/presentations."""
    state = wt.DWORD()
    try:
        return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value in (2, 3, 4, 6, 7)
    except (AttributeError, OSError):
        return False


def show_overlay(title: str, body: str, seconds: float = 6.0):
    """Start overlay.py hidden (pythonw). The overlay cannot take focus."""
    import subprocess
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(exe):
        exe = sys.executable
    subprocess.Popen([exe, os.path.join(HERE, "overlay.py"), title, body, str(seconds)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=0x08000000)


def handle_alerts(alerts, texts, host, log, overlay=True):
    """One overlay for all alerts of a round (first alert = title), then the log."""
    lines, tops = [], []
    for kind, vals in alerts:
        msg = texts[kind].format(**vals)
        top = describe_top(kind, texts)
        lines.append(msg)
        tops.append(top)
        log.write(f"{msg} | {top}" if top else msg)
    if overlay and lines:
        body = "\n".join(lines[1:] + [t for t in tops if t][:1])
        try:
            show_overlay(f"{host}: {lines[0]}", body)
        except Exception as e:
            log.error(e)


class DeferredAlerts:
    """Keep a bounded, timestamped summary while Windows suppresses notices."""
    def __init__(self):
        self.items = []
        self.extra = 0
        self.current = []

    def update(self, alerts, enabled, suppressed, texts, now):
        if not enabled:
            self.clear()
            return None
        if enabled and suppressed:
            for kind, values in alerts:
                message = f"{stamp(now)}: {texts[kind].format(**values)}"
                if len(self.items) < 3:
                    self.items.append(message)
                else:
                    self.extra += 1
        if not enabled or suppressed or not self.items:
            return None
        de = texts is TEXTS['de']
        header = 'Während der Unterdrückung protokolliert:' if de else 'Recorded while notifications were suppressed:'
        for kind, values in alerts:
            if len(self.current) < 3:
                self.current.append(f"{stamp(now)}: {texts[kind].format(**values)}")
            else:
                self.extra += 1
        more = (f'\n{self.extra} weitere im Protokoll.' if de else f'\n{self.extra} more in the log.') if self.extra else ''
        current = (('Aktuell:' if de else 'Current:') + '\n' + '\n'.join(self.current) + '\n') if self.current else ''
        return current + header + '\n' + '\n'.join(self.items) + more

    def clear(self):
        self.items.clear()
        self.current.clear()
        self.extra = 0


def signal_stop() -> bool:
    """Ask a running watcher to exit now. True if one was running."""
    h = k32.OpenEventW(EVENT_MODIFY_STATE, False, STOP_EVENT)
    if not h:
        return False
    k32.SetEvent(h)
    k32.CloseHandle(h)
    return True


def run(args):
    d = data_dir()
    status_path = os.path.join(d, "status.txt")
    log = Log(os.path.join(d, "alerts.log"))
    if HERE not in sys.path:  # an isolated Python (the setup's embeddable one, -I) does not add the script's folder
        sys.path.insert(0, HERE)
    import tray as tray_mod  # (settings + tray code; creates no window unless the tray starts)
    settings = tray_mod.Settings(os.path.join(d, "settings.json"))
    lang = pick_language(settings.language)
    texts = TEXTS[lang]
    host = os.environ.get("COMPUTERNAME", "PC")

    mutex = None
    if not args.once:
        mutex = k32.CreateMutexW(None, False, RUN_MUTEX)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            return 0  # already running
    stop = k32.CreateEventW(None, True, False, STOP_EVENT)
    if stop and not args.once:
        # (--once never owns the mutex and must not swallow a stop meant for a running copy)
        # an earlier stop request can keep the event alive and set (someone still holds
        # a handle); this copy owns the mutex now, so start with a clear signal
        k32.ResetEvent(stop)

    limits = Limits(ram_free_gb=args.ram_free_gb, cpu_pct=args.cpu, disk_busy_pct=args.disk_busy,
                    sustain_s=0 if args.once else args.sustain, cooldown_s=args.cooldown,
                    max_gap_s=max(30, 3 * args.interval))
    det = Detector(limits)
    counters = dict(SYSTEM_COUNTERS)
    if not args.gpu:  # GPU is info only and the counter with the most instances: opt-in
        counters.pop("gpu")
    try:
        pdh = Pdh(counters)
    except Exception as e:  # under pythonw nobody would see this otherwise
        log.write(f"ERROR start failed: {e!r}")
        raise
    for key in pdh.missing:
        log.write(f"{key}: {texts['missing']}")

    tray = None
    last = {"line": "", "alert": "", "alert_t": 0.0}
    if not args.once and not args.no_tray:
        try:

            def on_status():
                body = last["line"] + (f"\n{last['alert']}" if last["alert"] else "")
                show_overlay(f"{host}: perf-watcher", body or "…")

            def on_quit():
                if stop:
                    k32.SetEvent(stop)

            extra = getattr(args, 'startup_args', [])
            tray = tray_mod.Tray(tray_mod.MENU[lang], settings, on_quit, on_status, d,
                                 tray_mod.autostart_command(os.path.abspath(__file__), extra), log.error)
            tray.start()
        except Exception as e:  # no tray (e.g. no Explorer): watch on without it
            log.error(e)
            tray = None
    time.sleep(1.0)  # rate counters need two readings

    last_status = 0.0
    deferred = DeferredAlerts()
    try:
        while True:
            try:
                now = time.time()
                slow_round = args.once or now - last_status >= STATUS_EVERY_S
                s = take_sample(pdh, with_drives=slow_round)
                alerts = det.check(s)
                enabled = not args.no_overlay and (settings is None or settings.notices)
                suppressed = presentation_active() if enabled else False
                notices = enabled and not suppressed
                summary = deferred.update(alerts, enabled, suppressed, texts, now)
                if alerts:  # alert first: it must work even when the disk is full
                    handle_alerts(alerts, texts, host, log, overlay=notices and not summary)
                    last["alert"] = f"{stamp(now)[11:16]} " + texts[alerts[0][0]].format(**alerts[0][1])
                    last["alert_t"] = now
                if summary:
                    try:
                        show_overlay(f"{host}: perf-watcher", summary, 15.0)
                        deferred.clear()
                    except Exception as e:
                        log.error(e)
                if slow_round or alerts:
                    write_status(status_path, status_line(s))
                    last_status = now
                if tray:
                    last["line"] = tray_tip(s, texts)
                    tray.update(now - last["alert_t"] < TRAY_RED_S, f"perf-watcher\n{last['line']}")
            except Exception as e:  # never die silently: log and go on
                log.error(e)
            if args.once:
                break
            if not stop:  # no event (should not happen): plain sleep, never a busy loop
                time.sleep(args.interval)
                continue
            r = k32.WaitForSingleObject(stop, args.interval * 1000)
            if r == WAIT_OBJECT_0:
                break
            if r != WAIT_TIMEOUT:  # WAIT_FAILED: avoid spinning
                time.sleep(args.interval)
    finally:
        if tray:
            tray.close()
        pdh.close()
        if stop:
            k32.CloseHandle(stop)
        if mutex:
            k32.CloseHandle(mutex)
    return 0


def _interval(v):
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def parse(argv=None):
    p = argparse.ArgumentParser(description="Invisible Windows performance watchdog.")
    p.add_argument("--version", action="version", version=f"perf-watcher {__version__}")
    p.add_argument("--interval", type=_interval, default=10, help="seconds between checks (10)")
    p.add_argument("--ram-free-gb", type=float, default=None,
                   help="alert below this much free RAM (default 10%% of installed, min 1 GB)")
    p.add_argument("--cpu", type=float, default=90.0, help="CPU alert in %% (90)")
    p.add_argument("--disk-busy", type=float, default=95.0, help="disk activity alert in %% (95)")
    p.add_argument("--sustain", type=int, default=60, help="CPU/disk must stay high this many s (60)")
    p.add_argument("--cooldown", type=int, default=600, help="repeat the same alert after s (600)")
    p.add_argument("--no-overlay", action="store_true", help="log only, no on-screen overlay")
    p.add_argument("--no-tray", action="store_true", help="no icon in the notification area")
    p.add_argument("--gpu", action="store_true", help="also log GPU load in status.txt")
    p.add_argument("--once", action="store_true", help="one check, then exit (no sustain)")
    p.add_argument("--stop", action="store_true", help="stop a running watcher and exit")
    p.add_argument("--where", action="store_true", help="print the data folder and exit")
    return p.parse_args(argv)


def main(argv=None):
    startup_args = list(sys.argv[1:] if argv is None else argv)
    args = parse(startup_args)
    args.startup_args = startup_args
    if args.stop:
        print("stopped" if signal_stop() else "not running")
        return 0
    if args.where:
        print(data_dir())
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
