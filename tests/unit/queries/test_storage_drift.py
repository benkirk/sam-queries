"""`sam.queries.storage_drift`: the action, the report gate, the plan and the loader."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from factories import make_account, make_allocation, make_project, make_resource, next_seq
from factories.projects import make_allocation_transaction
from factories.tickets import make_external_ticket

from sam.queries import storage_drift as sd


def _item(account_id, target, state='ticket', facility='UNIV', category='quota_mismatch',
          shape='single', quota_tib=None):
    return sd.DriftItem(resource='R', category=category, projcode=f'P{account_id}',
                        state=state, facility=facility, account_id=account_id,
                        target_tib=target, shape=shape, quota_tib=quota_tib)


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

    @pytest.mark.parametrize('snap,want', [
        ('2026-12-04T11:05:10', datetime(2026, 12, 4, 11, 5, 10)),
        ('2026-12-04T18:05:10+00:00', datetime(2026, 12, 4, 11, 5, 10)),   # an instant, as MST
        (None, None), ('Fri Dec  4 11:05:10 MST 2026', None)])
    def test_read_at_is_naive_mountain_or_none(self, snap, want):
        assert sd.ReportStatus(snapshot_date=snap).read_at == want

    def test_stale_wins_over_filtered(self):
        status = sd.report_status({'snapshot_date': '2026-11-01T05:05:00',
                                   'facilities': ['UNIV']}, TODAY)
        assert status.reason == 'stale' and status.filtered is not None


def _row(account_id, target, ticket='RC-1', projcode='UX0001', category='quota_mismatch',
         shape='single', quota_tib=None):
    return SimpleNamespace(account_id=account_id, target_tib=target, ticket_key=ticket,
                           projcode=projcode, category=category, shape=shape,
                           quota_tib=quota_tib)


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

    def test_this_runs_prior_wins_over_the_stored_one(self):
        plan = sd.plan_resource([_item(1, 7.0), _item(2, 5.0)], [_row(1, 5.0, ticket='RC-5')],
                                closed_tickets=set(), matched_projcodes=set(), scope=frozenset(),
                                prior={1: 'RC-OLD', 2: 'RC-2'})
        assert plan.prior == {1: 'RC-5', 2: 'RC-2'}

    def test_tickets_name_open_keys_only(self):
        """A closed or superseded ticket is never shown as open; a mid-filing row is pending."""
        rows = [_row(1, 5.0, ticket='RC-1'), _row(2, 5.0, ticket='RC-2'),
                _row(3, 5.0, ticket='RC-3'), _row(4, 5.0, ticket='RC-4')]
        items = [_item(1, 5.0), _item(2, 8.0), _item(3, 5.0), _item(4, 9.0, state='changed'),
                 _item(5, 5.0)]
        plan = sd.plan_resource(items, rows, closed_tickets={'RC-3', 'RC-4'},
                                matched_projcodes=set(), scope=frozenset(), pending={5})
        assert plan.tickets == {1: 'RC-1', 5: 'pending'}


    def test_a_closed_ticket_the_report_predates_holds_its_rows(self):
        """RC-41165: closed at 11:21, judged at 11:30 on the 11:05 read, re-filed as RC-41183."""
        rows = [_row(1, 5.0, ticket='RC-9'), _row(2, 5.0, ticket='RC-9', projcode='UFIXED')]
        plan = sd.plan_resource([_item(1, 5.0)], rows, closed_tickets={'RC-9'},
                                matched_projcodes={'UFIXED'}, scope=frozenset(),
                                held={'RC-9'})
        assert [r.account_id for r in plan.keep] == [1] and plan.held == plan.keep
        assert (plan.file, plan.prior, plan.tickets) == ([], {}, {})
        assert [(r.account_id, why) for r, why in plan.resolve] == [(2, 'matched')]


CLOSE = datetime(2026, 12, 4, 11, 30)


class TestUnseenCloses:

    @pytest.mark.parametrize('read_at,held', [
        (datetime(2026, 12, 4, 11, 5), {'RC-1'}),
        (CLOSE, {'RC-1'}),                       # a tie is not proof the read saw the close
        (datetime(2026, 12, 4, 12, 5), set()),
        (None, set()),                           # no date: today's behavior, never a hold
    ])
    def test_a_close_is_held_until_a_read_after_it(self, read_at, held):
        assert sd.unseen_closes({'RC-1': CLOSE, 'RC-2': None}, read_at) == held


class TestStillOpenLines:

    def test_a_row_reads_at_this_reports_category_and_quota(self):
        """Filed as a create, since created too small and aged into review: an adjust now."""
        row = _row(1, 3.0, category='allocation_without_quota', quota_tib=0.0)
        now = _item(1, 3.0, state='review', quota_tib=1.0)
        assert sd.still_open_lines([row], [now]) == ['- UX0001: set 3 TiB (now 1)']

    def test_a_hidden_fileset_on_the_same_account_never_supplies_the_quota(self):
        """A restore item carries its covering allocation's account and one fileset's limit."""
        split = _item(1, 100.0, shape='subtree', quota_tib=80.0)
        hidden = _item(1, 100.0, state='hidden_active', category='hidden_while_active',
                       quota_tib=20.0)
        assert sd.still_open_lines([_row(1, 100.0, shape='subtree')], [split, hidden]) == [
            '- UX0001: set 100 TiB total (now 80)']

    def test_a_row_sam_changed_since_the_report_is_listed_without_its_old_target(self):
        """Raised 15 -> 20 after the lane's read: asking for 15 again costs HSG a second pass."""
        rows = [_row(1, 15.0, quota_tib=5.0), _row(2, 8.0, projcode='UX0002')]
        items = [_item(1, 20.0, state='changed', quota_tib=5.0), _item(2, 8.0, quota_tib=4.0)]
        assert sd.still_open_lines(rows, items) == [
            '- UX0001: changed in SAM since this quota report; an update follows',
            '- UX0002: set 8 TiB (now 4)']


