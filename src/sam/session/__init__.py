import os

from sqlalchemy import create_engine, URL
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager


# ============================================================================
# Database Connection Setup
# ============================================================================

connection_string = None

# Env-var driver strings (SAM_DB_DRIVER / STATUS_DB_DRIVER); SQLAlchemy dialect
# names are keyed separately by sam.sqlcompat.MYSQL_DIALECTS.
POSTGRES_DRIVERS = ('postgresql', 'postgres')


def sam_dialect(driver: str) -> str:
    """SQLAlchemy drivername for SAM_DB_DRIVER ('mysql' default, 'postgresql'/'postgres')."""
    return 'postgresql+psycopg2' if driver.lower() in POSTGRES_DRIVERS else 'mysql+pymysql'


def read_only_flag(var: str) -> bool:
    """Whether env ``var`` (SAM_DB_READ_ONLY, STATUS_DB_READ_ONLY) asks for read-only sessions."""
    return os.getenv(var, 'false').strip().lower() in ('true', '1', 'yes', 'on')


def connect_args(driver: str, require_ssl: bool, application_name: str = None,
                 read_only: bool = False, statement_timeout_ms: int = 0) -> dict:
    """The DBAPI connect_args for one bind: a bounded connect, SSL in each driver's
    dialect, and on Postgres the application_name pg_stat_activity shows plus the
    libpq settings that make a dead or demoted primary fail fast (SAM_DB_CONNECT_TIMEOUT
    seconds, default 10). WARNING: with no bound, a readiness probe hung in connect()
    for the OS SYN timeout while csg-postgres rolled, one gthread per probe.

    ``read_only`` opens every session read-only and, on Postgres, accepts any server: a writer's
    ``target_session_attrs=read-write`` refuses a standby and a read-only role default alike.
    ``statement_timeout_ms`` > 0 sets a server-side statement_timeout (Postgres only). It cannot
    cancel a COMMIT stuck on a WAL flush (2026-11-30 stall): that waits for the failover."""
    timeout = int(os.getenv('SAM_DB_CONNECT_TIMEOUT', '10'))
    if driver.lower() in POSTGRES_DRIVERS:
        args = {
            'connect_timeout': timeout,
            'keepalives': 1,
            'keepalives_idle': 30,
            'keepalives_interval': 10,
            'keepalives_count': 3,
            'target_session_attrs': 'any' if read_only else 'read-write',
        }
        options = []
        if read_only:
            options.append('-c default_transaction_read_only=on')
        if statement_timeout_ms and statement_timeout_ms > 0:
            options.append(f'-c statement_timeout={int(statement_timeout_ms)}')
        if options:
            args['options'] = ' '.join(options)
        if application_name:
            args['application_name'] = application_name
        if require_ssl:
            args['sslmode'] = 'require'
        return args
    args = {'connect_timeout': timeout}
    if require_ssl:
        args['ssl'] = {'ssl_disabled': False}
    if read_only:
        args['init_command'] = 'SET SESSION TRANSACTION READ ONLY'
    return args


def init_sam_db_defaults():
    """Build the module-level `connection_string` from SAM_DB_* env vars.

    Tolerant of missing env at import time: if any of the three required
    vars (USERNAME, PASSWORD, SERVER) is unset/empty, leave
    `connection_string = None` and return silently. Callers that need a
    connection (`create_sam_engine()`, webapp boot) raise a clear error
    when they actually need it. This lets pytest import `sam.session`
    without `SAM_DB_*` set in shell — `conftest.py` overrides
    `SQLALCHEMY_DATABASE_URI` via `config_overrides=` from
    `SAM_TEST_DB_URL`, so it never reads `connection_string`.
    """
    from dotenv import load_dotenv, find_dotenv
    import os

    load_dotenv(find_dotenv())

    username = os.environ.get('SAM_DB_USERNAME')
    password = os.environ.get('SAM_DB_PASSWORD')
    server = os.environ.get('SAM_DB_SERVER')

    if not (username and password and server):
        return

    database = os.getenv('SAM_DB_NAME', 'sam')
    driver = os.getenv('SAM_DB_DRIVER', 'mysql')
    port = os.getenv('SAM_DB_PORT') or None

    import logging as _logging
    _logging.getLogger(__name__).debug(
        'SAM DB: %s %s:$SAM_DB_PASSWORD@%s/%s', driver, username, server, database
    )

    # Create connection URL using URL.create() to safely handle special characters
    # in the password (e.g. '@', '%', etc.) that would break f-string URL interpolation.
    global connection_string
    connection_string = URL.create(
        drivername=sam_dialect(driver),
        username=username,
        password=password,
        host=server,
        port=int(port) if port else None,
        database=database,
    )

# run on import
init_sam_db_defaults()

def create_sam_engine(input_connection_string: str = None):
    """
    Create database engine and session factory.

    If input_connection_string is not provided, will load credentials from environment variables:
        SAM_DB_USERNAME
        SAM_DB_PASSWORD
        SAM_DB_SERVER
        SAM_DB_DRIVER (optional, default: mysql; postgresql for the dev copy)
        SAM_DB_PORT (optional)
        SAM_DB_REQUIRE_SSL (optional, default: false)

    Example connection_string:
        'mysql+pymysql://username:password@localhost/sam'
    """
    import os

    if input_connection_string is None:
        input_connection_string = connection_string

    if input_connection_string is None:
        raise RuntimeError(
            "SAM database connection is not configured. Set the SAM_DB_USERNAME, "
            "SAM_DB_PASSWORD, and SAM_DB_SERVER environment variables (see "
            "`.env.example` for a template) and call `sam.session.init_sam_db_defaults()` "
            "again, or pass an explicit `input_connection_string` to "
            "`create_sam_engine()`."
        )

    # Check if SSL is required (for remote servers)
    require_ssl = os.getenv('SAM_DB_REQUIRE_SSL', 'false').lower() in ('true', '1', 'yes')

    engine = create_engine(
        input_connection_string,
        echo=False,  # Set to True for SQL debugging
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args=connect_args(os.getenv('SAM_DB_DRIVER', 'mysql'), require_ssl,
                                  read_only=read_only_flag('SAM_DB_READ_ONLY'))
    )
    SessionLocal = sessionmaker(bind=engine)
    return engine, SessionLocal


@contextmanager
def get_session(SessionLocal):
    """Context manager for database sessions."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
