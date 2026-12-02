"""The `account_requests_reconcile` task — wiring around the manage function.

The reconcile logic itself is covered in `test_account_requests_manage.py`;
what the schedule adds is registration, the ships-disabled switch, the
Mountain clock, the purge knob, and that the ledger detail carries every count.
"""

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from _paths import REPO_ROOT

import pytest
from factories import make_account_request, make_email_address, make_user

from sam.core.account_requests import CREATED_BY_SELF, AccountRequest
from scheduling.registry import TASKS, TaskContext
from scheduling.schedules import CronExpr, occurrence_key
from scheduling.tasks import account_requests_reconcile as mod


NAME = 'account_requests_reconcile'
#: 2026-09-16 15:20 UTC == 09:20 Mountain (MDT).
OCC = datetime(2026, 9, 16, 15, 20)
VALUES = REPO_ROOT / 'helm'


@pytest.fixture
def ctx(session):
    def build(occurrence=OCC, *, dry_run=False):
        return TaskContext(now=occurrence + timedelta(minutes=3),
                           occurrence=occurrence,
                           occurrence_key=occurrence_key(occurrence),
                           task_name=NAME, dry_run=dry_run,
                           logger=logging.getLogger('test'),
                           _sam_session=session)
    return build


class TestRegistration:

    def test_importing_the_package_registers_it(self):
        import scheduling.tasks                   # noqa: F401
        assert NAME in TASKS
        assert TASKS[NAME].fn is mod.account_requests_reconcile

    def test_it_runs_every_quarter_hour_and_needs_sam_only(self):
        assert TASKS[NAME].schedule == CronExpr('*/15 * * * *', tz='UTC')
        assert TASKS[NAME].needs == ('sam',)

    def test_the_cronjob_wakes_often_enough_to_claim_every_slot(self):
        """Four wakes an hour, one per */15 slot; a slot nobody wakes for is
        never run and never recorded (only the latest occurrence is claimed)."""
        values = (REPO_ROOT / 'helm' / 'values.yaml').read_text()
        match = re.search(r'^\s*schedule:\s*"([^"]+)"', values, re.MULTILINE)
        assert match, 'tasks.schedule vanished from helm/values.yaml'
        minutes = sorted(int(m) for m in match.group(1).split()[0].split(','))
        assert len(minutes) == 4 and all(b - a == 15 for a, b in zip(minutes, minutes[1:]))

    def test_the_deadline_sits_under_every_lease(self):
        """The 2-minute tasks get the 900 s MIN_LEASE floor, so the CronJob's
        activeDeadlineSeconds must stay under it or a killed run is reclaimed
        while still alive. The 20-minute tasks pin their own leases elsewhere."""
        from scheduling.ledger import MIN_LEASE, lease_for
        values = (REPO_ROOT / 'helm' / 'values.yaml').read_text()
        match = re.search(r'^\s*activeDeadlineSeconds:\s*(\d+)', values, re.MULTILINE)
        assert match, 'activeDeadlineSeconds vanished from helm/values.yaml'
        deadline = int(match.group(1))
        assert deadline < MIN_LEASE.total_seconds()
        assert deadline < 15 * 60, 'strictly under the 15-minute interval'
        assert lease_for(TASKS[NAME].expected_runtime).total_seconds() > deadline


class TestTheKnob:

    @pytest.mark.parametrize('raw,expected', [
        (None, 7), ('', 7), ('abc', 7), ('0', 7), ('-3', 7), ('14', 14)])
    def test_the_purge_days_reader(self, raw, expected):
        env = {} if raw is None else {'SAM_TASKS_ACCOUNT_PURGE_DAYS': raw}
        assert mod.purge_days(env) == expected