class TestTheLever:

    @pytest.mark.parametrize('raw,want', [
        ('', frozenset()), (' univ , WNA,', frozenset({'UNIV', 'WNA'}))])
    def test_the_facility_lever(self, monkeypatch, raw, want):
        monkeypatch.setenv(sd.FACILITIES_ENV, raw)
        assert sd.automation_facilities() == want


# ---------------------------------------------------------------- the loader

NOW = datetime.now().replace(microsecond=0)


@pytest.fixture
def resource(session, monkeypatch):
    res = make_resource(session, resource_name=next_seq('SDRES'))
    monkeypatch.setattr(sd, 'TRUSTED_SOURCES', {res.resource_name: 'glade-json'})
    return res


def _missing_quota(session, resource, *, days_ago=5, amount=10):
    account = make_account(session, project=make_project(session), resource=resource)
    alloc = make_allocation(session, account=account, amount=amount,
                            start_date=NOW - timedelta(days=days_ago),
                            end_date=NOW + timedelta(days=200))
    make_allocation_transaction(session, allocation=alloc, transaction_type='NEW',
                                transaction_amount=amount,
                                creation_time=NOW - timedelta(days=days_ago))
    return alloc


def _store(status_session, resource, allocs, *, day=NOW):
    from system_status.queries.quota_reports import upsert_report
    body = {'kind': 'quota_reconcile', 'resource': resource.resource_name,
            'source_key': 'glade-json', 'snapshot_date': day.isoformat(),
            'categories': {'allocation_without_quota': [
                {'projcode': a.account.project.projcode, 'allocation_id': a.allocation_id,
                 'sam_tib': float(a.amount), 'directories': []} for a in allocs]}}
    body['counts'] = {k: len(v) for k, v in body['categories'].items()}
    upsert_report(status_session, {**body, 'snapshot_date': day}, body)
    status_session.commit()


def _filed(status_session, resource, alloc, ticket, status='filed'):
    from system_status.models import QuotaDriftItem
    status_session.add(QuotaDriftItem(
        resource=resource.resource_name, account_id=alloc.account_id,
        projcode=alloc.account.project.projcode, category='allocation_without_quota',
        target_tib=float(alloc.amount), status=status, ticket_key=ticket,
        first_seen=NOW, last_seen=NOW))
    status_session.commit()


