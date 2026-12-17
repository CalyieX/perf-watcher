import perf_watcher as p
from unittest.mock import patch


def test_entrypoint_preserves_command_line_options():
    with patch.object(p, 'run', return_value=0) as run:
        assert p.main(['--cpu', '95', '--gpu']) == 0
        assert run.call_args.args[0].startup_args == ['--cpu', '95', '--gpu']


def test_suppressed_alert_is_delivered_once_after_fullscreen():
    q = p.DeferredAlerts()
    alert = [('ram', {'free': 0.4})]
    assert q.update(alert, True, True, p.TEXTS['de'], 100) is None
    result = q.update([], True, False, p.TEXTS['de'], 110)
    assert 'RAM knapp' in result and '1970' in result
    q.clear()
    assert q.update([], True, False, p.TEXTS['de'], 120) is None


def test_user_disabled_notices_are_not_queued():
    q = p.DeferredAlerts()
    q.update([('ram', {'free': 0.4})], False, True, p.TEXTS['de'], 100)
    assert q.update([], True, False, p.TEXTS['de'], 110) is None


def test_disabling_discards_pending_notices():
    q = p.DeferredAlerts()
    q.update([('ram', {'free': 0.4})], True, True, p.TEXTS['de'], 100)
    q.update([], False, True, p.TEXTS['de'], 101)
    assert q.update([], True, False, p.TEXTS['de'], 110) is None


def test_fresh_alert_is_combined_with_deferred():
    q = p.DeferredAlerts()
    q.update([('ram', {'free': 0.4})], True, True, p.TEXTS['de'], 100)
    summary = q.update([('cpu', {'pct': 95, 'secs': 60})], True, False, p.TEXTS['de'], 110)
    assert 'RAM knapp' in summary and 'Aktuell:' in summary and 'CPU' in summary
    assert 'CPU' in q.update([], True, False, p.TEXTS['de'], 120)


def test_multiple_events_are_bounded_and_stated_as_past():
    q = p.DeferredAlerts()
    for t in range(50):
        q.update([('disk_free', {'drive': str(t), 'free': 1})], True, True, p.TEXTS['de'], t)
    text = q.update([], True, False, p.TEXTS['de'], 100)
    assert 'unterdrückung' in text.lower() and 'weitere' in text.lower()
    assert len(text) < 4000