class TestTheRun:

    def test_it_fulfills_and_reports_every_count(self, ctx, session):
        row = make_account_request(session, email='here@example.edu')
        user = make_user(session)
        make_email_address(session, user, email='here@example.edu')
        result = mod.account_requests_reconcile(ctx())
        assert row.user_id == user.user_id
        assert result.detail['fulfilled'] == 1
        for key in ('checked', 'fulfilled', 'enrolled', 'enroll_failed',
                    'ambiguous', 'purged', 'purge_days', 'clock'):
            assert key in result.detail, key
        assert result.state == 'succeeded'

    def test_the_stamp_is_the_slot_in_mountain_time(self, ctx, session):
        row = make_account_request(session, email='when@example.edu')
        make_email_address(session, make_user(session), email='when@example.edu')
        result = mod.account_requests_reconcile(ctx())
        assert row.fulfilled_at == datetime(2026, 9, 16, 9, 20)
        assert result.detail['clock'] == '2026-09-16T09:20:00'

    def test_it_purges_by_the_knob(self, ctx, session, monkeypatch):
        monkeypatch.setenv('SAM_TASKS_ACCOUNT_PURGE_DAYS', '3')
        stale = make_account_request(session, by=CREATED_BY_SELF, verified_by=None,
                                     when=datetime(2026, 9, 10))
        fresh = make_account_request(session, by=CREATED_BY_SELF, verified_by=None,
                                     when=datetime(2026, 9, 15))
        result = mod.account_requests_reconcile(ctx())
        assert result.detail['purged'] == 1 and result.detail['purge_days'] == 3
        ids = {r.account_request_id for r in session.query(AccountRequest).all()}
        assert stale.account_request_id not in ids
        assert fresh.account_request_id in ids

    def test_an_enrollment_failure_is_not_a_red_job(self, ctx, session):
        from factories import make_project
        row = make_account_request(session, purpose='enrollment',
                                   project=make_project(session),  # no accounts
                                   email='fail@example.edu')
        make_email_address(session, make_user(session), email='fail@example.edu')
        result = mod.account_requests_reconcile(ctx())
        assert result.detail['enroll_failed'] == 1
        assert result.state == 'succeeded'
        assert row.fulfill_error


class TestTheTicketPass:
    """The learn/refresh pass rides the same run and never fails it."""

    def test_the_suite_skips_it_and_says_why(self, ctx, session):
        result = mod.account_requests_reconcile(ctx())
        reason = 'no ticket provider has reads on (JIRA_ENABLED)'
        assert result.detail['tickets'] == {'skipped': True, 'reason': reason}
        assert result.message.endswith(f'tickets skipped ({reason})')
        for key in ('checked', 'fulfilled', 'purged'):
            assert key in result.detail, 'the reconcile counts are untouched'

    def test_configured_counts_land_in_the_detail(self, ctx, session, monkeypatch):
        from factories.tickets import FakeTicketProvider
        from sam.integration.tickets import learn
        provider = FakeTicketProvider()
        monkeypatch.setattr(learn, 'read_providers', lambda: [provider])
        monkeypatch.setenv('SAM_TASKS_TICKET_LOOKUP_MAX', '3')
        result = mod.account_requests_reconcile(ctx())
        tickets = result.detail['tickets']
        assert tickets['skipped'] is False and tickets['limit'] == 3
        run = tickets['providers']['fake']
        assert set(run['learn']) == {'checked', 'learned', 'missed', 'error'}
        assert set(run['refresh']) == {'checked', 'closed', 'missing', 'refused',
                                       'refused_keys', 'error'}
        assert result.state == 'succeeded'

    def test_a_tracker_outage_is_not_a_red_job(self, ctx, session, monkeypatch):
        from factories.tickets import FakeTicketProvider
        from sam.integration.tickets import TicketSourceUnavailable, learn
        from factories import make_notification_log
        row = make_account_request(session)
        make_notification_log(session, kind='account_ticket', status='sent',
                              entity_type='account_request',
                              entity_id=row.account_request_id,
                              when=OCC - timedelta(hours=1))
        provider = FakeTicketProvider()
        provider.raise_with = TicketSourceUnavailable('ithelp down')
        monkeypatch.setattr(learn, 'read_providers', lambda: [provider])
        result = mod.account_requests_reconcile(ctx())
        assert result.state == 'succeeded'
        assert result.detail['tickets']['providers']['fake']['learn']['error'] == 'ithelp down'

    def test_a_non_tracker_error_is_not_a_red_job_either(self, ctx, session, monkeypatch):
        """A JSON-shape surprise or a DB without external_ticket must not roll
        back the fulfillment stamps made in the same run."""
        from sam.integration.tickets import learn
        row = make_account_request(session, email='still@example.edu')
        make_email_address(session, make_user(session), email='still@example.edu')

        def boom(*a, **k):
            raise AttributeError("'list' object has no attribute 'get'")
        monkeypatch.setattr(learn, 'sync_tickets', boom)
        result = mod.account_requests_reconcile(ctx())
        assert result.state == 'succeeded' and result.detail['fulfilled'] == 1
        assert row.fulfilled_at is not None
        assert result.detail['tickets'] == {
            'skipped': True, 'reason': "AttributeError: 'list' object has no attribute 'get'"}
        assert 'tickets skipped (AttributeError' in result.message

    @pytest.mark.parametrize('raw,expected', [(None, 50), ('0', 50), ('40', 40)])
    def test_the_lookup_knob(self, raw, expected):
        env = {} if raw is None else {'SAM_TASKS_TICKET_LOOKUP_MAX': raw}
        assert mod.ticket_lookup_max(env) == expected