class TestTheLoader:

    def test_no_report_is_missing_with_nothing_derived(self, session, status_session, resource):
        [drift] = sd.load_all(session, status_session, now=NOW)
        assert (drift.resource, drift.status.reason, drift.items) == (
            resource.resource_name, 'missing', [])
        assert drift.resource_id == resource.resource_id and drift.plan.file == []

    def test_a_stored_report_carries_items_rows_and_ticket_state(
            self, session, status_session, resource):
        on_open, on_closed, new, mid = (_missing_quota(session, resource) for _ in range(4))
        _store(status_session, resource, [on_open, on_closed, new, mid])
        _filed(status_session, resource, on_open, 'RC-1')
        _filed(status_session, resource, on_closed, 'RC-2')
        _filed(status_session, resource, mid, 'SAM-SQ-1-20261201', status='pending')
        make_external_ticket(session, entity_type=sd.ENTITY_TYPE, entity_id=resource.resource_id,
                             ticket_key='RC-2', closed=True, when=NOW - timedelta(hours=1))
        drift = sd.load_resource(session, status_session, resource.resource_name, now=NOW)
        assert drift.status.reason is None and drift.report is not None
        assert {i.state for i in drift.items} == {'ticket'}
        assert drift.closed == {'RC-2': NOW - timedelta(hours=1)} and drift.plan.held == []
        assert [(r.account_id, why) for r, why in drift.plan.resolve] == [
            (on_closed.account_id, 'ticket_closed')]
        assert drift.plan.tickets == {on_open.account_id: 'RC-1', mid.account_id: 'pending'}
        assert {i.account_id for i in drift.plan.file} == {on_closed.account_id, new.account_id}

    def test_the_prior_key_is_the_latest_resolution_when_it_was_asked_again(
            self, session, status_session, resource):
        from system_status.models import QuotaDriftItem
        from system_status.queries.quota_reports import prior_tickets
        from system_status.queries.quota_reports import PRIOR_DAYS
        a, b, c, d = (_missing_quota(session, resource) for _ in range(4))
        old = -24 * (PRIOR_DAYS + 1)
        for alloc, ticket, why, hours in ((a, 'RC-1', 'superseded', 1), (a, 'RC-2', 'ticket_closed', 2),
                                          (b, 'RC-3', 'ticket_closed', 1), (b, 'RC-4', 'matched', 2),
                                          (c, 'RC-5', 'cleared', 1), (d, 'RC-6', 'ticket_closed', old)):
            status_session.add(QuotaDriftItem(
                resource=resource.resource_name, account_id=alloc.account_id,
                projcode='P', category='allocation_without_quota', target_tib=1.0,
                status='resolved', resolution=why, ticket_key=ticket, first_seen=NOW,
                last_seen=NOW, resolved_at=NOW + timedelta(hours=hours)))
        status_session.commit()
        assert prior_tickets(status_session, resource.resource_name) == {a.account_id: 'RC-2'}
        _store(status_session, resource, [a, b])
        drift = sd.load_resource(session, status_session, resource.resource_name, now=NOW)
        assert drift.plan.prior == {a.account_id: 'RC-2'}

    def test_the_scope_limits_the_plan_only(self, session, status_session, resource):
        alloc = _missing_quota(session, resource)
        _store(status_session, resource, [alloc])
        drift = sd.load_resource(session, status_session, resource.resource_name, now=NOW,
                                 scope=frozenset({'NO_SUCH'}))
        assert len(drift.items) == 1 and drift.plan.file == []

    def test_a_stale_report_is_still_derived(self, session, status_session, resource):
        alloc = _missing_quota(session, resource)
        _store(status_session, resource, [alloc], day=NOW - timedelta(days=sd.STALE_DAYS + 2))
        drift = sd.load_resource(session, status_session, resource.resource_name, now=NOW)
        assert drift.status.reason == 'stale' and len(drift.items) == 1

    def test_a_report_body_alone_has_no_ticket_state(self, session, resource):
        alloc = _missing_quota(session, resource)
        body = {'resource': resource.resource_name, 'source_key': 'glade-json',
                'snapshot_date': NOW.isoformat(),
                'categories': {'allocation_without_quota': [
                    {'projcode': alloc.account.project.projcode,
                     'allocation_id': alloc.allocation_id, 'sam_tib': 10.0, 'directories': []}]}}
        drift = sd.drift_from_body(session, body, now=NOW)
        assert (drift.source, drift.status.reason, len(drift.items)) == ('glade-json', None, 1)
        assert drift.open_rows == [] and drift.plan.tickets == {}


