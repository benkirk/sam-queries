"""The `storage_quota_tickets` task and its derivation (docs/plans/STORAGE_QUOTA_DRIFT.md):
amount-held-since, the rules table, shadow vs armed, one digest, comments, and repeats
that write nothing."""

import json
import logging
import re
from datetime import date, datetime, timedelta

import pytest
import yaml
from factories import make_account, make_allocation, make_project, make_resource, next_seq
from factories.projects import make_allocation_transaction
from factories.tickets import FakeTicketProvider

from sam.queries import storage_drift as sd
from scheduling.registry import TASKS, TaskContext
from scheduling.schedules import occurrence_key
from scheduling.tasks import storage_quota_tickets as mod
from system_status.models import QuotaDriftItem, QuotaReport
from _paths import REPO_ROOT

NAME = 'storage_quota_tickets'
# Mid-morning today, not the wall clock: the task files one digest per Mountain day and later runs
# add to it, so a test that runs the task again hours after NOW must not cross midnight. With
# datetime.now() these tests failed whenever CI ran after about 21:00 Mountain.
NOW = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
OCC = NOW + timedelta(hours=7)          # naive UTC, about the same Mountain wall time
SEEN = NOW + timedelta(minutes=1)       # a report read after a ticket closed at NOW


def _alloc(session, resource, *, amount, changed, start=None, project=None, comment=None):
    project = project or make_project(session)
    account = make_account(session, project=project, resource=resource)
    start = start or changed
    alloc = make_allocation(session, account=account, amount=amount, start_date=start,
                            end_date=NOW + timedelta(days=200))
    make_allocation_transaction(session, allocation=alloc, transaction_type='NEW',
                                transaction_amount=amount, creation_time=changed,
                                transaction_comment=comment)
    return alloc


def _report(resource, *, mismatch=(), missing=(), matched=(), expired=(), day=None):
    def item(a, quota):
        return {'projcode': a.account.project.projcode, 'allocation_id': a.allocation_id,
                'sam_tib': float(a.amount), 'quota_tib': quota,
                'filesets': [{'fileset': 'f', 'path': f'/gpfs/csfs1/univ/{a.allocation_id}',
                              'projcode': a.account.project.projcode,
                              'limit_bytes': int(quota * 1024 ** 4)}]}
    report = {
        'kind': 'quota_reconcile', 'resource': resource.resource_name,
        'source_key': 'glade-json',
        'snapshot_date': (day or NOW).isoformat(),
        'categories': {
            'matched': [{'projcode': a.account.project.projcode} for a in matched],
            'quota_mismatch': [item(a, q) for a, q in mismatch],
            'allocation_without_quota': [{'projcode': a.account.project.projcode,
                                          'allocation_id': a.allocation_id,
                                          'sam_tib': float(a.amount), 'directories': []}
                                         for a in missing],
            'quota_after_expiry': list(expired),
        },
    }
    report['counts'] = {k: len(v) for k, v in report['categories'].items()}
    return report


# ---------------------------------------------------------------- registration

class TestTheRegistration:

    def test_importing_the_package_registers_it(self):
        import scheduling.tasks                   # noqa: F401
        assert NAME in scheduling.tasks.__all__ and NAME in TASKS

    def test_it_needs_both_databases_with_the_floor_lease(self):
        from scheduling.ledger import lease_for
        values = (REPO_ROOT / 'helm' / 'values.yaml').read_text()
        deadline = re.search(r'^\s*activeDeadlineSeconds:\s*(\d+)', values, re.MULTILINE)
        assert TASKS[NAME].needs == ('sam', 'status')
        assert lease_for(TASKS[NAME].expected_runtime).total_seconds() > int(deadline.group(1))

    def test_values_names_it_armed_in_prod_and_shadow_on_dev(self):
        """`SAM_TASKS_DISABLED` is fail-OPEN; the lever alone decides whether prod files."""
        text = (REPO_ROOT / 'helm' / 'values.yaml').read_text()
        assert NAME in text
        for name, lever in (('values.yaml', '1'), ('values-dev.yaml', '0')):
            env = yaml.safe_load((REPO_ROOT / 'helm' / name).read_text())['tasks']['env']
            assert env[mod.ENABLED_ENV] == lever, name
        prod = yaml.safe_load(text)['tasks']['env']
        assert prod[mod.REQUEST_TYPE_ENV]

    def test_the_schedule_is_business_hours_at_half_past(self):
        from zoneinfo import ZoneInfo
        from scheduling.schedules import to_local_naive
        tz = ZoneInfo('America/Denver')
        monday = datetime(2026, 12, 7, 18, 40)      # 11:40 Mountain
        slot = to_local_naive(mod.SCHEDULE.last_occurrence(monday), tz)
        assert (slot.weekday(), slot.hour, slot.minute) == (0, 11, 30)
        sunday = datetime(2026, 12, 6, 18, 40)
        slot = to_local_naive(mod.SCHEDULE.last_occurrence(sunday), tz)
        assert (slot.weekday(), slot.hour, slot.minute) == (4, 17, 30)


