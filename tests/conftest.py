"""pytest fixtures and safety guards for the SAM test suite.

The most important thing this file does: refuse to run against any database
other than the dedicated test containers (`mysql-test`, `postgres-test`).
Production safety depends on the allowlist check in `pytest_configure` firing
before any fixture or test module touches a connection.

Any run of `pytest` MUST set `SAM_TEST_DB_URL` to a SQLAlchemy URL pointing
at an allowed host/port. The suite runs on both backends; see
docs/TESTING.md for the markers and the Postgres expected-failures file.
"""
import os
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import sessionmaker

from _backends import current_backend, expected_failure_matches, read_expected_failures

# Set at import, not in pytest_configure: `system_status.base.StatusBase` resolves at
# import time, and a directory conftest named on the command line (tests/unit/tasks)
# imports the status models before configure runs. Unset, they bind to a private base.
os.environ.setdefault("FLASK_ACTIVE", "1")


# ---- Safety allowlist -----------------------------------------------------
#
# (host, port) pairs that are permitted as a test database target. The
# mysql-test compose service binds host port 3307 on localhost (mysql-test:3306
# from inside the sam-network); postgres-test binds 5434 (postgres-test:5432).
# Any other combination — in particular the main dev DBs on 3306/5433, or any
# remote host — is rejected.

_ALLOWED_TEST_TARGETS = {
    ("127.0.0.1", 3307),
    ("localhost", 3307),
    ("mysql-test", 3306),
    ("127.0.0.1", 5434),
    ("localhost", 5434),
    ("postgres-test", 5432),
}

def _verify_test_target(url) -> None:
    """Raise pytest.exit if `url` does not point at an allowed test DB."""
    try:
        parsed = make_url(url)
    except Exception as exc:
        pytest.exit(
            f"SAM_TEST_DB_URL is not a valid SQLAlchemy URL: {exc}",
            returncode=2,
        )

    host = parsed.host or ""
    port = parsed.port or 0

    if (host, port) not in _ALLOWED_TEST_TARGETS:
        allowed = ", ".join(f"{h}:{p}" for h, p in sorted(_ALLOWED_TEST_TARGETS))
        pytest.exit(
            "\n"
            "=" * 70 + "\n"
            "REFUSING TO RUN tests against this database.\n"
            f"  SAM_TEST_DB_URL points at: {host}:{port}\n"
            f"  Allowed targets:           {allowed}\n"
            "\n"
            "Start the isolated test containers with:\n"
            "  docker compose --profile test up -d mysql-test postgres-test\n"
            "\n"
            "Then set one of:\n"
            "  export SAM_TEST_DB_URL='mysql+pymysql://root:root@127.0.0.1:3307/sam'\n"
            "  export SAM_TEST_DB_URL='postgresql+psycopg2://sam_test:sam_test@127.0.0.1:5434/sam'\n"
            + "=" * 70,
            returncode=2,
        )


