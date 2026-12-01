"""The gunicorn access-log filter: health probes dropped, everything else kept."""

import importlib.util
import logging
from pathlib import Path

import pytest

_CONFIG = Path(__file__).resolve().parents[3] / 'containers' / 'samuel' / 'gunicorn_config.py'


@pytest.fixture(scope='module')
def skip_health():
    spec = importlib.util.spec_from_file_location('gunicorn_config_under_test', _CONFIG)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._SkipHealthProbes()


def _record(args):
    record = logging.LogRecord('gunicorn.access', logging.INFO, __file__, 0, '%(h)s', None, None)
    record.args = args        # set after: LogRecord indexes a one-key dict as a tuple
    return record


@pytest.mark.parametrize('args, kept', [
    ({'U': '/api/v1/health/live', 's': 200}, False),
    ({'U': '/api/v1/health/ready', 's': '503'}, True),
    ({'U': '/api/v1/projects/', 's': 200}, True),
    ({'U': None, 's': 500}, True),
    ({'s': 400}, True),
])
def test_only_a_successful_health_probe_is_dropped(skip_health, args, kept):
    assert skip_health.filter(_record(args)) is kept
