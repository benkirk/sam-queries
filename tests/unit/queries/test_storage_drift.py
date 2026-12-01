"""`sam.queries.storage_drift`: the action, the report gate, the plan and the loader."""

from datetime import date

import pytest

from sam.queries import storage_drift as sd


def _item(account_id, target, state='ticket', facility='UNIV', category='quota_mismatch',
          shape='single'):
    return sd.DriftItem(resource='R', category=category, projcode=f'P{account_id}',
                        state=state, facility=facility, account_id=account_id,
                        target_tib=target, shape=shape)


class TestTheAction:

    @pytest.mark.parametrize('category,shape,action', [
        ('allocation_without_quota', 'single', 'create'),
        ('quota_mismatch', 'single', 'adjust'),
        ('quota_mismatch', 'multi_fileset', 'adjust'),
        ('quota_mismatch', 'subtree', 'split'),
    ])
    def test_a_ticket_item_names_its_digest_section(self, category, shape, action):
        assert _item(1, 5.0, category=category, shape=shape).action == action

    @pytest.mark.parametrize('state', ['review', 'changed', 'in_grace', 'past_grace'])
    def test_no_other_state_is_an_action(self, state):
        assert _item(1, 5.0, state=state).action is None


TODAY = date(2026, 12, 1)


class TestTheReportStatus:

    def test_no_report_is_missing(self):
        status = sd.report_status(None, TODAY)
        assert (status.reason, status.stale, status.age_days) == ('missing', True, None)

    def test_a_fresh_full_report_is_usable(self):
        status = sd.report_status({'snapshot_date': '2026-11-30T17:00:00',
                                   'generated_at': '2026-11-30T17:31:21',
                                   'verified_paths': True}, TODAY)
        assert (status.reason, status.age_days, status.filtered) == (None, 1, None)
        assert status.paths_verified and status.generated_at == '2026-11-30T17:31:21'

    @pytest.mark.parametrize('days,reason', [(sd.STALE_DAYS, None), (sd.STALE_DAYS + 1, 'stale')])
    def test_staleness_is_by_the_snapshot_day(self, days, reason):
        snap = date.fromordinal(TODAY.toordinal() - days).isoformat() + 'T23:59:00'
        assert sd.report_status({'snapshot_date': snap}, TODAY).reason == reason

    def test_a_report_with_no_date_is_stale(self):
        assert sd.report_status({}, TODAY).reason == 'stale'

    def test_a_filtered_report_names_its_scope(self):
        status = sd.report_status({'snapshot_date': '2026-12-01T05:05:00',
                                   'projects': ['UABC0001']}, TODAY)
        assert status.reason == 'filtered'
        assert status.filtered == {'facilities': [], 'projects': ['UABC0001']}

    def test_stale_wins_over_filtered(self):
        status = sd.report_status({'snapshot_date': '2026-11-01T05:05:00',
                                   'facilities': ['UNIV']}, TODAY)
        assert status.reason == 'stale' and status.filtered is not None