def pytest_configure(config):
    """Runs once at session start, before collection. Fail fast here."""
    os.environ.setdefault("FLASK_CONFIG", "testing")
    os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")

    # Pin the zone before any datetime-sensitive collection. CI runs inside the
    # samuel container (TZ=America/Denver); a bare-laptop run inherits the host
    # zone, so tests that reconcile naive-Mountain SAM datetimes against the wall
    # clock read differently there. setdefault so an explicit TZ still wins.
    os.environ.setdefault("TZ", "America/Denver")
    time.tzset()

    # The read-model patch cache is per process outside Flask; a neighbor's entry
    # would turn a projection into a hit. Cache tests re-enable it explicitly.
    os.environ["READ_MODEL_PATCH_CACHE_TTL"] = "0"

    # Test-only placeholder values for SAM_DB_*/STATUS_DB_*. The test
    # suite never reads these — sessions are routed through SAM_TEST_DB_URL
    # (mysql-test) via `create_app(config_overrides=…)`, and CLI tests
    # patch `cli.core.context.Session`. They exist purely to satisfy the
    # fail-fast `SAMConfig.validate()` calls in webapp.run.create_app and
    # the click CLI entry points, which would otherwise throw
    # `EnvironmentError` during test collection on hosts whose `.env`
    # has the SAM_DB_* / STATUS_DB_* blocks commented out (the new
    # `.env.example` default state).
    os.environ.setdefault("SAM_DB_USERNAME",    "test-placeholder-user")
    os.environ.setdefault("SAM_DB_PASSWORD",    "test-placeholder-pass")
    os.environ.setdefault("SAM_DB_SERVER",      "test-placeholder-host")
    os.environ.setdefault("STATUS_DB_USERNAME", "test-placeholder-user")
    os.environ.setdefault("STATUS_DB_PASSWORD", "test-placeholder-pass")
    os.environ.setdefault("STATUS_DB_SERVER",   "test-placeholder-host")

    # ---- Outbound XRAS credentials: pinned FAIL-CLOSED, before anything
    # imports `sam` --------------------------------------------------------
    #
    # WARNING: The suite otherwise inherits a **live, write-provisioned production
    # API key**. `src/sam/session/__init__.py` calls `load_dotenv()` at import,
    # so a developer's `.env` — which supplies `XRAS_OUTGOING_ENABLED=1` and a
    # real `XRAS_API_KEY` — lands in `os.environ` during collection. Measured
    # 2026-08-21: `xras_api_configured()` returned **True** inside the suite,
    # and `tests/unit/xras/test_xras_accounts_card.py` was previously observed
    # making real `GET https://api.xras.org/v1/people/<username>` calls
    # (docs/plans/XRAS_ACCOUNT_QUEUE.md).
    #
    # That was already wrong — a unit suite must not depend on a remote host
    # being up, nor tell that host which usernames it tests. It became
    # dangerous when the same key gained a **write** client: person merge
    # DELETES an account and has no undo.
    #
    # Set here rather than in a fixture because `load_dotenv` runs at import
    # time, during collection. Assigned rather than `setdefault`-ed because
    # the point is to occupy the names **before** dotenv fills them: with
    # `override=False` (the default) dotenv skips any key already present, and
    # an empty string counts as present. This is the same asymmetry that makes
    # `unset VAR` a no-op for the CLI, used deliberately in reverse.
    #
    # A test that needs the configured path monkeypatches these to fakes —
    # which is exactly what every XRAS test already does. Nothing here can
    # re-supply the real key.
    os.environ["XRAS_API_KEY"] = ""
    os.environ["XRAS_OUTGOING_ENABLED"] = "0"
    os.environ["XRAS_WRITE_ENABLED"] = "0"
    os.environ["XRAS_SUBMIT_ENABLED"] = "0"
    os.environ["XRAS_SUBMIT_ANONYMOUS_ENABLED"] = "0"
    # NUSD's ticket address: a developer's .env may name the real Jira inbox,
    # and a route test that reaches a ticket site would write a ledger row.
    os.environ["NOTIFY_ACCOUNT_TICKET_TO"] = ""
    # The Jira PAT (a developer .env may carry it) and the three ticket levers,
    # assigned for the same reason: the token files tickets in NUSD's real queue.
    os.environ["JIRA_TOKEN"] = ""
    os.environ["JIRA_ENABLED"] = "0"
    os.environ["JIRA_WRITE_ENABLED"] = "0"
    os.environ["TICKET_PROVIDER"] = ""
    # The directory client: a developer .env may point at ldap.ucar.edu, and the
    # ldapsync route tests would then dial out after every PUT.
    os.environ["DIRECTORY_PROVIDER"] = ""
    os.environ["DIRECTORY_URL"] = ""
    os.environ["DIRECTORY_CHECK_ON_SYNC"] = "0"

    # ---- Per-worker Redis keyspace under xdist ---------------------------
    #
    # WARNING: The bucketed caches use a SHARED RedisTTLAdapter when CACHE_REDIS_URL
    # is set — which it is inside the CI samuel container (compose sets
    # redis://cache:6379/0). The xras_pending mailbox is a single GLOBAL key
    # (`xras_pending:worklist`), so with `-n auto` every xdist worker races it:
    # a `xras_sweep` test publishes its worklist while an `xras_accounts_card`
    # test on another worker reads, and the reader sees the writer's snapshot
    # (observed as the far-future sweep date bleeding across). Give each worker
    # its own Redis logical DB so the key spaces cannot overlap. Only when a real
    # Redis is configured (local in-process runs are already per-process) and
    # only under xdist (the controller and `-n 0` have no worker id).
    _redis_url = os.environ.get("CACHE_REDIS_URL")
    _worker = getattr(config, "workerinput", {}).get("workerid") if _redis_url else None
    if _redis_url and _worker:
        import re
        m = re.search(r"(\d+)$", _worker)                # 'gw3' -> 3
        if m:
            db = 2 + (int(m.group(1)) % 14)              # 2..15, clear of 0/1
            os.environ["CACHE_REDIS_URL"] = (
                re.sub(r"/\d+$", f"/{db}", _redis_url)
                if re.search(r"/\d+$", _redis_url) else f"{_redis_url}/{db}")

    url = os.environ.get("SAM_TEST_DB_URL")
    if not url:
        pytest.exit(
            "\n"
            "=" * 70 + "\n"
            "The test suite requires SAM_TEST_DB_URL to be set.\n"
            "\n"
            "Example:\n"
            "  docker compose --profile test up -d mysql-test\n"
            "  export SAM_TEST_DB_URL='mysql+pymysql://root:root@127.0.0.1:3307/sam'\n"
            "  pytest\n"
            + "=" * 70,
            returncode=2,
        )

    _verify_test_target(url)

    # Put src/ on the import path so tests can `from sam...` without install,
    # and put tests/ on the path so tests can `from factories import ...`
    # without requiring tests/ itself to be a package.
    proj_root = Path(__file__).parent.parent
    src_path = str(proj_root / "src")
    if src_path not in sys.path:
        sys.path.insert(0, src_path)
    tests_path = str(Path(__file__).parent)
    if tests_path not in sys.path:
        sys.path.insert(0, tests_path)
    # Repo root, appended, for `from scripts.x import ...`. A third-party
    # site-packages/scripts/ otherwise claims the name when a test runs alone.
    if str(proj_root) not in sys.path:
        sys.path.append(str(proj_root))


#: Domain marker derived from a test's location. Keyed on the first path
#: segment under ``tests/`` (and, for ``unit``, the segment below it). The
#: ``gates`` directory carries the ``gate`` marker; every other domain marker
#: matches its directory name. Registered in pytest.ini (``--strict-markers``).
_UNIT_DOMAIN_MARKERS = {
    "gates": "gate",
    "xras": "xras",
    "notify": "notify",
    "tasks": "tasks",
    "charts": "charts",
    "cli": "cli",
    "webapp": "webapp",
    "models": "models",
    "queries": "queries",
    "manage": "manage",
    "tickets": "tickets",
    "directory": "directory",
    "logarchive": "logarchive",
}


def _domain_marker(item):
    """The marker for an item's directory, or None if it maps to no domain."""
    parts = item.path.parts
    if "tests" not in parts:
        return None
    rel = parts[parts.index("tests") + 1:]
    if not rel:
        return None
    if rel[0] == "unit" and len(rel) >= 2:
        return _UNIT_DOMAIN_MARKERS.get(rel[1])
    if rel[0] in ("api", "integration"):
        return rel[0]
    return None


def pytest_collection_modifyitems(config, items):
    """Directory-derived domain markers, dialect skips, and the Postgres
    expected-failures list.

    Runs in every xdist worker, so each applies the same marks. Never exit
    from here: a stale entry is reported by test_postgres_expected_failures.py.
    """
    backend = current_backend()
    skip_mysql = pytest.mark.skip(reason="mysql_only")
    skip_pg = pytest.mark.skip(reason="postgres_only")
    expected = read_expected_failures() if backend == "postgresql" else []
    for item in items:
        marker = _domain_marker(item)
        if marker:
            item.add_marker(getattr(pytest.mark, marker))
        if backend != "mysql" and item.get_closest_marker("mysql_only"):
            item.add_marker(skip_mysql)
        if backend != "postgresql" and item.get_closest_marker("postgres_only"):
            item.add_marker(skip_pg)
        for entry, reason in expected:
            if expected_failure_matches(entry, item.nodeid):
                item.add_marker(pytest.mark.xfail(strict=True, reason=reason))
                break


