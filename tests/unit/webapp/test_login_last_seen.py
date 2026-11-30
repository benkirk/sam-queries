"""A real login stamps the last-seen ledger; a ledger failure or a stalled write never blocks it."""
import threading

from system_status import AccessSource, UserDef, UserLastSeen


def _webapp_rows(status_session):
    return (status_session.query(UserDef.username)
            .join(UserLastSeen.user).join(UserLastSeen.source)
            .filter(AccessSource.kind == 'webapp').all())


def test_stub_login_records_a_webapp_sighting(client, status_session):
    resp = client.post('/auth/login', data={'username': 'benkirk', 'password': 'x'})
    assert resp.status_code == 302
    status_session.expire_all()
    assert _webapp_rows(status_session) == [('benkirk',)]


def test_failed_login_records_nothing(client, status_session):
    client.post('/auth/login', data={'username': 'benkirk', 'password': ''})
    assert _webapp_rows(status_session) == []


def test_ledger_failure_does_not_block_login(client, status_session, monkeypatch):
    import system_status.queries.last_seen as last_seen

    def boom(*a, **kw):
        raise RuntimeError('status DB down')
    monkeypatch.setattr(last_seen, 'record_seen_at', boom)
    resp = client.post('/auth/login', data={'username': 'benkirk', 'password': 'x'})
    assert resp.status_code == 302
    assert _webapp_rows(status_session) == []


def test_a_stalled_ledger_write_does_not_delay_login(app, client, monkeypatch):
    import system_status.queries.last_seen as last_seen
    started, release, finished = threading.Event(), threading.Event(), threading.Event()

    def stalled(*a, **kw):
        started.set()
        release.wait(10)
        finished.set()
    monkeypatch.setattr(last_seen, 'record_seen_at', stalled)
    monkeypatch.setitem(app.config, 'LOGIN_SEEN_BACKGROUND', True)
    try:
        resp = client.post('/auth/login', data={'username': 'benkirk', 'password': 'x'})
        assert resp.status_code == 302
        assert started.wait(5) and not finished.is_set()
    finally:
        release.set()
        for t in threading.enumerate():
            if t.name == 'login-last-seen':
                t.join(5)
    assert finished.is_set()
