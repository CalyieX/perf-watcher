# perf-watcher

**Find out why your PC is stuttering.**
Run *Diagnose PC now* for a one-off report, or let perf-watcher sit invisibly in the background: when RAM, CPU or a disk runs out, it shows a short click-through notice. While a full-screen game is running it stays quiet and shows you afterwards what happened.

[![Download](https://img.shields.io/github/v/release/CalyieX/perf-watcher?label=Download%20Setup.exe&color=2ea043)](https://github.com/CalyieX/perf-watcher/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/perf-watcher)](https://pypi.org/project/perf-watcher/)
[![tests](https://github.com/CalyieX/perf-watcher/actions/workflows/tests.yml/badge.svg)](https://github.com/CalyieX/perf-watcher/actions/workflows/tests.yml)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![RAM](https://img.shields.io/badge/RAM-~18%20MB-blue)
[![License: MIT](https://img.shields.io/github/license/CalyieX/perf-watcher)](LICENSE)

![A perf-watcher notice: RAM low, with the biggest programs](docs/overlay.png)

- **Diagnose on demand:** about ten seconds, then a report on RAM, commit, CPU, disk, free space and the biggest RAM and CPU users. Nothing stays running and no data leaves your PC.
- **Tells you the culprit:** RAM, commit and CPU alerts name the heaviest programs, not just "high usage".
- **Gaming-safe:** notices are click-through and never take focus. During full screen or presentations they are held back and shown as a summary afterwards.
- **Your choice:** background monitoring and *Start with Windows* are optional. One Setup.exe, no admin rights, nothing else to install.
- **Tray icon** for status, options and quit; with autostart on, Windows' own startup list shows it too.

<img src="docs/startup-settings.png" alt="perf-watcher in Settings > Apps > Startup, with its own name and switch" width="560">

*Listed as perf-watcher in Settings > Apps > Startup and Task Manager, with Windows' own on/off switch.*

## What it watches

| What | Alert when (default) |
|---|---|
| RAM | free RAM under 10 % of installed RAM (at least 1 GB) for 60 s |
| Memory incl. page file (commit) | 90 % used for 60 s |
| CPU | 90 % or more for 60 s |
| Disk activity | the busiest disk at 95 % or more for 60 s |
| Free disk space | a fixed drive drops under 5 GB or 5 % free (once, when it happens; drives under 16 GB such as recovery partitions are skipped) |
| GPU | only with `--gpu`, logged in the status line (games use 100 % on purpose) |

Each alert names the heaviest programs: by private memory for RAM, by committed memory for commit, by CPU share for CPU. Disk activity does not identify a process because process I/O includes network traffic. Alerts of the same check share one notice. The same alert repeats at most every 10 minutes.

- **No dependencies:** standard library only (ctypes). Counters come from Windows PDH with English counter names, so it works with every Windows display language. Messages are in German on German Windows and in English everywhere else; to choose, put `"language": "en"` (or `"de"`, `"auto"`) into `settings.json` in the data folder and restart it.
- **Light:** measured on a 16 GB laptop, it used about 18 MB private memory and no measurable CPU at the default 10 s interval. The per-process list is only collected when an alert fires; the status file and drive space are refreshed once a minute.

## Diagnose on demand

Open **Diagnose PC now** in the Start menu. After about ten seconds a window shows RAM, committed memory, CPU, disk activity, drives that are almost full and the biggest RAM and CPU users. Counters that cannot be read are shown as not measurable. It is a snapshot with hints, not proof of the cause, and it closes nothing.

## Notices during full screen

When Windows reports full screen, presentation or quiet mode, alerts are only logged; once that ends, one summary shows what happened (up to three entries, the rest is in the log). Some games keep that state while minimised, so the summary may appear only after you close the game. The queue is kept while the watcher runs; turning notices off discards it.

## Install (no Python needed)

Download `perf-watcher-setup-<version>.exe` from the [latest release](https://github.com/CalyieX/perf-watcher/releases/latest) and run it. It brings its own Python (the official embeddable package from python.org), needs no admin rights and installs for the current user into `%LOCALAPPDATA%\Programs\perf-watcher`. It adds two Start menu entries, **Diagnose PC now** and **Start perf-watcher monitor**. Autostart is off by default and can be enabled during installation or later in the tray. Uninstall it in *Settings > Apps*; the logs and settings in `%LOCALAPPDATA%\perf-watcher` stay.

The setup is not code-signed, so Windows SmartScreen may warn the first time ("More info" > "Run anyway"). The release lists its SHA256. Silent install for scripts: `perf-watcher-setup-<version>.exe /VERYSILENT`. Options such as `--cpu 95` go into the *Target* of the `perf-watcher` shortcut in the Startup folder (`shell:startup`); an update keeps that shortcut as it is. To build the setup yourself: Inno Setup 6, then `powershell -ExecutionPolicy Bypass -File setup\build.ps1` (it checks the Python package against its SHA256).

## Install with pip

On Windows with Python 3.9 or newer: `py -m pip install perf-watcher`. Then `perf-diagnose` runs the diagnosis, `perf-watcher-background` starts the monitor and `perf-watcher --help` lists its options. pip adds no autostart; you can switch it on in the tray menu. Before `py -m pip uninstall perf-watcher`, switch *Start with Windows* off and quit the monitor (pip does not remove that shortcut; if one is left, delete `perf-watcher.lnk` in `shell:startup`).

## Install with your own Python

You need Windows 10/11 and [Python 3.9+](https://www.python.org/downloads/) (the python.org installer is recommended over the Microsoft Store version: Store Python is a packaged app, so Windows quietly redirects its data folder to `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.*\LocalCache\Local\perf-watcher` instead of the path `--where` shows).

```powershell
git clone https://github.com/CalyieX/perf-watcher
cd perf-watcher
powershell -ExecutionPolicy Bypass -File install.ps1
```

This starts it right away and adds it to Windows startup for the current user (a `perf-watcher` shortcut in the Startup folder, no admin needed; Task Manager lists it by that name). The startup entry points to this folder: if you move the folder, run `install.ps1` again.

Options go after the script name. Running `install.ps1` again replaces the running copy:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 --cpu 95 --ram-free-gb 2
```

Remove it:

```powershell
powershell -ExecutionPolicy Bypass -File uninstall.ps1
```

To try it without installing: `python perf_watcher.py --once` runs one check and writes the files below.

## Tray icon

A small round icon with a pulse line sits in the notification area: green when all is fine, red for five minutes after
an alert. Hover it for the current RAM, CPU and disk reading. Right-click (or left-click) for the menu:

- **Status**: shows the latest reading and the last alert as an on-screen notice
- **Options**: *Show notices* (on/off), *Start with Windows* (on/off), *Open log folder*
- **Quit**: stops the watcher

The icon is drawn in code (no image files) and costs no CPU while idle. On Windows 11 it sits in the overflow (^) with
the other programs, as Windows places every new icon; drag it onto the taskbar if you want it always visible. `--no-tray` runs without it.

## Files

Everything goes to `%LOCALAPPDATA%\perf-watcher\` (`python perf_watcher.py --where` prints the folder):

- `status.txt`: the latest reading, refreshed once a minute
- `alerts.log`: alerts and errors; rotated to `alerts.log.old` at about 1 MB
- `settings.json`: the tray options (only written when you change one)

## Options

```
--interval 10       seconds between checks (at least 1)
--ram-free-gb N     RAM alert threshold in GB (default 10 % of installed, min 1)
--cpu 90            CPU alert in %
--disk-busy 95      disk activity alert in %
--sustain 60        seconds RAM/commit/CPU/disk must stay high
--cooldown 600      seconds before the same alert repeats
--no-overlay        log only, no on-screen notice
--no-tray           no icon in the notification area
--gpu               also log GPU load (off by default to keep it light)
--once              single check, then exit
--stop              stop the running watcher
--where             print the data folder
```

## Why its own overlay instead of Windows notifications?

Windows toast notifications are often turned off, or held back while a game runs. `overlay.py` is a plain Win32 popup with `WS_EX_NOACTIVATE`, shown with `SW_SHOWNOACTIVATE`. Windows does not activate such a window, so the game keeps focus. perf-watcher also holds its notices back in full screen, presentation or quiet mode (see above). The log is written either way.

## Tests

```powershell
python -m pip install pytest
python -m pytest
```

They also run on GitHub Actions (Windows, Python 3.9 to 3.14, plus the setup on a runner without Python), including a smoke test against the real Windows counters.

---

**Deutsch, kurz:** Zeigt, warum der Windows-PC ruckelt. **PC jetzt diagnostizieren** liefert nach etwa zehn Sekunden einen Bericht zu RAM, zugesichertem Speicher, CPU, Datenträger, freiem Speicherplatz und den größten Verbrauchern. Die Dauerüberwachung und der Autostart sind optional; bei Engpässen kommt eine kurze Einblendung, die keinen Fokus nimmt, im Vollbild erst danach als Zusammenfassung. Am einfachsten mit dem Setup aus dem [neuesten Release](https://github.com/CalyieX/perf-watcher/releases/latest) (eigenes Python, keine Adminrechte), sonst `py -m pip install perf-watcher`.

MIT License · K&K Wonderland