class TestThePlaceholderMerge:
    """XRAS_SUBMISSION_SPRINT2.md 3b: the task's one XRAS write, behind its lever."""

    @pytest.fixture
    def merges(self, monkeypatch):
        from sam.manage import xras_remediation
        calls = []
        monkeypatch.setattr(xras_remediation, 'merge_fulfilled_visitors', lambda f, **kw: (
            calls.append((f, kw)) or {'due': 1, 'waiting': 0, 'failed': 0,
                                      'merged': [('samr1-user-a1b2c3', 'real', [55])]}))
        return calls

    def test_the_lever_off_merges_nothing(self, ctx, merges):
        result = mod.account_requests_reconcile(ctx())
        assert merges == [] and result.detail['merges'] == {'skipped': 'lever off'}

    def test_a_dry_run_merges_nothing(self, ctx, merges, monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        monkeypatch.setattr(XrasApiConfig, 'visitor_merge_configured', True)
        assert mod.account_requests_reconcile(ctx(dry_run=True)).detail['merges'] == {
            'skipped': 'dry run'}
        assert merges == []

    def test_armed_it_merges_as_the_task(self, ctx, merges, monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        monkeypatch.setattr(XrasApiConfig, 'visitor_merge_configured', True)
        result = mod.account_requests_reconcile(ctx())
        (factory, kw), = merges
        assert kw == {'operator': 'task:account_requests_reconcile'} and callable(factory)
        assert result.detail['merges']['merged'] == [['samr1-user-a1b2c3', 'real']]
        assert '1 placeholder(s) merged' in result.message


class TestTheReadyMerge:
    """XRAS_AUTO_MERGE: the card's "Ready to merge" placeholders, then the stale requests."""

    @pytest.fixture
    def passes(self, monkeypatch):
        from sam.manage import xras_remediation
        calls = []
        monkeypatch.setattr(xras_remediation, 'merge_ready_placeholders', lambda f, **kw: (
            calls.append(('ready', kw)) or {'due': 1, 'merged': [('kmerk-user-92wap', 'katarinam')],
                                            'waiting': 0, 'refused': 0, 'gone': 0, 'failed': 0}))
        monkeypatch.setattr(xras_remediation, 'close_stale_placeholders', lambda f, **kw: (
            calls.append(('stale', kw)) or {'checked': 3, 'closed': 2, 'kept': 1}))
        return calls

    def test_the_lever_off_does_nothing(self, ctx, passes):
        result = mod.account_requests_reconcile(ctx())
        assert passes == [] and result.detail['ready_merges'] == {'skipped': 'lever off'}
        assert result.detail['stale'] == {'skipped': 'lever off'}

    def test_a_dry_run_does_nothing(self, ctx, passes, monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        monkeypatch.setattr(XrasApiConfig, 'auto_merge_configured', True)
        assert mod.account_requests_reconcile(ctx(dry_run=True)).detail['ready_merges'] == {
            'skipped': 'dry run'}
        assert passes == []

    def test_armed_it_merges_then_closes_as_the_task(self, ctx, passes, monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        monkeypatch.setattr(XrasApiConfig, 'auto_merge_configured', True)
        result = mod.account_requests_reconcile(ctx())
        assert [c[0] for c in passes] == ['ready', 'stale']
        # Both passes read pushes from the sweep's window only, off the Mountain clock.
        from scheduling.tasks.xras_sweep import window_days
        since = datetime.fromisoformat(result.detail['clock']) - timedelta(days=window_days())
        assert passes[0][1] == {'operator': 'task:account_requests_reconcile',
                                'cap': mod.MERGE_CAP, 'since': since}
        assert passes[1][1]['since'] == since
        assert result.detail['ready_merges']['merged'] == [['kmerk-user-92wap', 'katarinam']]
        assert '1 ready placeholder(s) merged' in result.message
        assert '2 stale request(s) closed' in result.message

    def test_a_failing_pass_is_not_a_red_job(self, ctx, monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        from sam.manage import xras_remediation
        monkeypatch.setattr(XrasApiConfig, 'auto_merge_configured', True)

        def boom(*a, **k):
            raise RuntimeError('worklist unreadable')
        monkeypatch.setattr(xras_remediation, 'merge_ready_placeholders', boom)
        monkeypatch.setattr(xras_remediation, 'close_stale_placeholders', boom)
        result = mod.account_requests_reconcile(ctx())
        assert result.state == 'succeeded'
        assert result.detail['ready_merges'] == {'skipped': 'RuntimeError: worklist unreadable'}
