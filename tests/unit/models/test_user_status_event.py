"""UserStatusEvent.record: off by default, one row when on, savepoint-isolated failure."""

import logging
from datetime import datetime

import pytest
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from sam.core.users import UserStatusEvent
from tests.factories.core import make_user

WHEN = datetime(2026, 12, 1, 9, 30, 0)


def _rows(session, user):
    return session.query(UserStatusEvent).filter_by(username=user.username).all()


def test_off_by_default_writes_nothing(session, monkeypatch):
    monkeypatch.delenv('USER_STATUS_EVENTS_ENABLED', raising=False)
    try:
        from flask import current_app
        monkeypatch.delitem(current_app.config, 'USER_STATUS_EVENTS_ENABLED', raising=False)
    except (RuntimeError, ImportError):
        pass
    user = make_user(session)
    assert UserStatusEvent.record(session, user, 'created', source='ldapsync', when=WHEN) is None
    assert _rows(session, user) == []


def test_on_writes_one_row_with_the_given_values(session, status_events_on):
    user = make_user(session)
    row = UserStatusEvent.record(session, user, 'deactivated', source='lifecycle',
                                 when=WHEN, detail='3 rows closed')
    assert row is not None
    [stored] = _rows(session, user)
    assert stored is row
    assert stored.user_id == user.user_id
    assert stored.username == user.username
    assert stored.change == 'deactivated'
    assert stored.source == 'lifecycle'
    assert stored.event_time == WHEN
    assert stored.detail == '3 rows closed'
    assert stored.creation_time is not None


def test_rolls_back_with_the_caller(session, status_events_on):
    user = make_user(session)
    outer = session.begin_nested()
    UserStatusEvent.record(session, user, 'locked', source='ldapsync', when=WHEN)
    assert len(_rows(session, user)) == 1
    outer.rollback()
    assert _rows(session, user) == []


def test_a_failing_insert_is_logged_and_swallowed(session, status_events_on, monkeypatch, caplog):
    user = make_user(session)
    real_flush = session.flush

    def flush(*args, **kwargs):
        if any(isinstance(obj, UserStatusEvent) for obj in session.new):
            raise SQLAlchemyError('boom')
        return real_flush(*args, **kwargs)

    user.title = 'After'
    with monkeypatch.context() as m, caplog.at_level(logging.ERROR):
        m.setattr(session, 'flush', flush)
        assert UserStatusEvent.record(session, user, 'unlocked', source='cli', when=WHEN) is None
    assert any(r.levelno == logging.ERROR and user.username in r.getMessage()
               and 'unlocked' in r.getMessage() for r in caplog.records)
    session.flush()
    session.expire(user)
    assert user.title == 'After'
    assert _rows(session, user) == []


def test_an_operational_error_propagates(session, status_events_on, monkeypatch, caplog):
    user = make_user(session)
    real_flush = session.flush

    def flush(*args, **kwargs):
        if any(isinstance(obj, UserStatusEvent) for obj in session.new):
            raise OperationalError('INSERT', {}, Exception(1213))
        return real_flush(*args, **kwargs)

    with monkeypatch.context() as m, caplog.at_level(logging.ERROR):
        m.setattr(session, 'flush', flush)
        with pytest.raises(OperationalError):
            UserStatusEvent.record(session, user, 'unlocked', source='cli', when=WHEN)
    assert any('transaction lost' in r.getMessage() for r in caplog.records)
    session.rollback()


def test_a_failing_caller_change_is_not_swallowed(session, status_events_on):
    user = make_user(session)
    session.flush()
    user.username = None
    with pytest.raises(SQLAlchemyError):
        UserStatusEvent.record(session, user, 'locked', source='cli', when=WHEN)
    session.rollback()


def test_unknown_change_or_source_raises(session, status_events_on):
    user = make_user(session)
    with pytest.raises(ValueError):
        UserStatusEvent.record(session, user, 'exploded', source='cli', when=WHEN)
    with pytest.raises(ValueError):
        UserStatusEvent.record(session, user, 'created', source='nowhere', when=WHEN)
    assert _rows(session, user) == []