# ---------------------------------------------------------------- hidden filesets

def _expiry(projcode, days, dirs=..., limit_tib=2.0):
    raw = {'projcode': projcode, 'facility': 'UNIV', 'path': f'/gpfs/csfs1/univ/{projcode.lower()}',
           'limit_bytes': int(limit_tib * 1024 ** 4), 'usage_bytes': 1024 ** 4, 'files': 12,
           'last_end_date': (NOW - timedelta(days=days)).isoformat()}
    if dirs is not ...:
        raw['expired_dirs'] = dirs
    return raw


def _hidden_active(alloc, dirs=('.expired-2026-10-15',)):
    projcode = alloc.account.project.projcode
    return {'projcode': projcode, 'facility': 'UNIV', 'path': f'/gpfs/csfs1/univ/{projcode.lower()}',
            'limit_bytes': 1024 ** 4, 'usage_bytes': 1024 ** 4 // 2, 'files': 5,
            'expired_dirs': list(dirs), 'allocation_id': alloc.allocation_id,
            'account_id': alloc.account_id, 'allocation_projcode': projcode}


class TestHiddenFilesets:

    def test_the_probe_answer_sets_state_and_action(self, session):
        report = {'resource': 'R', 'categories': {'quota_after_expiry': [
            _expiry('UHID0001', 200, ['.expired-2026-03-26', '.expired-2026-10-15', '.expired-x']),
            _expiry('UHID0002', 30, ['.expired-2026-10-15']),
            _expiry('UPLN0001', 200, []),
            _expiry('UUNR0001', 200, None),
            _expiry('UOLD0001', 200),
            _expiry('UGRC0001', 30, [])]}}
        by = {i.projcode: i for i in sd.derive(session, report, now=NOW)}
        assert {p: (i.state, i.hidden, i.action) for p, i in by.items()} == {
            'UHID0001': ('hidden', True, None), 'UHID0002': ('hidden', True, None),
            'UPLN0001': ('past_grace', False, 'expire'),
            'UUNR0001': ('past_grace', None, None), 'UOLD0001': ('past_grace', None, None),
            'UGRC0001': ('in_grace', False, None)}
        assert by['UHID0001'].hidden_on == date(2026, 10, 15)
        assert (by['UPLN0001'].usage_tib, by['UPLN0001'].files) == (1.0, 12)
        assert by['UHID0001'].as_dict()['hidden_on'] == '2026-10-15'

    def test_a_project_renewed_since_the_report_is_neither_expire_nor_hidden(
            self, session, resource):
        """Review F1: the expiry lists re-check live SAM, as the ticket and restore items do."""
        plain = _missing_quota(session, resource).account.project.projcode
        hid = _missing_quota(session, resource).account.project.projcode
        report = {'resource': resource.resource_name, 'categories': {'quota_after_expiry': [
            _expiry(plain, 200, []), _expiry(hid, 200, ['.expired-2026-10-15']),
            _expiry('UGONE001', 200, [])]}}
        by = {i.projcode: i for i in sd.derive(session, report, now=NOW)}
        assert {p: (i.state, i.action) for p, i in by.items()} == {
            plain: ('changed', None), hid: ('changed', None), 'UGONE001': ('past_grace', 'expire')}

    def test_an_active_projects_hidden_fileset_is_restore(self, session, resource):
        alloc = _missing_quota(session, resource, amount=10)
        [item] = sd.derive(session, {'resource': 'R', 'categories': {
            'hidden_while_active': [_hidden_active(alloc)]}}, now=NOW)
        assert (item.state, item.action, item.target_tib) == ('hidden_active', 'restore', 10.0)
        assert (item.account_id, item.lead) == (alloc.account_id,
                                                alloc.account.project.lead.username)
        assert (item.hidden, item.hidden_on, item.quota_tib) == (True, date(2026, 10, 15), 1.0)

    def test_an_allocation_ended_since_the_report_is_changed(self, session, resource):
        alloc = _missing_quota(session, resource)
        alloc.end_date = NOW - timedelta(days=1)
        session.flush()
        [item] = sd.derive(session, {'resource': 'R', 'categories': {
            'hidden_while_active': [_hidden_active(alloc)]}}, now=NOW)
        assert (item.state, item.action) == ('changed', None)

    def test_hidden_items_never_reach_the_digest_plan(self, session, resource):
        alloc = _missing_quota(session, resource)
        items = sd.derive(session, {'resource': 'R', 'categories': {
            'hidden_while_active': [_hidden_active(alloc)],
            'quota_after_expiry': [_expiry('UPLN0001', 200, [])]}}, now=NOW)
        plan = sd.plan_resource(items, [], closed_tickets=set(), matched_projcodes=set(),
                                scope=frozenset())
        assert plan.file == []