# ---- Test-only RBAC bundle ------------------------------------------------
#
# Registers a synthetic group bundle ``admin-testing-only`` that grants
# every ``Permission``, used by stub-user tests that need a "system
# admin" without depending on the contents of any real production
# bundle (csg / nusd / hsg). Keeping this bundle defined inside the
# test session means production code never sees it — `GROUP_PERMISSIONS`
# in `webapp/utils/rbac.py` stays restricted to real POSIX groups.
#
# Tests opt in by writing `roles=['admin-testing-only']` on their stub
# user. The fixture is autouse + session-scoped so the registration
# happens once per xdist worker before any test runs and is removed at
# the end of the session.

ADMIN_TESTING_BUNDLE = 'admin-testing-only'


# ---- No test may open an SMTP socket --------------------------------------
#
# STRUCTURAL, not belt-and-braces. docs/plans/implemented/NOTIFICATION_FRAMEWORK.md § 9
# measured ndir.ucar.edu relaying for the whole 128.117.0.0/16 and returning
# `250 2.1.5 Ok` for an ARBITRARY EXTERNAL recipient. Any host that can run
# this suite can therefore mail anyone on the internet, over an envelope-from
# that SPF-passes as ucar.edu.
#
# `TestingConfig` pins NOTIFY_ENABLED=False and NOTIFY_TRANSPORT='null', but
# config is a value a test can override and a fixture can forget. The socket
# is not. This makes reaching a real relay a loud failure with a sentence
# explaining itself, instead of mail to a real person.
#
# It replaces the classes at their smtplib import site, so it holds for
# sam.notify.transports.smtp (which does `import smtplib`) as well as for any
# test that pokes smtplib directly.


class _SmtpBlockedInTests(RuntimeError):
    """Raised when a test tries to open an SMTP connection."""


@pytest.fixture(autouse=True)
def _no_smtp_sockets(monkeypatch):
    """Make every smtplib connection attempt fail loudly."""
    import smtplib

    def _blocked(*args, **kwargs):
        raise _SmtpBlockedInTests(
            "A test tried to open an SMTP connection. The suite must never "
            "reach a real relay: ndir.ucar.edu accepts arbitrary external "
            "recipients from the UCAR /16, so this would mail a real person. "
            "Use NullTransport (the TestingConfig default), ConsoleTransport, "
            "or patch 'sam.notify.transports.smtp.smtplib.SMTP' explicitly."
        )

    monkeypatch.setattr(smtplib, "SMTP", _blocked)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _blocked)


# ---- No test may make a real outbound HTTP request ------------------------
#
# The sibling of the SMTP block above, for the same structural reason and with
# a sharper edge. `pytest_configure` pins `XRAS_API_KEY` empty and both XRAS
# levers off — but config is a value a test can override and a fixture can
# forget, and several XRAS tests legitimately set fake credentials to exercise
# the configured path. If one of them ever sets a fake lever and a REAL key
# (they are separate `monkeypatch.setenv` lines, so this is one careless edit
# away), the client would build and dial out.
#
# What that costs is not symmetric with the notify case. Outbound XRAS reads
# leak which usernames the suite tests to a third party and make the suite
# depend on a remote host. Outbound XRAS *writes* are worse: the same key can
# merge one person into another, which **deletes** the source account in
# production, and there is no undo. `tests/unit/gates/test_xras_admin_client.py`
# pins single-attempt-no-retry, which means such a call would not even be
# retried into visibility — it would simply happen, once, silently.
#
# So the socket is closed, not merely discouraged. Every XRAS test drives its
# transport through a mock (`monkeypatch.setattr(client.session, 'request',
# ...)`) or replaces `from_environment` wholesale; both set an *instance*
# attribute or a class method, which shadow this patch on `Session.request`
# and keep working untouched.
#
# Localhost is allowed through: nothing in the suite uses it today (the Flask
# test client never touches `requests`), but a future fixture driving a local
# stub server is a legitimate thing to do and blocking it would be surprising.
#
# WARNING: This does NOT apply to `e2e/`, which has its own conftest and drives a
# real running container over HTTP by design. Nor to
# `scripts/xras/probe_outgoing.py`, which is opt-in and not a test.

_ALLOWED_HTTP_HOSTS = ('localhost', '127.0.0.1', '::1', 'testserver')


class _OutboundHttpBlockedInTests(RuntimeError):
    """Raised when a test tries to reach a real remote host."""


@pytest.fixture(autouse=True)
def _no_outbound_http(monkeypatch):
    """Make every real outbound HTTP request fail loudly."""
    import requests

    real_request = requests.sessions.Session.request

    def _guarded(self, method, url, *args, **kwargs):
        from urllib.parse import urlsplit

        host = (urlsplit(str(url)).hostname or '').lower()
        if host and host not in _ALLOWED_HTTP_HOSTS:
            raise _OutboundHttpBlockedInTests(
                # Upper-cased: the module helpers (`requests.get`) pass the
                # verb lowercase, and "a real get request" reads as prose.
                f"A test tried to make a real {str(method).upper()} request "
                f"to {host}. "
                "The unit suite must never reach a remote host: it would "
                "depend on that host being up, and tell it what the suite "
                "tests. For XRAS it is worse — the outbound key is "
                "write-provisioned, and a person merge DELETES an account in "
                "production with no undo. Mock the transport "
                "(monkeypatch.setattr(client.session, 'request', ...)) or the "
                "client factory (XrasApiClient.from_environment), as every "
                "existing XRAS test does."
            )
        return real_request(self, method, url, *args, **kwargs)

    monkeypatch.setattr(requests.sessions.Session, 'request', _guarded)


# ---- No test may open a real LDAP connection ------------------------------
#
# The third sibling. `ldap3` never goes through `requests`, so the HTTP guard
# above cannot see it; the directory pins in `pytest_configure` are, again, a
# value a test can override. Patched at the socket-opening method so a fake
# reader (tests/factories/directory.py) stays the only way to the configured path.

class _OutboundLdapBlockedInTests(RuntimeError):
    """Raised when a test tries to reach a real LDAP server."""


@pytest.fixture(autouse=True)
def _no_outbound_ldap(monkeypatch):
    """Make every real LDAP connection attempt fail loudly."""
    try:
        from ldap3.strategy.base import BaseStrategy
    except ImportError:          # pragma: no cover - ldap3 is a core dependency
        return

    real_open = BaseStrategy.open

    def _guarded(self, *args, **kwargs):
        server = getattr(self.connection, 'server', None)
        host = (getattr(server, 'host', '') or '').lower()
        if host and host not in _ALLOWED_HTTP_HOSTS:
            raise _OutboundLdapBlockedInTests(
                f"A test tried to open an LDAP connection to {host}. "
                "The unit suite must never reach the directory: it would depend "
                "on that host being up and tell it which people the suite tests. "
                "Use FakeDirectory (tests/factories/directory.py) and monkeypatch "
                "'sam.integration.directory.registry.reader_from_environment'."
            )
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(BaseStrategy, 'open', _guarded)


