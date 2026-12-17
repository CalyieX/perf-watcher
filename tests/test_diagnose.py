import string

import diagnose
from diagnose import report
import perf_watcher as pw


def test_english_report_has_no_german_and_both_languages_have_the_same_fields():
    text = report(0.5, 16, 95, 90, 99, {'C:': (2, 100)}, [], [], 'en')
    assert 'RAM is low' in text and 'Drive C:' in text and 'network' in text
    for german in ('frei', 'Laufwerk', 'messbar', 'Datenträger'):
        assert german not in text
    fields = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
    assert diagnose.TEXTS['en'].keys() == diagnose.TEXTS['de'].keys()
    for key, value in diagnose.TEXTS['en'].items():
        assert fields(value) == fields(diagnose.TEXTS['de'][key]), key


def test_language_follows_settings_json(tmp_path, monkeypatch):
    monkeypatch.setattr(pw, 'data_dir', lambda: str(tmp_path))
    for lang in ('en', 'de'):
        (tmp_path / 'settings.json').write_text('{"language": "%s"}' % lang, encoding='utf-8')
        assert diagnose.language() == lang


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


def test_missing_samples_break_continuous_high_cpu_and_disk():
    d = pw.Detector(pw.Limits(sustain_s=60))
    d.check(pw.Sample(0, 8, 16, 20, cpu_pct=99, disk_busy_pct=99))
    for t in range(10, 60, 10):
        d.check(pw.Sample(t, 8, 16, 20, cpu_pct=None, disk_busy_pct=None))
    assert not d.check(pw.Sample(60, 8, 16, 20, cpu_pct=99, disk_busy_pct=99))