class TestBuildActions:

    def test_ticket_items_carry_open_and_prior_keys(self):
        status = sd.report_status({'snapshot_date': NOW.isoformat()}, NOW.date())
        items = [_item(1, 5.0), _item(2, 7.0, category='allocation_without_quota'),
                 _item(3, 9.0, shape='subtree'), _item(4, 3.0, state='review'),
                 _item(5, 4.0, facility='NCAR')]
        plan = sd.ResourcePlan(tickets={1: 'RC-1', 2: 'pending'}, prior={2: 'RC-0'})
        drift = sd.ResourceDrift(resource='R', source='s', status=status, body={}, items=items,
                                 plan=plan)
        data = sd.build_actions([drift], frozenset({'UNIV'}), facility_source='request', now=NOW)
        [r] = data['resources']
        assert [(a['action'], a['projcode'], a['ticket'], a['prior_ticket']) for a in r['actions']] == [
            ('create', 'P2', None, 'RC-0'), ('adjust', 'P1', 'RC-1', None), ('split', 'P3', None, None)]
        assert r['counts'] == {'create': 1, 'adjust': 1, 'split': 1, 'expire': 0, 'restore': 0,
                               'hidden': 0, 'unverified': 0}
        assert (data['facilities'], data['facility_source']) == (['UNIV'], 'request')


class TestTheDigestContext:
    """The ticket template's context: two-place TiB and whole days, on the sample's keys."""

    def _context(self, **kw):
        item = sd.DriftItem(
            resource='R', category='quota_mismatch', state='ticket', projcode='UX0001',
            facility='UNIV', account_id=7, shape='single', sam_tib=9.0, quota_tib=4.0049,
            target_tib=10.004, held_since=datetime(2026, 11, 10, 14, 30),
            change_comment='  XRAS Supplement ', end_date=datetime(2027, 2, 28, 23, 59, 59),
            lead='jlead',
            filesets=[{'path': '/gpfs/x', 'projcode': 'UX0001', 'limit_tib': 3.14159}])
        report = SimpleNamespace(report_date=date(2026, 12, 1),
                                 snapshot_date=datetime(2026, 12, 1, 1, 5, 10))
        return sd.digest_context('R', report, [item], {7: 'RC-9'}, **kw)

    def test_one_item_exactly(self):
        assert self._context() == {
            'resource': 'R', 'addendum': False, 'report_date': '2026-12-01',
            'snapshot_date': '2026-12-01 01:05:10',
            'items': [{
                'projcode': 'UX0001', 'facility': 'UNIV', 'lead': 'jlead',
                'category': 'quota_mismatch', 'shape': 'single', 'action': 'adjust',
                'sam_tib': 10.0, 'quota_tib': 4.0, 'changed': '2026-11-10',
                'comment': 'XRAS Supplement', 'end_date': '2027-02-28',
                'filesets': [{'path': '/gpfs/x', 'projcode': 'UX0001', 'limit_tib': 3.14}],
                'prior_ticket': 'RC-9'}]}
        assert self._context(addendum=True)['addendum'] is True

    def test_its_keys_are_the_samples(self):
        from sam.notify.samples import sample_context
        built, sample = self._context(), sample_context('storage_quota_ticket')
        assert set(built) == set(sample)
        assert set(built['items'][0]) == set(sample['items'][0])
        assert set(built['items'][0]['filesets'][0]) == set(sample['items'][0]['filesets'][0])