@pytest.fixture(scope="session", autouse=True)
def _register_admin_testing_bundle():
    from webapp.utils.rbac import GROUP_PERMISSIONS, Permission

    assert ADMIN_TESTING_BUNDLE not in GROUP_PERMISSIONS, (
        f"{ADMIN_TESTING_BUNDLE!r} collides with a real bundle — rename "
        "the test-only bundle in tests/conftest.py."
    )
    GROUP_PERMISSIONS[ADMIN_TESTING_BUNDLE] = set(Permission)
    try:
        yield
    finally:
        GROUP_PERMISSIONS.pop(ADMIN_TESTING_BUNDLE, None)


# ---- Engine / session fixtures --------------------------------------------


@pytest.fixture(scope="session")
def test_db_url() -> str:
    """Return the validated test DB URL."""
    return os.environ["SAM_TEST_DB_URL"]


@pytest.fixture(scope="session")
def engine(test_db_url):
    """SQLAlchemy engine bound to the isolated test container."""
    eng = create_engine(test_db_url, future=True, pool_pre_ping=True)
    yield eng
    eng.dispose()


#: App-owned tables that reach the prod snapshot only after a hand-applied
#: DDL: (table, script under scripts/sql, "module:Model"). Order matters where
#: one script's header says to apply another first.
_BOOTSTRAP_TABLES = (
    ('account_allocation_state', 'create_account_allocation_state.sql',
     'sam.summaries.allocation_state:AccountAllocationState'),
    ('account_request_event', 'create_account_request_event.sql',
     'sam.core.account_requests:AccountRequestEvent'),
    ('account_request', 'create_account_request.sql',
     'sam.core.account_requests:AccountRequest'),
    ('account_request_event_enrollment', 'create_account_request_event_enrollment.sql',
     'sam.core.account_requests:EventEnrollment'),
    ('external_ticket', 'create_external_ticket.sql',
     'sam.integration.tickets.models:ExternalTicket'),
    ('samuel_role', 'create_samuel_roles.sql',
     'sam.security.samuel_roles:SamuelRole'),
    ('samuel_role_permission', 'create_samuel_roles.sql',
     'sam.security.samuel_roles:SamuelRolePermission'),
    ('samuel_role_grant', 'create_samuel_roles.sql',
     'sam.security.samuel_roles:SamuelRoleGrant'),
    ('xras_submission', 'create_xras_submission.sql',
     'sam.integration.xras_submission:XrasSubmission'),
    ('allocation_type_resource_limit', 'create_allocation_type_resource_limit.sql',
     'sam.accounting.allocation_type_limits:AllocationTypeResourceLimit'),
    ('allocation_type_guide', 'create_allocation_type_guide.sql',
     'sam.accounting.allocation_type_guide:AllocationTypeGuide'),
    ('unix_group_mask', 'create_unix_group_mask.sql',
     'sam.core.groups:UnixGroupMask'),
    ('xras_request_note', 'create_xras_request_note.sql',
     'sam.integration.xras:XrasRequestNote'),
    ('external_contact', 'create_external_contact.sql',
     'sam.projects.contracts:ExternalContact'),
    ('user_status_event', 'create_user_status_event.sql',
     'sam.core.users:UserStatusEvent'),
)


def _ddl_statements(script: Path) -> list:
    """The CREATE and ALTER statements of a scripts/sql file, comments removed.

    Inline ``--`` comments go too: ``text()`` would read a ``:word`` inside one
    as a bind parameter, and a ``;`` inside one would split the statement.
    """
    import re
    sql = re.sub(r'--[^\n]*', '', script.read_text())
    return [stmt.strip() for stmt in sql.split(';')
            if stmt.strip().upper().startswith(('CREATE TABLE', 'ALTER TABLE'))]


@pytest.fixture
def status_events_on(monkeypatch):
    """Turn user status events on; wins over an app config value of the same name."""
    monkeypatch.setenv('USER_STATUS_EVENTS_ENABLED', '1')
    try:
        from flask import current_app
        monkeypatch.setitem(current_app.config, 'USER_STATUS_EVENTS_ENABLED', '1')
    except (RuntimeError, ImportError):
        pass


