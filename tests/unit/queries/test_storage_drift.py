"""`sam.queries.storage_drift`: the action, the report gate, the plan and the loader."""

from datetime import date
from types import SimpleNamespace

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


def _row(account_id, target, ticket='RC-1', projcode='UX0001'):
    return SimpleNamespace(account_id=account_id, target_tib=target, ticket_key=ticket,
                           projcode=projcode)


class TestThePlan:

    def test_filed_rows_resolve_or_stay(self):
        rows = [_row(1, 5.0, projcode='UMATCH'), _row(2, 5.0, projcode='UGONE'),
                _row(3, 5.0), _row(4, 5.0, ticket='RC-9'), _row(5, 5.0)]
        items = [_item(3, 7.0), _item(4, 5.0), _item(5, 5.0)]
        plan = sd.plan_resource(items, rows, closed_tickets={'RC-9'},
                                matched_projcodes={'UMATCH'}, scope=frozenset())
        assert [(r.account_id, why) for r, why in plan.resolve] == [
            (1, 'matched'), (2, 'cleared'), (3, 'superseded'), (4, 'ticket_closed')]
        assert [r.account_id for r in plan.keep] == [5]
        assert [i.account_id for i in plan.file] == [3, 4]
        assert plan.prior == {3: 'RC-1', 4: 'RC-9'}

    def test_scope_limits_filing_but_not_derivation(self):
        items = [_item(1, 5.0, facility='UNIV'), _item(2, 5.0, facility='NCAR'),
                 _item(3, 5.0, state='review')]
        plan = sd.plan_resource(items, [], closed_tickets=set(), matched_projcodes=set(),
                                scope=frozenset({'UNIV', 'WNA'}))
        assert [i.account_id for i in plan.file] == [1]

    def test_a_changed_item_keeps_its_row_and_files_nothing(self):
        plan = sd.plan_resource([_item(1, 9.0, state='changed')], [_row(1, 5.0)],
                                closed_tickets=set(), matched_projcodes=set(), scope=frozenset())
        assert ([r.account_id for r in plan.keep], plan.file, plan.resolve) == ([1], [], [])

    def test_tickets_name_open_keys_only(self):
        """A closed or superseded ticket is never shown as open; a mid-filing row is pending."""
        rows = [_row(1, 5.0, ticket='RC-1'), _row(2, 5.0, ticket='RC-2'),
                _row(3, 5.0, ticket='RC-3'), _row(4, 5.0, ticket='RC-4')]
        items = [_item(1, 5.0), _item(2, 8.0), _item(3, 5.0), _item(4, 9.0, state='changed'),
                 _item(5, 5.0)]
        plan = sd.plan_resource(items, rows, closed_tickets={'RC-3', 'RC-4'},
                                matched_projcodes=set(), scope=frozenset(), pending={5})
        assert plan.tickets == {1: 'RC-1', 5: 'pending'}


class TestTheLever:

    @pytest.mark.parametrize('raw,want', [
        ('', frozenset()), (' univ , WNA,', frozenset({'UNIV', 'WNA'}))])
    def test_the_facility_lever(self, monkeypatch, raw, want):
        monkeypatch.setenv(sd.FACILITIES_ENV, raw)
        assert sd.automation_facilities() == want
