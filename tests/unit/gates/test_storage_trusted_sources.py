"""The ticket task's trusted quota sources are ones the lane actually produces."""

import re

from sam.queries.storage_drift import TRUSTED_SOURCES
from _paths import REPO_ROOT

LANE_JOB = REPO_ROOT / 'containers' / 'ncar-hpc-deploy' / 'jobs' / 'quota-reconcile.sh'


def _map_rows():
    block = re.search(r"<<'MAP'\n(.*?)\nMAP\n", LANE_JOB.read_text(), re.DOTALL)
    assert block, f'no MAP heredoc in {LANE_JOB}'
    return {tuple(line.split()[:2]) for line in block.group(1).splitlines() if line.strip()}


def test_every_trusted_source_is_a_lane_map_row():
    rows = _map_rows()
    for resource, source in TRUSTED_SOURCES.items():
        assert (source, resource) in rows, f'{resource}/{source} is not in the lane MAP'