# ---------------------------------------------------------------- derivation

@pytest.fixture
def resource(session, monkeypatch):
    res = make_resource(session, resource_name=next_seq('SQRES'))
    monkeypatch.setattr(sd, 'TRUSTED_SOURCES', {res.resource_name: 'glade-json'})
    return res


class TestTheDerivation:

    def test_a_recent_change_is_ticketed_and_an_old_one_reviewed(self, session, resource):
        recent = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=20))
        old = _alloc(session, resource, amount=5, changed=NOW - timedelta(days=200))
        items = sd.derive(session, _report(resource, mismatch=[(recent, 4.0)], missing=[old]),
                          now=NOW)
        by = {i.allocation_id: i for i in items}
        assert by[recent.allocation_id].state == 'ticket'
        assert by[recent.allocation_id].target_tib == 10
        assert by[recent.allocation_id].account_id == recent.account_id
        assert by[old.allocation_id].state == 'review'

    def test_a_supplement_dates_the_amount(self, session, resource):
        alloc = _alloc(session, resource, amount=8, changed=NOW - timedelta(days=300))
        make_allocation_transaction(session, allocation=alloc, transaction_type='EXTENSION',
                                    transaction_amount=None, creation_time=NOW - timedelta(days=100))
        make_allocation_transaction(session, allocation=alloc, transaction_type='SUPPLEMENT',
                                    transaction_amount=2, creation_time=NOW - timedelta(days=30),
                                    transaction_comment='CHAP spring')
        alloc.amount = 10
        session.flush()
        [item] = sd.derive(session, _report(resource, missing=[alloc]), now=NOW)
        assert item.held_since == NOW - timedelta(days=30)
        assert item.change_comment == 'CHAP spring'
        assert item.state == 'ticket'

    def test_a_same_amount_renewal_looks_back(self, session, resource):
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        first = make_allocation(session, account=account, amount=6,
                                start_date=NOW - timedelta(days=500),
                                end_date=NOW - timedelta(days=135))
        make_allocation_transaction(session, allocation=first, transaction_type='NEW',
                                    transaction_amount=6, creation_time=NOW - timedelta(days=500))
        renewal = make_allocation(session, account=account, amount=6,
                                  start_date=NOW - timedelta(days=134),
                                  end_date=NOW + timedelta(days=230))
        make_allocation_transaction(session, allocation=renewal, transaction_type='NEW',
                                    transaction_amount=6, creation_time=NOW - timedelta(days=30))
        [item] = sd.derive(session, _report(resource, missing=[renewal]), now=NOW)
        assert item.held_since == NOW - timedelta(days=500)
        assert item.state == 'review'

    def test_an_amount_moved_since_the_report_is_changed(self, session, resource):
        alloc = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=5))
        report = _report(resource, missing=[alloc])
        alloc.amount = 12
        session.flush()
        [item] = sd.derive(session, report, now=NOW)
        assert item.state == 'changed'

    def test_expired_quotas_split_on_the_access_grace(self, session, resource):
        expired = [{'projcode': 'UOLD0001', 'path': '/p/a', 'limit_bytes': 1024 ** 4,
                    'last_end_date': (NOW - timedelta(days=30)).isoformat()},
                   {'projcode': 'UOLD0002', 'path': '/p/b', 'limit_bytes': 1024 ** 4,
                    'last_end_date': (NOW - timedelta(days=120)).isoformat()}]
        items = sd.derive(session, _report(resource, expired=expired), now=NOW)
        assert [i.state for i in items] == ['in_grace', 'past_grace']

    @pytest.mark.parametrize('filesets,shape', [
        ([{'projcode': 'A'}], 'single'),
        ([{'projcode': 'A'}, {'projcode': 'A'}], 'multi_fileset'),
        ([{'projcode': 'A'}, {'projcode': 'B'}], 'subtree'),
    ])
    def test_the_shape(self, filesets, shape):
        assert sd.shape_of('A', filesets) == shape


