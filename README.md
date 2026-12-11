# perf-watcher

## Funktionen und optionale Einstellungen (Deutsch)

Nach der Installation im Startmenü **PC jetzt diagnostizieren** öffnen. Nach etwa zehn Sekunden erscheint ein Bericht zu RAM, zugesichertem Speicher, CPU, Datenträger und wenig freiem Speicherplatz sowie den größten RAM- und CPU-Verbrauchern. Die CPU-Prozessliste misst eine zusätzliche Sekunde; sie ist eine Momentaufnahme. Fehlende Zähler werden ausdrücklich als nicht messbar angezeigt. Die Messung belegt nicht automatisch die Ursache. Sie sendet keine Daten und beendet keine Programme.

Die dauerhafte Überwachung ist optional: **perf-watcher optional starten** im Startmenü öffnet den Wächter mit seinem Infobereich-Menü. Dort lässt er sich beenden und der Windows-Autostart ein- oder ausschalten. Bei neuer Installation ist Autostart standardmäßig aus; bei Aktualisierungen bleibt die bestehende Autostart-Einstellung erhalten.

Während Windows Einblendungen wegen Vollbild oder Präsentation unterdrückt, werden Warnungen protokolliert und nach Ende der Unterdrückung als Zusammenfassung angezeigt. Beim Ausschalten der Hinweise wird die Warteschlange verworfen. Sie bleibt nur erhalten, solange der Wächter läuft; das Protokoll bleibt auch nach dem Beenden bestehen.

Der Windows-Autostart lässt sich auch in den Windows-Einstellungen ein- und ausschalten; das Menü zeigt den aktuellen Status. Individuelle Startoptionen bleiben beim Aktivieren des Autostarts erhalten.

## Installation mit pip

Auf Windows mit Python 3.9 oder neuer: `py -m pip install perf-watcher`. Danach startet `perf-diagnose` die einmalige Diagnose; `perf-watcher-background` startet den optionalen Wächter und `perf-watcher --help` zeigt seine Schalter. Das pip-Paket legt keinen Autostart an und installiert kein eigenständiges Windows-Setup. Der Autostart kann im Menü des laufenden Wächters eingerichtet werden. Für Anwender ohne Python ist das Windows-Setup gedacht.

Vor `py -m pip uninstall perf-watcher` im Menü des Wächters **Mit Windows starten** ausschalten und den Wächter beenden. Pip entfernt die vom Programm angelegte Autostart-Verknüpfung nicht selbst. Falls der Schalter bereits aus ist, in `shell:startup` prüfen und eine verbleibende `perf-watcher.lnk` entfernen.

**Know why your PC is stuttering, without alt-tabbing out of your game.**
The optional perf-watcher monitors resources in the background and displays a short click-through notice at sustained thresholds. RAM and CPU alerts list the largest consumers; disk alerts do not attribute a cause. Notices never take focus.

The standalone Windows setup is available to members of the private [release repository](https://github.com/CalyieX/perf-watcher-pypi/releases/latest). The PyPI package is public.
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![RAM](https://img.shields.io/badge/RAM-~18%20MB-blue)
[![License: MIT](https://img.shields.io/github/license/CalyieX/perf-watcher)](LICENSE)

![A perf-watcher notice: RAM low, with the biggest programs](docs/overlay.png)

- **Tells you the culprit:** RAM, commit and CPU alerts name the heaviest programs, not just "high usage".
- **Gaming-safe:** the notice is click-through, never steals focus and fades after a few seconds. No window, no console.
- **Lightweight:** optional monitoring uses Windows performance counters. One small Setup.exe, no admin rights, nothing else to install.
- **Tray icon** for status, options and quit; *Start with Windows* on/off in the tray and in Windows' own startup list.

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

## Install (no Python needed)

Download `perf-watcher-setup-<version>.exe` from the [private latest release](https://github.com/CalyieX/perf-watcher-pypi/releases/latest) and run it. It brings its own Python (the official embeddable package from python.org), needs no admin rights and installs for the current user into `%LOCALAPPDATA%\Programs\perf-watcher`. It adds Start menu entries for the on-demand diagnosis and optional monitor. Autostart is off by default and can be enabled during installation or later in the tray. Uninstall it in *Settings > Apps*; the logs and settings in `%LOCALAPPDATA%\perf-watcher` stay.

The setup is not code-signed, so Windows SmartScreen may warn the first time ("More info" > "Run anyway"). The release lists its SHA256. Silent install for scripts: `perf-watcher-setup-<version>.exe /VERYSILENT`. Options such as `--cpu 95` go into the *Target* of the `perf-watcher` shortcut in the Startup folder (`shell:startup`); an update keeps that shortcut as it is. To build the setup yourself: Inno Setup 6, then `powershell -ExecutionPolicy Bypass -File setup\build.ps1` (it checks the Python package against its SHA256).

## Install with your own Python

You need Windows 10/11 and [Python 3.9+](https://www.python.org/downloads/) (the python.org installer is recommended over the Microsoft Store version: Store Python is a packaged app, so Windows quietly redirects its data folder to `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.*\LocalCache\Local\perf-watcher` instead of the path `--where` shows).

```powershell
git clone https://github.com/CalyieX/perf-watcher-pypi
cd perf-watcher-pypi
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

Windows toast notifications are often turned off, or held back while a game runs. `overlay.py` is a plain Win32 popup with `WS_EX_NOACTIVATE`, shown with `SW_SHOWNOACTIVATE`. Windows does not activate such a window, so the game keeps focus. Automatic notices are suppressed when Windows reports fullscreen, presentation or quiet mode. The log is written either way.

## Tests

```powershell
python -m pip install pytest
python -m pytest
```

They also run on GitHub Actions (Windows, Python 3.9 to 3.14, plus the setup on a runner without Python), including a smoke test against the real Windows counters.

---

**Deutsch, kurz:** Unsichtbarer Leistungswächter für Windows. Er prüft RAM, Auslagerung, CPU, Datenträgerlast und freien Speicherplatz. Bei Engpässen zeigt er oben rechts eine kurze Einblendung, die keinen Fokus nimmt, und nennt die größten Verbraucher. Am einfachsten mit dem Setup aus dem [neuesten Release](https://github.com/CalyieX/perf-watcher-pypi/releases/latest) (bringt sein eigenes Python mit, keine Adminrechte). Mit eigenem Python: installieren mit `powershell -ExecutionPolicy Bypass -File install.ps1`, entfernen mit `uninstall.ps1` (gleicher Aufruf). Er braucht keine weiteren Pakete.

MIT License · K&K Wonderland
