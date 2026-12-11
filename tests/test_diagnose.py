from diagnose import report
import perf_watcher as pw


def test_missing_counters_are_not_reported_as_healthy():
    text = report(0.5, 16, 95, None, None, {}, [], [])
    assert 'RAM knapp' in text
    assert 'CPU: nicht messbar' in text
    assert 'Datenträger: nicht messbar' in text
    assert 'Auslagerungs' in text


def test_healthy_reading_and_disk_io_uncertainty():
    text = report(8, 16, 40, 20, 99, {'C:': (2, 100)}, [('game', 2)], [('update', 85)])
    assert 'Datenträger stark ausgelastet' in text
    assert 'C:' in text
    assert 'Netzwerk' in text
    assert 'update' in text


def test_drive_warning_retries_after_cooldown():
    d = pw.Detector(pw.Limits(cooldown_s=600))
    s = lambda t, free: pw.Sample(t, 8, 16, 20, drives={'C:': (free, 100)})
    assert d.check(s(0, 2))
    d.check(s(60, 10))
    assert not d.check(s(120, 2))
    assert d.check(s(600, 2))[0][0] == 'disk_free'


def test_disk_alert_does_not_name_network_io_as_disk_culprit():
    assert pw.describe_top('disk_busy', pw.TEXTS['de']) == ''
