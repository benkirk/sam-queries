"""Core utilities for SAM CLI."""

import logging
import sys

# Exit codes
EXIT_SUCCESS = 0
EXIT_NOT_FOUND = 1
EXIT_ERROR = 2
EXIT_KEYBOARD_INTERRUPT = 130


# Every CLI log line is "LEVEL logger.name: message" on stderr; stdout is the
# envelope. scripts/cirrus_healthcheck.sh strips exactly this shape from the
# merged container log (kubectl cannot separate the streams) before parsing.
CLI_LOG_FORMAT = '%(levelname)s %(name)s: %(message)s'


class _StderrHandler(logging.StreamHandler):
    """Resolves sys.stderr at emit time, so a swapped stream (CliRunner) is honored."""

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, value):
        pass


def configure_logging(verbose: bool = False) -> logging.Handler:
    """Route Python logging to stderr with CLI_LOG_FORMAT; idempotent."""
    root = logging.getLogger()
    root.setLevel(logging.INFO if verbose else logging.WARNING)
    for handler in root.handlers:
        if isinstance(handler, _StderrHandler):
            return handler
    handler = _StderrHandler()
    handler.setFormatter(logging.Formatter(CLI_LOG_FORMAT))
    root.addHandler(handler)
    return handler


def status_session_factory():
    """A callable giving a new status-DB Session per call, over one engine.

    ``RuntimeError`` when ``STATUS_DB_*`` is not configured.
    """
    from sqlalchemy.orm import Session

    from system_status.session import create_status_engine
    engine, _ = create_status_engine()
    return lambda: Session(engine)


def status_session():
    """One status-DB Session; raises as :func:`status_session_factory` does."""
    return status_session_factory()()


_DURATION_DAYS = {'d': 1, 'w': 7, 'm': 30, 'y': 365}


def parse_duration_days(spec: str, option: str, *, hours: bool = False) -> int:
    """``'90'``, ``'90d'``, ``'2w'``, ``'6m'`` (30 d) or ``'3y'`` (365 d) as whole days.

    ``hours=True`` (a look-back window) also takes ``'12h'``, rounded up: "today", never
    a window of no days. Off by default: an expiry given in hours must not become a day.
    """
    import click

    s = (spec or '').strip().lower()
    in_hours = hours and s.endswith('h')
    unit = _DURATION_DAYS.get(s[-1:], None) if s else None
    digits = s[:-1] if unit or in_hours else s
    try:
        n = (int(digits) + 23) // 24 if in_hours else int(digits) * (unit or 1)
    except ValueError:
        forms = 'N, Nd, Nh, Nw, Nm or Ny' if hours else 'N, Nd, Nw, Nm or Ny'
        raise click.BadParameter(f"{option} must be {forms} (e.g. 1y), got: {spec!r}")
    if n < 1:
        raise click.BadParameter(f"{option} must be at least one day")
    return n
