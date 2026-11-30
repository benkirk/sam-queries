"""sam.session.connect_args: read-only sessions (HPC_LANE_ENV_LAYERING.md § 5) and the statement timeout."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from sam.session import connect_args


def _engine(test_db_url, **kwargs):
    driver = 'postgresql' if test_db_url.startswith('postgresql') else 'mysql'
    return driver, create_engine(test_db_url, connect_args=connect_args(driver, False, **kwargs))


def test_a_read_only_engine_refuses_writes(test_db_url):
    driver, eng = _engine(test_db_url, read_only=True)
    try:
        with eng.connect() as conn:
            flag = 'SHOW transaction_read_only' if driver == 'postgresql' else 'SELECT @@transaction_read_only'
            assert str(conn.execute(text(flag)).scalar()).lower() in ('on', '1')
            assert conn.execute(text('SELECT count(*) FROM users')).scalar() > 0
            with pytest.raises(DBAPIError, match='(?i)read.only'):
                conn.execute(text('UPDATE users SET username = username WHERE 1 = 0'))
    finally:
        eng.dispose()


def test_a_writer_bind_is_unchanged(test_db_url):
    driver, eng = _engine(test_db_url)
    try:
        with eng.connect() as conn:
            flag = 'SHOW transaction_read_only' if driver == 'postgresql' else 'SELECT @@transaction_read_only'
            assert str(conn.execute(text(flag)).scalar()).lower() in ('off', '0')
    finally:
        eng.dispose()


def test_read_write_target_refuses_a_read_only_session(test_db_url):
    """Why read_only switches target_session_attrs: the HPC hpc_reader role failed exactly so."""
    if not test_db_url.startswith('postgresql'):
        pytest.skip('target_session_attrs is libpq-only')
    args = {**connect_args('postgresql', False), 'options': '-c default_transaction_read_only=on'}
    eng = create_engine(test_db_url, connect_args=args)
    try:
        with pytest.raises(OperationalError, match='read-only'):
            eng.connect().close()
    finally:
        eng.dispose()


def test_statement_timeout_joins_read_only_in_one_options_string():
    args = connect_args('postgresql', False, read_only=True, statement_timeout_ms=10000)
    assert args['options'] == '-c default_transaction_read_only=on -c statement_timeout=10000'
    assert connect_args('postgresql', False, statement_timeout_ms=10000)['options'] == '-c statement_timeout=10000'


def test_no_statement_timeout_means_no_options():
    assert 'options' not in connect_args('postgresql', False)
    assert 'options' not in connect_args('postgresql', False, statement_timeout_ms=0)


def test_mysql_ignores_the_statement_timeout():
    args = connect_args('mysql', False, statement_timeout_ms=10000)
    assert 'options' not in args and 'statement_timeout' not in str(args)


@pytest.mark.postgres_only
def test_the_server_applies_the_statement_timeout(test_db_url):
    _, eng = _engine(test_db_url, statement_timeout_ms=1234)
    try:
        with eng.connect() as conn:
            assert conn.execute(text('SHOW statement_timeout')).scalar() == '1234ms'
    finally:
        eng.dispose()