# ---------------------------------------------------------------- the task

@pytest.fixture
def ctx(session, status_session):
    def build(dry_run=False, when=OCC):
        return TaskContext(now=when, occurrence=when, occurrence_key=occurrence_key(when),
                           task_name=NAME, dry_run=dry_run, logger=logging.getLogger('test'),
                           _sam_session=session, _status_session=status_session)
    return build


@pytest.fixture
def provider(monkeypatch):
    fake = FakeTicketProvider()
    monkeypatch.setenv(mod.ENABLED_ENV, '1')
    monkeypatch.setenv(mod.REQUEST_TYPE_ENV, '99')
    monkeypatch.delenv(sd.FACILITIES_ENV, raising=False)
    monkeypatch.setattr('sam.integration.tickets.registry.provider_from_environment',
                        lambda **_: fake)
    return fake


def _store(status_session, body, *, day=None):
    from system_status.queries.quota_reports import upsert_report
    header = {**body, 'snapshot_date': datetime.fromisoformat(body['snapshot_date'])}
    if day:
        header['snapshot_date'] = day
    upsert_report(status_session, header, body)
    status_session.commit()


def _rows(status_session):
    status_session.expire_all()
    return status_session.query(QuotaDriftItem).order_by(QuotaDriftItem.quota_drift_item_id).all()


