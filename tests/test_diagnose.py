from diagnose import report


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
