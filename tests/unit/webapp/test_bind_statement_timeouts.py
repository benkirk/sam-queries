"""create_app passes each bind's statement timeout to sam.session.connect_args."""
import sam.session


def test_both_binds_get_their_statement_timeout(monkeypatch, test_db_url, status_db_url):
    calls = []
    real = sam.session.connect_args

    def recording(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(sam.session, 'connect_args', recording)
    from webapp.run import create_app
    app = create_app(config_overrides={
        'SQLALCHEMY_DATABASE_URI': test_db_url,
        'SQLALCHEMY_BINDS': {'system_status': status_db_url},
    })
    by_bind = {c['application_name'].rsplit(':', 1)[1]: c['statement_timeout_ms'] for c in calls}
    assert by_bind == {'sam': app.config['SAM_DB_STATEMENT_TIMEOUT_MS'],
                       'system_status': app.config['STATUS_DB_STATEMENT_TIMEOUT_MS']}
    assert 0 < by_bind['system_status'] < 30000      # below the collectors' read timeout