class TestTheTask:

    def test_shadow_reports_the_digest_and_writes_nothing(self, session, status_session,
                                                           resource, ctx, monkeypatch):
        monkeypatch.delenv(mod.ENABLED_ENV, raising=False)
        alloc = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, mismatch=[(alloc, 4.0)]))
        result = TASKS[NAME].fn(ctx())
        rd = result.detail['resources'][resource.resource_name]
        assert (result.detail['writing'], rd['file'], rd['stale']) == (False, 1, False)
        assert alloc.account.project.projcode in rd['digest']
        assert _rows(status_session) == []

    def test_armed_files_one_digest_and_a_rerun_files_nothing(
            self, session, status_session, resource, ctx, provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        b = _alloc(session, resource, amount=3, changed=NOW - timedelta(days=10))
        _store(status_session, _report(resource, mismatch=[(a, 4.0)], missing=[b]))

        result = TASKS[NAME].fn(ctx())
        [draft] = provider.created
        assert draft.kind == 'storage_quota'
        assert draft.handle.startswith(f'SAM-SQ-{resource.resource_id}-')
        assert a.account.project.projcode in draft.body and b.account.project.projcode in draft.body
        rows = _rows(status_session)
        assert {(r.status, r.ticket_key) for r in rows} == {('filed', 'FAKE-1')}
        assert result.partial_failures == 0

        noted = len(provider.comments)          # the provider's automation note
        TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1)))
        assert len(provider.created) == 1
        assert len(provider.comments) == noted

    def test_a_match_comments_and_completes_the_ticket(
            self, session, status_session, resource, ctx, provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, mismatch=[(a, 4.0)]))
        TASKS[NAME].fn(ctx())
        noted = len(provider.comments)
        _store(status_session, _report(resource, matched=[a], day=NOW + timedelta(days=1)),
               day=NOW + timedelta(days=1))

        TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1)))
        [row] = _rows(status_session)
        assert (row.status, row.resolution) == ('resolved', 'matched')
        texts = [t for _, t, internal in provider.comments if internal]
        assert any('quota now matches SAM' in t for t in texts)
        assert not any('Still open' in t for t in texts), 'nothing left: may close says it'
        assert any('may close' in t for t in texts)

        TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1, hours=1)))
        assert len(provider.comments) == noted + 2

    def test_a_partial_match_lists_what_is_still_open(
            self, session, status_session, resource, ctx, provider):
        """RC-41142: HSG read the matched-only list as done and closed with 4 items open."""
        from sam.notify.models import NotificationLog
        done = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        adjust = _alloc(session, resource, amount=15, changed=NOW - timedelta(days=3))
        create = _alloc(session, resource, amount=3, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, mismatch=[(done, 4.0), (adjust, 5.0)],
                                       missing=[create]))
        TASKS[NAME].fn(ctx())
        _store(status_session, _report(resource, matched=[done], mismatch=[(adjust, 6.0)],
                                       missing=[create]))

        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        [text] = [t for _, t, internal in provider.comments
                  if internal and 'Storage quota update' in t]
        head, still = text.split('\n\nStill open on this ticket (2):\n')
        assert f'- {done.account.project.projcode}: quota now matches SAM' in head
        assert still.splitlines() == sorted([
            f'- {adjust.account.project.projcode}: set 15 TiB (now 6)',
            f'- {create.account.project.projcode}: create 3 TiB'])
        assert not any('may close' in t for _, t, _ in provider.comments)
        key = mod.matched_key(resource.resource_id, 'FAKE-1', [(done.account_id, 10.0)])
        assert session.query(NotificationLog).filter_by(dedup_key=key, status='sent').count() == 1

    def test_a_later_run_that_day_adds_to_the_days_ticket(
            self, session, status_session, resource, ctx, provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        noted = len(provider.comments)
        b = _alloc(session, resource, amount=4, changed=NOW - timedelta(days=1))
        _store(status_session, _report(resource, missing=[a, b]))

        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        assert len(provider.created) == 1
        [(key, text, internal)] = provider.comments[noted:]
        assert key == 'FAKE-1' and internal and 'quota change since this ticket opened' in text
        # A comment is not wrapped by the provider, so the addendum carries its own fixed width.
        assert text.startswith('{noformat}') and text.rstrip().endswith('{noformat}')
        assert 'CREATE  1 project with no fileset yet' in text
        assert b.account.project.projcode in text and a.account.project.projcode not in text
        assert {(r.account_id, r.ticket_key, r.status) for r in _rows(status_session)} == {
            (a.account_id, 'FAKE-1', 'filed'), (b.account_id, 'FAKE-1', 'filed')}
        assert 'added 1 items to FAKE-1' in result.message

        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=2)))
        assert len(provider.comments) == noted + 1

    def test_once_the_days_ticket_closes_new_items_wait(
            self, session, status_session, resource, ctx, provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        from sam import ExternalTicket
        link = session.query(ExternalTicket).filter_by(
            entity_type=sd.ENTITY_TYPE, entity_id=resource.resource_id).one()
        link.closed_at = NOW
        session.flush()
        b = _alloc(session, resource, amount=4, changed=NOW - timedelta(days=1))
        _store(status_session, _report(resource, missing=[a, b], day=SEEN))

        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        rd = result.detail['resources'][resource.resource_name]
        assert rd['deferred'] == 2 and rd['file'] == 0      # b, and a rejoining
        assert len(provider.created) == 1
        [row] = _rows(status_session)
        assert (row.account_id, row.resolution) == (a.account_id, 'ticket_closed')

    def test_a_closed_days_items_name_the_old_ticket_next_day(
            self, session, status_session, resource, ctx, provider):
        """F5: the rows resolve on the day the ticket closes; tomorrow's digest still names it."""
        from sam import ExternalTicket
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        session.query(ExternalTicket).filter_by(
            entity_type=sd.ENTITY_TYPE, entity_id=resource.resource_id).one().closed_at = NOW
        session.flush()
        b = _alloc(session, resource, amount=4, changed=NOW - timedelta(days=1))
        _store(status_session, _report(resource, missing=[a, b], day=SEEN))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))

        tomorrow = NOW + timedelta(days=1)
        _store(status_session, _report(resource, missing=[a, b], day=tomorrow), day=tomorrow)
        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1)))
        rd = result.detail['resources'][resource.resource_name]
        assert {i['projcode']: i['prior_ticket'] for i in rd['items']} == {
            a.account.project.projcode: 'FAKE-1', b.account.project.projcode: None}
        assert 'asked before on FAKE-1' in provider.created[1].body

    def test_a_crash_after_filing_never_files_again(
            self, session, status_session, resource, ctx, provider, monkeypatch):
        """F1: the pending row is recovered by its handle; its item is not planned again."""
        from sam.integration.tickets import filing
        real = filing.file_once

        def file_then_die(*a, **kw):
            real(*a, **kw)
            raise RuntimeError('killed after the create')
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        monkeypatch.setattr(filing, 'file_once', file_then_die)
        with pytest.raises(RuntimeError):
            TASKS[NAME].fn(ctx())
        monkeypatch.setattr(filing, 'file_once', real)
        assert [r.status for r in _rows(status_session)] == ['pending']

        for later in (timedelta(hours=1), timedelta(days=1)):
            TASKS[NAME].fn(ctx(when=OCC + later))
        assert len(provider.created) == 1
        assert [(r.status, r.ticket_key) for r in _rows(status_session)] == [('filed', 'FAKE-1')]
        assert not any('quota change since this ticket opened' in t for _, t, _ in provider.comments)

    def test_a_failed_comment_keeps_rows_open_and_retries(
            self, session, status_session, resource, ctx, provider, monkeypatch):
        """F3: a comment that fails is counted, and the next run posts it."""
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        _store(status_session, _report(resource, matched=[a]))
        real = provider.comment

        def boom(*a, **kw):
            raise RuntimeError('desk down')
        monkeypatch.setattr(provider, 'comment', boom)
        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        assert result.partial_failures == 1
        assert [r.status for r in _rows(status_session)] == ['filed']
        monkeypatch.setattr(provider, 'comment', real)
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=2)))
        assert [(r.status, r.resolution) for r in _rows(status_session)] == [('resolved', 'matched')]
        assert any('quota now matches SAM' in t for _, t, _ in provider.comments)

    def test_may_close_re_arms_after_an_addendum(self, session, status_session, resource,
                                                 ctx, provider):
        """F2: "may close" once per item count; never while this run adds to the ticket."""
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        _store(status_session, _report(resource, matched=[a]))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        b = _alloc(session, resource, amount=4, changed=NOW - timedelta(days=1))
        _store(status_session, _report(resource, matched=[a], missing=[b]))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=2)))
        _store(status_session, _report(resource, matched=[a, b]))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=3)))
        texts = [t for _, t, _ in provider.comments]
        closes = [i for i, t in enumerate(texts) if 'may close' in t]
        adds = [i for i, t in enumerate(texts) if 'quota change since this ticket opened' in t]
        assert len(closes) == 2 and closes[0] < adds[0] < closes[1]

    def test_a_superseded_target_is_added_without_may_close(
            self, session, status_session, resource, ctx, provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        a.amount = 12
        session.flush()
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        texts = [t for _, t, _ in provider.comments]
        assert any('changed from 10 TiB' in t for t in texts)
        assert any('quota change since this ticket opened' in t for t in texts)
        assert not any('may close' in t for t in texts)

    def test_each_new_target_is_asked(self, session, status_session, resource, ctx, provider):
        """F4: the comment keys name the target, so 10 -> 12 -> 14 asks for 14."""
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        TASKS[NAME].fn(ctx())
        for hour, amount in ((1, 12), (2, 14)):
            a.amount = amount
            session.flush()
            _store(status_session, _report(resource, missing=[a]))
            TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=hour)))
        rows = [(r.target_tib, r.status) for r in _rows(status_session)]
        assert rows == [(10, 'resolved'), (12, 'resolved'), (14, 'filed')]
        assert sum('quota change since this ticket opened' in t for _, t, _ in provider.comments) == 2

    def test_a_many_item_key_fits_the_ledger_and_suppresses(
            self, session, status_session, resource, ctx, provider):
        """N1: dedup_key is String(128); a clipped key could never be found again."""
        from sam.notify.models import NotificationLog
        assert len(mod.matched_key(10**6, 'RC-123456', [(i, 1000.5) for i in range(60)])) < 128
        allocs = [_alloc(session, resource, amount=2 + n, changed=NOW - timedelta(days=3))
                  for n in range(10)]
        _store(status_session, _report(resource, missing=allocs))
        TASKS[NAME].fn(ctx())
        _store(status_session, _report(resource, matched=allocs))
        TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        key = mod.matched_key(resource.resource_id, 'FAKE-1',
                              [(a.account_id, float(a.amount)) for a in allocs])
        assert session.query(NotificationLog).filter_by(dedup_key=key, status='sent').count() == 1

    def test_a_closed_ticket_resolves_its_rows_without_a_comment(
            self, session, status_session, resource, ctx, provider, monkeypatch):
        """N3: a desk that refuses comments on a closed ticket cannot hold rows open."""
        from sam import ExternalTicket
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        b = _alloc(session, resource, amount=7, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a, b]))
        TASKS[NAME].fn(ctx())
        session.query(ExternalTicket).filter_by(
            entity_type=sd.ENTITY_TYPE, entity_id=resource.resource_id).one().closed_at = NOW
        session.flush()
        noted = len(provider.comments)

        def refuse(*a, **kw):
            raise RuntimeError('ticket is closed')
        monkeypatch.setattr(provider, 'comment', refuse)
        _store(status_session, _report(resource, matched=[a], missing=[b], day=SEEN))
        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(hours=1)))
        assert result.partial_failures == 0
        rows = {r.account_id: (r.status, r.resolution) for r in _rows(status_session)}
        assert rows[a.account_id] == ('resolved', 'matched')
        assert rows[b.account_id] == ('resolved', 'ticket_closed'), 'asked again, never still open'
        assert len(provider.comments) == noted, 'nothing is posted on a closed ticket'

    def _closed_after_the_read(self, session, status_session, resource, ctx):
        """RC-41165: filed one day; the next, read at :05, closed at :21, run at :30."""
        from sam import ExternalTicket
        fixed = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        left = _alloc(session, resource, amount=7, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[fixed, left]))
        TASKS[NAME].fn(ctx())
        read = NOW + timedelta(days=1)
        _store(status_session, _report(resource, missing=[fixed, left], day=read), day=read)
        session.query(ExternalTicket).filter_by(
            entity_type=sd.ENTITY_TYPE, entity_id=resource.resource_id,
        ).one().closed_at = read + timedelta(minutes=16)
        session.flush()
        return fixed, left, read

    def test_a_close_after_the_report_was_read_holds_its_rows(
            self, session, status_session, resource, ctx, provider):
        self._closed_after_the_read(session, status_session, resource, ctx)
        noted = len(provider.comments)
        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1, minutes=25)))
        rd = result.detail['resources'][resource.resource_name]
        assert (rd['file'], rd['resolve'], len(rd['held'])) == (0, [], 2)
        assert {(r.status, r.ticket_key) for r in _rows(status_session)} == {('filed', 'FAKE-1')}
        assert len(provider.created) == 1 and len(provider.comments) == noted

    def test_the_first_report_read_after_the_close_settles_the_rows(
            self, session, status_session, resource, ctx, provider):
        fixed, left, read = self._closed_after_the_read(session, status_session, resource, ctx)
        TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1, minutes=25)))
        fresh = read + timedelta(hours=1)
        _store(status_session, _report(resource, matched=[fixed], missing=[left], day=fresh),
               day=fresh)
        result = TASKS[NAME].fn(ctx(when=OCC + timedelta(days=1, hours=1, minutes=25)))
        assert result.detail['resources'][resource.resource_name]['held'] == []
        rows = {(r.account_id, r.ticket_key): (r.status, r.resolution)
                for r in _rows(status_session)}
        assert rows == {(fixed.account_id, 'FAKE-1'): ('resolved', 'matched'),
                        (left.account_id, 'FAKE-1'): ('resolved', 'ticket_closed'),
                        (left.account_id, 'FAKE-2'): ('filed', None)}
        [_, refiled] = provider.created
        assert 'asked before on FAKE-1' in refiled.body
        assert fixed.account.project.projcode not in refiled.body

    @pytest.mark.parametrize('kind', ['missing', 'stale', 'filtered'])
    def test_in_shadow_a_missing_stale_or_filtered_report_is_detail_only(
            self, session, status_session, resource, ctx, monkeypatch, kind):
        """F6: an unarmed run never fails a Job for want of a usable report."""
        monkeypatch.delenv(mod.ENABLED_ENV, raising=False)
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        old = NOW - timedelta(days=sd.STALE_DAYS + 2)
        if kind == 'stale':
            _store(status_session, _report(resource, missing=[a], day=old), day=old)
        elif kind == 'filtered':
            _store(status_session, {**_report(resource, missing=[a]), 'facilities': ['UNIV']})
        result = TASKS[NAME].fn(ctx())
        rd = result.detail['resources'][resource.resource_name]
        assert result.partial_failures == 0
        assert rd.get('stale') or rd.get('partial')

    def test_a_stale_report_fails_that_resource(self, session, status_session, resource, ctx,
                                                provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        old = NOW - timedelta(days=sd.STALE_DAYS + 2)
        _store(status_session, _report(resource, missing=[a], day=old), day=old)
        result = TASKS[NAME].fn(ctx())
        assert result.partial_failures == 1
        assert result.detail['resources'][resource.resource_name]['stale'] is True
        assert provider.created == []

    def test_a_filtered_report_is_refused(self, session, status_session, resource, ctx,
                                          provider):
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, {**_report(resource, missing=[a]), 'facilities': ['UNIV']})
        result = TASKS[NAME].fn(ctx())
        assert result.partial_failures == 1
        assert result.detail['resources'][resource.resource_name]['partial'] is True
        assert provider.created == []

    def test_a_reason_the_task_does_not_name_still_refuses(
            self, session, status_session, resource, ctx, provider, monkeypatch):
        """Review F3: the gate fails closed on any report_status reason, not a named list."""
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        monkeypatch.setattr(sd, 'report_status',
                            lambda body, today: sd.ReportStatus(snapshot_date='x', reason='unprobed'))
        result = TASKS[NAME].fn(ctx())
        assert result.partial_failures == 1
        assert result.detail['resources'][resource.resource_name]['refused'] == 'unprobed'
        assert 'unprobed report' in result.message and provider.created == []

    def test_armed_without_the_request_type_files_nothing(
            self, session, status_session, resource, ctx, provider, monkeypatch):
        provider.name = 'jira-servicedesk'
        monkeypatch.delenv(mod.REQUEST_TYPE_ENV)
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        with pytest.raises(mod.TicketWritesUnavailable):
            TASKS[NAME].fn(ctx())
        assert provider.created == [] and _rows(status_session) == []

    def test_a_digest_past_the_cap_files_nothing(self, session, status_session, resource, ctx,
                                                 provider, monkeypatch):
        monkeypatch.setenv(mod.MAX_ENV, '1')
        allocs = [_alloc(session, resource, amount=2, changed=NOW - timedelta(days=3))
                  for _ in range(2)]
        _store(status_session, _report(resource, missing=allocs))
        with pytest.raises(mod.DigestTooLarge):
            TASKS[NAME].fn(ctx())
        assert provider.created == [] and _rows(status_session) == []

    def test_a_failed_create_leaves_no_rows(self, session, status_session, resource, ctx,
                                            provider):
        from sam.integration.tickets.base import TicketRejected
        provider.raise_with = TicketRejected('nope', status=400)
        provider.raise_on = ('create',)
        a = _alloc(session, resource, amount=10, changed=NOW - timedelta(days=3))
        _store(status_session, _report(resource, missing=[a]))
        result = TASKS[NAME].fn(ctx())
        assert result.partial_failures == 1
        assert _rows(status_session) == []
