"""One-shot, local Windows performance diagnosis. No resident process."""
import ctypes
import os
import sys
import time

import perf_watcher as pw
import tray


TEXTS = {
    'de': {
        'intro': 'Momentaufnahme: Die Messung zeigt Hinweise, keinen sicheren Beweis der Ursache.',
        'ram': 'RAM: {free:.1f} von {total:.1f} GB frei', 'ram_low': ' - RAM knapp, das kann bremsen.',
        'commit': 'Auslagerungs- und zugesicherter Speicher: {pct:.0f} % belegt', 'commit_low': ' - fast voll.',
        'cpu_none': 'CPU: nicht messbar.', 'cpu': 'CPU: {pct:.0f} % im Messzeitraum', 'cpu_high': ' - stark ausgelastet.',
        'disk_none': 'Datenträger: nicht messbar.', 'disk': 'Datenträger: {pct:.0f} % aktiv',
        'disk_high': ' - Datenträger stark ausgelastet.',
        'disk_hint': 'Ein Verursacher ist daraus nicht sicher erkennbar; Prozess-I/O umfasst auch Netzwerk.',
        'drive': 'Laufwerk {drive}: nur {free:.1f} GB frei.',
        'ram_top': 'Größte RAM-Nutzer', 'cpu_top': 'Größte CPU-Nutzer (letzte Sekunde)', 'none': 'nicht messbar',
        'again': 'Wenn jetzt keine Engpässe sichtbar sind, bei erneutem Ruckeln noch einmal starten.',
        'failed': 'Diagnose konnte nicht vollständig ausgeführt werden: {error}',
        'title': 'Warum ist mein PC langsam?',
    },
    'en': {
        'intro': 'Snapshot: the measurement gives hints, not proof of the cause.',
        'ram': 'RAM: {free:.1f} of {total:.1f} GB free', 'ram_low': ' - RAM is low, this can slow the PC down.',
        'commit': 'Memory incl. page file (commit): {pct:.0f} % used', 'commit_low': ' - almost full.',
        'cpu_none': 'CPU: not measurable.', 'cpu': 'CPU: {pct:.0f} % during the measurement', 'cpu_high': ' - heavily loaded.',
        'disk_none': 'Disk: not measurable.', 'disk': 'Disk: {pct:.0f} % active', 'disk_high': ' - disk is very busy.',
        'disk_hint': 'This does not show which program causes it; process I/O includes network traffic.',
        'drive': 'Drive {drive}: only {free:.1f} GB free.',
        'ram_top': 'Biggest RAM users', 'cpu_top': 'Biggest CPU users (last second)', 'none': 'not measurable',
        'again': 'If you see no bottleneck now, run it again when the PC stutters.',
        'failed': 'The diagnosis could not be completed: {error}',
        'title': 'Why is my PC slow?',
    },
}


def language():
    """The same choice as the watcher's: "language" in settings.json, else the Windows display language."""
    return pw.pick_language(tray.Settings(os.path.join(pw.data_dir(), 'settings.json')).language)


def report(free, total, commit, cpu, disk, drives, ram_top, cpu_top, lang='de'):
    t = TEXTS[lang]
    lines = [t['intro']]
    lines.append(t['ram'].format(free=free, total=total) + (t['ram_low'] if free < max(1.0, total * .1) else '.'))
    lines.append(t['commit'].format(pct=commit) + (t['commit_low'] if commit >= 90 else '.'))
    lines.append(t['cpu_none'] if cpu is None else
                 t['cpu'].format(pct=cpu) + (t['cpu_high'] if cpu >= 85 else '.'))
    lines.append(t['disk_none'] if disk is None else
                 t['disk'].format(pct=disk) + (t['disk_high'] if disk >= 90 else '.'))
    if disk is not None and disk >= 90:
        lines.append(t['disk_hint'])
    for drive, (available, size) in drives.items():
        if available < max(5, size * .05):
            lines.append(t['drive'].format(drive=drive, free=available))
    for title, values, unit in [(t['ram_top'], ram_top, 'MB'), (t['cpu_top'], cpu_top, '%')]:
        lines.append(title + ': ' + (', '.join(f'{name} {value:.0f} {unit}' for name, value in values) if values else t['none']))
    lines.append(t['again'])
    return '\n'.join(lines)


def diagnose(seconds=8, lang='de'):
    p = pw.Pdh(pw.SYSTEM_COUNTERS)
    try:
        time.sleep(seconds)
        sample = pw.take_sample(p, True)
    finally:
        p.close()
    def top(kind):
        try:
            return pw.top_processes(kind, 5)
        except Exception:
            return []
    return report(sample.ram_free_gb, sample.ram_total_gb, sample.commit_pct,
                  sample.cpu_pct, sample.disk_busy_pct, sample.drives or {}, top('ram'), top('cpu'), lang)


def main():
    lang = language()
    try:
        text = diagnose(lang=lang)
    except Exception as exc:
        text = TEXTS[lang]['failed'].format(error=exc)
    if '--console' in sys.argv:
        print(text)
    else:
        ctypes.windll.user32.MessageBoxW(None, text, TEXTS[lang]['title'], 0x40)


if __name__ == '__main__':
    main()
