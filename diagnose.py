"""One-shot, local Windows performance diagnosis. No resident process."""
import ctypes
import os
import sys
import time

import perf_watcher as pw


def report(free, total, commit, cpu, disk, drives, ram_top, cpu_top):
    lines = ['Momentaufnahme: Die Messung zeigt Hinweise, keinen sicheren Beweis der Ursache.']
    lines.append(f'RAM: {free:.1f} von {total:.1f} GB frei' +
                 (' - RAM knapp, das kann bremsen.' if free < max(1.0, total * .1) else '.'))
    lines.append(f'Auslagerungs- und zugesicherter Speicher: {commit:.0f} % belegt' +
                 (' - fast voll.' if commit >= 90 else '.'))
    lines.append('CPU: nicht messbar.' if cpu is None else
                 f'CPU: {cpu:.0f} % im Messzeitraum' + (' - stark ausgelastet.' if cpu >= 85 else '.'))
    lines.append('Datenträger: nicht messbar.' if disk is None else
                 f'Datenträger: {disk:.0f} % aktiv' + (' - Datenträger stark ausgelastet.' if disk >= 90 else '.'))
    if disk is not None and disk >= 90:
        lines.append('Ein Verursacher ist daraus nicht sicher erkennbar; Prozess-I/O umfasst auch Netzwerk.')
    for drive, (available, size) in drives.items():
        if available < max(5, size * .05):
            lines.append(f'Laufwerk {drive}: nur {available:.1f} GB frei.')
    for title, values, unit in [('Größte RAM-Nutzer', ram_top, 'MB'), ('Größte CPU-Nutzer (letzte Sekunde)', cpu_top, '%')]:
        lines.append(title + ': ' + (', '.join(f'{name} {value:.0f} {unit}' for name, value in values) if values else 'nicht messbar'))
    lines.append('Wenn jetzt keine Engpässe sichtbar sind, bei erneutem Ruckeln noch einmal starten.')
    return '\n'.join(lines)


def diagnose(seconds=8):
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
                  sample.cpu_pct, sample.disk_busy_pct, sample.drives or {}, top('ram'), top('cpu'))


def main():
    try:
        text = diagnose()
    except Exception as exc:
        text = f'Diagnose konnte nicht vollständig ausgeführt werden: {exc}'
    if '--console' in sys.argv:
        print(text)
    else:
        ctypes.windll.user32.MessageBoxW(None, text, 'Warum ist mein PC langsam?', 0x40)


if __name__ == '__main__':
    main()