@pytest.fixture(scope="session", autouse=True)
def _bootstrap_app_owned_tables(engine, tmp_path_factory):
    """Create each app-owned table from its DDL script if absent.

    The test DB is a blob cloned from prod, so an app-owned table cannot reach
    it before the prod DDL is applied. Running the script here lets
    schema-validation compare the ORM against the SCRIPT-created table (the
    convergence check), and becomes a no-op once the blob carries the table.
    Serialized across xdist workers with a file lock. The Postgres copy is
    built from the ORM by load_postgres.py, so the table exists there; the ORM
    DDL covers the case where it does not.
    """
    import fcntl
    import importlib
    from sqlalchemy import inspect as _sa_inspect, text as _text

    inspector = _sa_inspect(engine)
    missing = [t for t in _BOOTSTRAP_TABLES if not inspector.has_table(t[0])]
    if not missing:
        return
    sql_dir = Path(__file__).resolve().parents[1] / 'scripts' / 'sql'
    base = tmp_path_factory.getbasetemp()
    shared = base.parent if base.name.startswith('popen-') else base
    with open(shared / 'read_model_ddl.lock', 'w') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            if engine.dialect.name == 'postgresql':
                # Under the lock too: two workers creating one table race on
                # its sequence and one of them fails.
                for _, _, target in missing:
                    module, name = target.split(':')
                    model = getattr(importlib.import_module(module), name)
                    model.__table__.create(engine, checkfirst=True)
                return
            with engine.begin() as conn:
                for table, script_name, _ in missing:
                    # Another worker may have created it while we waited.
                    if _sa_inspect(conn).has_table(table):
                        continue
                    for stmt in _ddl_statements(sql_dir / script_name):
                        conn.execute(_text(stmt))
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@pytest.fixture(scope="session")
def SessionFactory(engine):
    """Session factory for tests that want their own short-lived sessions."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@pytest.fixture
def session(engine):
    """Per-test SQLAlchemy session with SAVEPOINT-based rollback isolation.

    The pattern:
      1. Open a raw connection and begin an outer transaction on it.
      2. Bind the Session to that connection with
         `join_transaction_mode="create_savepoint"` — every call to
         `session.begin()`/`session.commit()`/`session.rollback()` from
         test code becomes a SAVEPOINT operation inside the outer
         transaction, NOT a real commit/rollback.
      3. At teardown, roll back the outer transaction. Nothing escapes.

    This is what lets 12 xdist workers share one `sam_test` database
    without stepping on each other — and it lets a read-only test call
    `session.rollback()` (as the XRAS view tests do) without tearing
    down the fixture's outer transaction.
    """
    connection = engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    sess = Session()
    try:
        yield sess
    finally:
        sess.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


# ---- Flask app / client fixtures (Phase 4) --------------------------------
#
# These exist because `src/webapp/run.py::create_app()` was extended with a
# `config_overrides=` kwarg that lets the caller replace SQLALCHEMY config
# after defaults land but before `db.init_app(app)` runs. Without that kwarg,
# Flask-SQLAlchemy's URL comes from a module-level global in `sam.session`
# that's set at import time — which is why the legacy suite has the
# elaborate env-var-before-import dance in `tests/conftest.py`.


@pytest.fixture(scope="session")
def status_db_path(tmp_path_factory):
    """Per-worker SQLite tempfile holding the `system_status` schema.

    Why SQLite (not the mysql-test container, like the legacy suite did
    with `system_status_test_<workerid>` databases): the `system_status`
    models use only portable column types (DateTime, Integer, Float,
    Boolean, String, ForeignKey), so SQLAlchemy's dialect-aware DDL
    materializes the schema cleanly via `db.create_all(bind_key=...)`.
    No per-worker DB creation, no env-var ordering, no `init_status_db_defaults()`
    re-call dance — just a temp file path that goes into SQLALCHEMY_BINDS.

    `tmp_path_factory.getbasetemp()` returns a worker-scoped directory
    under pytest's tmp dir, so concurrent xdist workers get isolated
    files automatically without touching PYTEST_XDIST_WORKER ourselves.
    """
    base = tmp_path_factory.getbasetemp()
    return str(base / "status_test.sqlite")


@pytest.fixture(scope="session")
def status_db_url(status_db_path):
    """SQLite URL used as the `system_status` bind in the test app config."""
    return f"sqlite:///{status_db_path}"


@pytest.fixture(scope="session")
def app(test_db_url, status_db_url):
    """Flask application bound to the mysql-test container + a SQLite status DB.

    Uses `create_app(config_overrides=...)` to point Flask-SQLAlchemy at
    the test DB without touching `sam.session.connection_string`. Everything
    else (API_KEYS, TESTING=True, WTF_CSRF_ENABLED=False,
    ALLOCATION_USAGE_CACHE_TTL=0) comes from `TestingConfig`, selected via
    `FLASK_CONFIG='testing'`.

    The `system_status` bind points at a per-worker SQLite tempfile (see
    `status_db_path` / `status_db_url`). Schema is materialized once via
    `db.create_all(bind_key='system_status')` after `create_app()` returns
    — `db.metadatas['system_status']` knows about the status models because
    importing `system_status.models` registers them on the bind-keyed
    metadata at import time.

    Session-scoped because `create_app()` is expensive (registers all
    blueprints, initializes extensions) — one app per xdist worker.
    """
    os.environ.setdefault("FLASK_CONFIG", "testing")
    os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
    # FLASK_ACTIVE=1 makes `system_status.base.StatusBase` resolve to
    # `webapp.extensions.db.Model`, so the status models bind to the
    # Flask-SQLAlchemy registry instead of a standalone declarative base.
    # Required for `db.session.query(DerechoStatus)` to route through
    # the system_status bind in test code and routes alike.
    os.environ.setdefault("FLASK_ACTIVE", "1")
    from webapp.run import create_app

    flask_app = create_app(config_overrides={
        "SQLALCHEMY_DATABASE_URI": test_db_url,
        "SQLALCHEMY_BINDS": {
            "system_status": status_db_url,
        },
    })

    # Regression guard — mirrors the legacy app fixture. Fails loudly if
    # TestingConfig didn't load (which would mean API_KEYS and cache
    # disables are all wrong).
    assert flask_app.config["ALLOCATION_USAGE_CACHE_TTL"] == 0, (
        "TestingConfig not loaded — check FLASK_CONFIG env var and "
        "webapp.config.get_webapp_config() class selection"
    )

    # Materialize the system_status schema in the SQLite tempfile.
    # Mirrors the canonical pattern from scripts/setup_status_db.py
    # (StatusBase.metadata.create_all). The model imports populate
    # `db.metadatas['system_status']` thanks to `__bind_key__`.
    import system_status.models  # noqa: F401  — populate metadata registry
    with flask_app.app_context():
        from webapp.extensions import db
        db.create_all(bind_key="system_status")

    return flask_app


@pytest.fixture
def client(app):
    """Unauthenticated Flask test client — one per test."""
    return app.test_client()


@pytest.fixture
def auth_client(client, session):
    """Test client logged in as `benkirk` — admin-equivalent via
    `USER_PERMISSION_OVERRIDES['benkirk']` in `webapp.utils.rbac`.

    Uses Flask-Login's session-cookie mechanism (`client.session_transaction()`
    -> `sess['_user_id']`). This triggers the `load_user()` callback in the
    login_manager. `benkirk` resolves to the full Permission set via the
    user-override layer — no POSIX-group membership required, no
    `role_user` rows required.
    """
    from sam import User

    user = User.get_by_username(session, "benkirk")
    assert user is not None, (
        "benkirk must be preserved in the mysql-test snapshot — "
        "see project_test_db_fixtures.md"
    )
    with client:
        with client.session_transaction() as sess_data:
            sess_data["_user_id"] = str(user.user_id)
            sess_data["_fresh"] = True
        yield client


@pytest.fixture
def non_admin_client(client, session):
    """Test client logged in as a non-admin user from the snapshot.

    Picks any active user who isn't `benkirk` — they're not in
    `USER_PERMISSION_OVERRIDES`, and the obfuscated test snapshot
    typically gives them no POSIX-group membership in any
    `GROUP_PERMISSIONS` bundle, so they end up with no permissions.
    Used by tests that need to verify 403-on-admin-only-routes behavior.

    We can't use a factory-built user here: `load_user` goes through
    Flask-SQLAlchemy's `db.session` (its own connection, not the raw
    test session), so it only sees committed snapshot rows.
    """
    from sam import User

    user = (
        session.query(User)
        .filter(User.active == True, User.username != "benkirk")
        .order_by(User.user_id)
        .first()
    )
    assert user is not None, "snapshot has no active non-benkirk users"
    with client:
        with client.session_transaction() as sess_data:
            sess_data["_user_id"] = str(user.user_id)
            sess_data["_fresh"] = True
        yield client


# ---- system_status fixtures (Phase 4f) ------------------------------------
#
# The status fixtures use `db.session` directly inside an app context — both
# the test code and the Flask routes route system_status queries through the
# same Flask-SQLAlchemy session, which is bound to the per-worker SQLite
# tempfile via the `system_status` bind. Per-test isolation is via DELETE
# (not SAVEPOINT): SQLite's DELETE is fast, the routes commit normally, and
# everything lives in the worker-scoped tempfile that pytest cleans up.


def _truncate_status_tables(db):
    """Wipe all system_status tables in dependency order.

    Uses SQLAlchemy's `sorted_tables` so the FK ordering is automatic:
    `reversed(sorted_tables)` deletes children before parents. Unlike
    `system_status.retention`, which carries a hand-ordered list of the
    *snapshot* tables only, this wipes everything on the bind — including the
    lookup and curated tables retention deliberately leaves alone.
    """
    for tbl in reversed(db.metadatas["system_status"].sorted_tables):
        db.session.execute(tbl.delete())
    db.session.commit()


@pytest.fixture
def status_session(app):
    """Per-test session for `system_status` schema, pre-cleaned.

    Yields the Flask-SQLAlchemy `db.session`, wrapped in an app context.
    The session routes queries on system_status models (DerechoStatus,
    CasperStatus, …) through the per-worker SQLite engine. Tests can use
    it just like a normal session — `add()`, `flush()`, `commit()`,
    `query()` — and the same `db.session` inside Flask routes will see
    the committed data because both go through the same engine.

    Cleanup strategy: DELETE all status tables on entry. SQLite tempfile
    + per-test DELETE is faster than SAVEPOINT bridging and isolates
    tests cleanly without any session-mode mucking.
    """
    with app.app_context():
        from webapp.extensions import db

        _truncate_status_tables(db)
        try:
            yield db.session
        finally:
            db.session.remove()


@pytest.fixture
def api_key_client(client, session, app):
    """Test client authenticated via HTTP Basic Auth API key.

    Mirrors the `api_key_client` from the since-removed tests/api/conftest.py — wraps
    the Flask test client to inject `Authorization: Basic <collector:test-api-key>`
    on every request. Used by `test_status_endpoints.py` for POST routes
    decorated with `@api_key_required`.

    Also sets up a Flask-Login session as benkirk so GET routes decorated
    with `@login_required` work in the same test class.

    The bcrypt hash for `test-api-key` is precomputed in TestingConfig
    (rounds=4 for fast test execution), so we don't need to recompute it
    on every fixture call.
    """
    import base64
    from sam.core.users import User

    test_key = "test-api-key"
    credentials = base64.b64encode(f"collector:{test_key}".encode()).decode("ascii")
    auth_header = {"Authorization": f"Basic {credentials}"}

    with client:
        user = User.get_by_username(session, "benkirk")
        assert user is not None, "benkirk must exist in the snapshot"
        with client.session_transaction() as sess:
            sess["_user_id"] = str(user.user_id)
            sess["_fresh"] = True

        original_post = client.post
        original_get = client.get
        original_patch = client.patch
        original_delete = client.delete

        def post_with_auth(path, **kwargs):
            kwargs.setdefault("headers", {}).update(auth_header)
            return original_post(path, **kwargs)

        def get_with_auth(path, **kwargs):
            kwargs.setdefault("headers", {}).update(auth_header)
            return original_get(path, **kwargs)

        def patch_with_auth(path, **kwargs):
            kwargs.setdefault("headers", {}).update(auth_header)
            return original_patch(path, **kwargs)

        def delete_with_auth(path, **kwargs):
            kwargs.setdefault("headers", {}).update(auth_header)
            return original_delete(path, **kwargs)

        client.post = post_with_auth
        client.get = get_with_auth
        client.patch = patch_with_auth
        client.delete = delete_with_auth

        yield client


# ---- Representative fixtures ----------------------------------------------
#
# Layer 1 of the two-layer test data strategy (see docs/TESTING.md).
#
# These fixtures pick ANY row from the snapshot that matches a structural
# shape — "any active project with allocations", "any HPC resource", "any
# user with >=2 active projects". They are session-scoped (one query at
# suite startup) and return IDs, not ORM instances — each test fetches a
# fresh instance bound to its own session via session.get().
#
# This layer is for READ-PATH tests that want snapshot-shaped data but
# don't care about specific projcodes/usernames. Tests built on this layer
# survive snapshot refreshes as long as AT LEAST ONE row of each shape
# still exists.
#
# Layer 2 (factories) lives in tests/factories/ and is for WRITE-PATH
# tests that need to assert on exact counts/values.


def _session_for_setup(engine):
    """One-shot session for fixture setup queries, separate from test session."""
    Session = sessionmaker(bind=engine, autoflush=False, future=True)
    return Session()


@pytest.fixture(scope="session")
def _active_project_id(engine):
    """ID of any project with at least one account AND at least one active allocation."""
    from sqlalchemy import text as _text
    with _session_for_setup(engine) as s:
        row = s.execute(_text("""
            SELECT p.project_id
            FROM project p
            JOIN account a ON a.project_id = p.project_id
            JOIN allocation al ON al.account_id = a.account_id
            WHERE p.active = TRUE
              AND al.start_date <= NOW()
              AND (al.end_date IS NULL OR al.end_date >= NOW())
            GROUP BY p.project_id
            HAVING COUNT(DISTINCT al.allocation_id) >= 1
            ORDER BY p.project_id
            LIMIT 1
        """)).first()
    assert row is not None, "snapshot has no active projects with allocations"
    return row[0]


@pytest.fixture(scope="session")
def _multi_project_user_id(engine):
    """ID of any active user who belongs to >=2 active projects (for dashboard tests)."""
    from sqlalchemy import text as _text
    with _session_for_setup(engine) as s:
        row = s.execute(_text("""
            SELECT u.user_id
            FROM users u
            JOIN account_user au ON au.user_id = u.user_id
            JOIN account a ON a.account_id = au.account_id
            JOIN project p ON p.project_id = a.project_id
            WHERE u.active = TRUE AND u.locked = FALSE
              AND p.active = TRUE
            GROUP BY u.user_id
            HAVING COUNT(DISTINCT p.project_id) >= 2
            ORDER BY u.user_id
            LIMIT 1
        """)).first()
    assert row is not None, "snapshot has no multi-project active users"
    return row[0]


@pytest.fixture(scope="session")
def _hpc_resource_id(engine):
    """ID of any currently-active HPC resource that charges to comp.

    "Active" means commissioned on or before today AND either still
    commissioned (NULL decommission_date) or decommissioned in the future.
    The low-ID HPC resources in the obfuscated snapshot are long-retired
    (Bluefire, Yellowstone, Jellystone, ...) so ORDER BY resource_id
    without this filter returns a dead resource with no fstree presence.
    activity_type='COMP' pins the modern compute machines (Derecho family) —
    charges route to comp_charge_summary (the live table tests seed), not the
    dead hpc_charge_summary of the activity_type='HPC' legacy machines.
    """
    from sqlalchemy import text as _text
    with _session_for_setup(engine) as s:
        row = s.execute(_text("""
            SELECT r.resource_id
            FROM resources r
            JOIN resource_type rt ON rt.resource_type_id = r.resource_type_id
            WHERE rt.resource_type = 'HPC'
              AND r.activity_type = 'COMP'
              AND (r.commission_date IS NULL OR r.commission_date <= NOW())
              AND (r.decommission_date IS NULL OR r.decommission_date >= NOW())
            ORDER BY r.resource_id
            LIMIT 1
        """)).first()
    assert row is not None, "snapshot has no currently-active HPC/COMP resources"
    return row[0]


@pytest.fixture(scope="session")
def _subtree_project_id(engine):
    """ID of any active project with >=3 active child projects.

    Used by subtree-rollup tests that need a non-leaf project for MPTT
    aggregation. The threshold of 3 children is arbitrary — just large
    enough to produce a meaningful rollup and ensure we don't pick a
    project that happens to have 1 descendant.
    """
    from sqlalchemy import text as _text
    with _session_for_setup(engine) as s:
        row = s.execute(_text("""
            SELECT p.project_id
            FROM project p
            JOIN project c ON c.parent_id = p.project_id
            WHERE p.active = TRUE AND c.active = TRUE
            GROUP BY p.project_id
            HAVING COUNT(c.project_id) >= 3
            ORDER BY p.project_id
            LIMIT 1
        """)).first()
    assert row is not None, "snapshot has no active projects with >=3 active children"
    return row[0]


@pytest.fixture
def active_project(session, _active_project_id):
    """A Project row bound to the test session. Has at least one active allocation."""
    from sam import Project
    return session.get(Project, _active_project_id)


@pytest.fixture
def multi_project_user(session, _multi_project_user_id):
    """A User bound to the test session with >=2 active projects."""
    from sam import User
    return session.get(User, _multi_project_user_id)


@pytest.fixture
def hpc_resource(session, _hpc_resource_id):
    """An HPC Resource bound to the test session."""
    from sam import Resource
    return session.get(Resource, _hpc_resource_id)


@pytest.fixture
def subtree_project(session, _subtree_project_id):
    """A Project bound to the test session that has >=3 active child projects."""
    from sam import Project
    return session.get(Project, _subtree_project_id)


@pytest.fixture(scope="session")
def _inheriting_project_lookup(engine):
    """(project_id, resource_name) for any project whose active HPC/DAV allocation
    on an active resource is inheriting (parent_allocation_id IS NOT NULL).

    Used by tests that need to verify pool-aware rolling charges. Returns
    None if the snapshot has no inheriting allocations.
    """
    from sqlalchemy import text as _text
    with _session_for_setup(engine) as s:
        row = s.execute(_text("""
            SELECT p.project_id, r.resource_name
            FROM project p
            JOIN account a ON a.project_id = p.project_id
            JOIN allocation al ON al.account_id = a.account_id
            JOIN resources r ON r.resource_id = a.resource_id
            JOIN resource_type rt ON rt.resource_type_id = r.resource_type_id
            WHERE p.active = TRUE
              AND a.deleted = FALSE
              AND al.parent_allocation_id IS NOT NULL
              AND al.start_date <= NOW()
              AND (al.end_date IS NULL OR al.end_date >= NOW())
              AND rt.resource_type IN ('HPC', 'DAV')
              AND (r.commission_date IS NULL OR r.commission_date <= NOW())
              AND (r.decommission_date IS NULL OR r.decommission_date >= NOW())
            ORDER BY p.project_id
            LIMIT 1
        """)).first()
    if row is None:
        return None
    return (row[0], row[1])


@pytest.fixture
def inheriting_project(session, _inheriting_project_lookup):
    """A (Project, resource_name) pair where the project has an inheriting
    allocation on the named resource. Skips the test if the snapshot has
    no inheriting allocations.
    """
    if _inheriting_project_lookup is None:
        pytest.skip("snapshot has no inheriting allocations")
    project_id, resource_name = _inheriting_project_lookup
    from sam import Project
    return session.get(Project, project_id), resource_name


# ---- "any row of X" fixtures ----------------------------------------------
#
# Simple function-scoped lookups used by the `.update()` contract tests in
# test_manage_*.py and by read-only property tests. Each runs one ~1ms
# SELECT with a skip fallback when the row doesn't exist. Session-cached
# ID lookups would be marginally faster but are not worth the complexity
# at this call volume.
#
# Naming: `any_X` -> "pick any row of type X, don't care which". Contrast
# with the shape-constrained fixtures above (`active_project` requires
# allocations, `hpc_resource` requires active HPC, etc.).


def _any_or_skip(session, model, label):
    row = session.query(model).first()
    if row is None:
        pytest.skip(f"No {label} in database")
    return row


@pytest.fixture
def any_facility(session):
    from sam.resources.facilities import Facility
    return _any_or_skip(session, Facility, "facilities")


@pytest.fixture
def any_panel(session):
    from sam.resources.facilities import Panel
    return _any_or_skip(session, Panel, "panels")


@pytest.fixture
def any_panel_session(session):
    from sam.resources.facilities import PanelSession
    return _any_or_skip(session, PanelSession, "panel sessions")


@pytest.fixture
def any_allocation_type(session):
    from sam.accounting.allocations import AllocationType
    return _any_or_skip(session, AllocationType, "allocation types")


@pytest.fixture
def any_organization(session):
    from sam.core.organizations import Organization
    return _any_or_skip(session, Organization, "organizations")


@pytest.fixture
def any_institution(session):
    from sam.core.organizations import Institution
    return _any_or_skip(session, Institution, "institutions")


@pytest.fixture
def any_aoi(session):
    from sam.projects.areas import AreaOfInterest
    return _any_or_skip(session, AreaOfInterest, "areas of interest")


@pytest.fixture
def any_aoi_group(session):
    from sam.projects.areas import AreaOfInterestGroup
    return _any_or_skip(session, AreaOfInterestGroup, "AOI groups")


@pytest.fixture
def any_contract(session):
    from sam.projects.contracts import Contract
    return _any_or_skip(session, Contract, "contracts")


@pytest.fixture
def any_contract_source(session):
    from sam.projects.contracts import ContractSource
    return _any_or_skip(session, ContractSource, "contract sources")


@pytest.fixture
def any_nsf_program(session):
    from sam.projects.contracts import NSFProgram
    return _any_or_skip(session, NSFProgram, "NSF programs")


@pytest.fixture
def any_resource(session):
    from sam.resources.resources import Resource
    return _any_or_skip(session, Resource, "resources")


@pytest.fixture
def any_resource_type(session):
    from sam.resources.resources import ResourceType
    return _any_or_skip(session, ResourceType, "resource types")


@pytest.fixture
def any_machine(session):
    from sam.resources.machines import Machine
    return _any_or_skip(session, Machine, "machines")


@pytest.fixture
def any_queue(session):
    from sam.resources.machines import Queue
    return _any_or_skip(session, Queue, "queues")


# ---------------------------------------------------------------------------
# Cross-worker file serialization
# ---------------------------------------------------------------------------

@pytest.fixture
def serial_file_lock(tmp_path_factory):
    """A named cross-worker lock, for test files that write FIXED identifiers.

    Some fixtures commit rows under hardcoded keys — a committed user with a
    fixed username, an insert under a documented production PK. Two xdist
    workers running such tests concurrently either collide on the unique key
    at setup or deadlock, and InnoDB's deadlock rollback destroys the
    per-test SAVEPOINT ("SAVEPOINT sa_savepoint_1 does not exist").
    Whole-suite runs rarely hit it (the tests spread out over two minutes); a
    single-file ``pytest tests/unit/test_x.py`` concentrates them and fails
    almost every time.

    Usage — an autouse fixture in the affected file::

        @pytest.fixture(autouse=True)
        def _one_worker_at_a_time(serial_file_lock):
            with serial_file_lock('my_fixed_identifiers'):
                yield

    WARNING: An ``fcntl`` lock rather than ``--dist loadgroup``, measured
    2026-08-21: switching the suite to loadgroup made OTHER files' latent
    deadlocks fire (``load``: 7,586 green; ``loadgroup``: failed twice, in
    disk-admin / award-audit / contract-audit) — LoadGroupScheduling
    schedules by scope, which reshuffles timing for every test in the suite.
    The lock changes nothing outside the file that opts in.
    """
    import fcntl
    from contextlib import contextmanager

    @contextmanager
    def acquire(name):
        base = tmp_path_factory.getbasetemp()
        # Under xdist each worker's basetemp is <shared>/popen-gwN; the
        # parent is the run-wide directory every worker sees. Serial runs
        # (-n 0) get the shared directory directly.
        shared = base.parent if base.name.startswith('popen-') else base
        with open(shared / f'{name}.lock', 'w') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    return acquire


@pytest.fixture
def committed_rows(app):
    """Track rows a test COMMITs on ``db.session`` and delete them at teardown.

    Route handlers read committed rows through Flask-SQLAlchemy's ``db.session``
    on its own connection, so a test exercising them commits outside the
    per-test SAVEPOINT — which then cannot roll the rows back, and they leak
    into the shared xdist database. Register each object right after committing
    it; teardown deletes them in REVERSE registration order, by primary key.

    Reverse order is FK-safe for both hazards a single ``IN (...)`` is not: a
    child committed after its parent — cross-table, or a self-FK replay — is
    deleted first. Always by primary key, never a range predicate, which would
    take an open-ended gap lock and deadlock against concurrent inserts.
    """
    from sqlalchemy import inspect as _inspect

    from webapp.extensions import db

    tracked = []

    def track(obj):
        # Capture (class, identity) while obj is live in its committing context;
        # a detached instance's attributes are expired by teardown.
        tracked.append((type(obj), _inspect(obj).identity))
        return obj

    yield track

    if tracked:
        with app.app_context():
            for cls, ident in reversed(tracked):
                if ident is None:
                    continue
                obj = db.session.get(cls, ident)
                if obj is not None:
                    db.session.delete(obj)
            db.session.commit()


@pytest.fixture
def committed_guide(engine):
    """Make committed ``allocation_type_guide`` rows on XRAS type ids no seed names (a route
    reads through ``db.session``); each is deleted after the test."""
    import secrets

    from sqlalchemy import delete
    from sqlalchemy.orm import Session

    from sam.accounting.allocation_type_guide import AllocationTypeGuide
    made = []

    def make(**kw):
        xras_type = 10_000_000 + secrets.randbelow(10_000_000) * 10
        kw.setdefault('title', f'Probe {xras_type}')
        with Session(engine) as s:
            row = AllocationTypeGuide.create(s, xras_allocation_type_id=xras_type,
                                             created_by='t', **kw)
            s.commit()
            made.append(row.allocation_type_guide_id)
            return type('Guide', (), {'id': row.allocation_type_guide_id, 'title': row.title,
                                      'xras_type': xras_type})

    yield make
    with engine.begin() as conn:
        conn.execute(delete(AllocationTypeGuide).where(
            AllocationTypeGuide.allocation_type_guide_id.in_(made)))
