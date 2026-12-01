"""Query-count regression tests for SAM's hot-path functions.

Each test measures the number of SQL queries a function executes and
asserts it stays at or below the baseline recorded in ``baselines.json``.

Run these tests with::

    pytest -m perf -n 0 -v

If a test fails, the assertion message shows the actual count vs. the
baseline. Either fix the regression (N+1 pattern, missing joinedload)
or update ``baselines.json`` if the increase is intentional.

Re-baseline workflow:
    1. Run ``pytest -m perf -n 0 -v``
    2. Update ``baselines.json`` with the new count
    3. Commit both the code change and the updated baseline
"""

from datetime import datetime, timedelta

import pytest

from .conftest import get_baseline

pytestmark = pytest.mark.perf


# ---------------------------------------------------------------------------
# 1. get_user_dashboard_data
# ---------------------------------------------------------------------------

def test_get_user_dashboard_data(session, count_queries, perf_multi_project_user):
    """Query count for the user dashboard — primary target of the ORM perf push."""
    from sam.queries.dashboard import get_user_dashboard_data

    user = perf_multi_project_user
    baseline = get_baseline("get_user_dashboard_data")

    with count_queries() as stats:
        data = get_user_dashboard_data(session, user.user_id)

    assert data is not None, "get_user_dashboard_data returned None"
    assert stats.count <= baseline, (
        f"get_user_dashboard_data query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 2. get_project_dashboard_data
# ---------------------------------------------------------------------------

def test_get_project_dashboard_data(session, count_queries, perf_active_project):
    """Query count for the single-project dashboard path."""
    from sam.queries.dashboard import get_project_dashboard_data

    projcode = perf_active_project.projcode
    baseline = get_baseline("get_project_dashboard_data")

    with count_queries() as stats:
        data = get_project_dashboard_data(session, projcode)

    assert data is not None, f"get_project_dashboard_data returned None for {projcode}"
    assert stats.count <= baseline, (
        f"get_project_dashboard_data query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 3. get_resource_detail_data
# ---------------------------------------------------------------------------

def test_get_resource_detail_data(session, count_queries, perf_active_project, perf_hpc_resource):
    """Query count for the per-resource drilldown route."""
    from sam.queries.dashboard import get_resource_detail_data

    projcode = perf_active_project.projcode
    resource_name = perf_hpc_resource.resource_name
    # Use a 90-day window ending today — covers the common dashboard case
    end_date = datetime.now()
    start_date = end_date - timedelta(days=90)
    baseline = get_baseline("get_resource_detail_data")

    with count_queries() as stats:
        data = get_resource_detail_data(
            session, projcode, resource_name, start_date, end_date,
        )

    # data can be None if project has no allocation on this resource — that's OK,
    # we still care about the query count for the lookup path
    assert stats.count <= baseline, (
        f"get_resource_detail_data query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 4. get_fstree_data
# ---------------------------------------------------------------------------

def test_get_fstree_data(session, count_queries, perf_hpc_resource):
    """Query count for the PBS fairshare tree builder — most expensive single function."""
    from sam.queries.fstree_access import get_fstree_data

    resource_name = perf_hpc_resource.resource_name
    baseline = get_baseline("get_fstree_data")

    with count_queries() as stats:
        data = get_fstree_data(session, resource_name=resource_name)

    assert data is not None, f"get_fstree_data returned None for {resource_name}"
    assert stats.count <= baseline, (
        f"get_fstree_data query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 5. get_allocation_summary
# ---------------------------------------------------------------------------

def test_get_allocation_summary(session, count_queries, perf_hpc_resource):
    """Query count for the allocation summary aggregation."""
    from sam.queries.allocations import get_allocation_summary

    resource_name = perf_hpc_resource.resource_name
    baseline = get_baseline("get_allocation_summary")

    with count_queries() as stats:
        data = get_allocation_summary(session, resource_name=resource_name)

    assert isinstance(data, list), "get_allocation_summary should return a list"
    assert stats.count <= baseline, (
        f"get_allocation_summary query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 6. get_allocation_summary_with_usage
# ---------------------------------------------------------------------------

def test_get_allocation_summary_with_usage(session, count_queries, perf_hpc_resource):
    """Query count for allocation summary + charge joins."""
    from sam.queries.allocations import get_allocation_summary_with_usage

    resource_name = perf_hpc_resource.resource_name
    baseline = get_baseline("get_allocation_summary_with_usage")

    with count_queries() as stats:
        data = get_allocation_summary_with_usage(session, resource_name=resource_name)

    assert isinstance(data, list), "get_allocation_summary_with_usage should return a list"
    assert stats.count <= baseline, (
        f"get_allocation_summary_with_usage query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 7. Project.get_detailed_allocation_usage
# ---------------------------------------------------------------------------

def test_get_detailed_allocation_usage(session, count_queries, perf_active_project):
    """Query count for the Project instance method used in templates."""
    baseline = get_baseline("get_detailed_allocation_usage")

    with count_queries() as stats:
        data = perf_active_project.get_detailed_allocation_usage()

    assert isinstance(data, dict), "get_detailed_allocation_usage should return a dict"
    assert stats.count <= baseline, (
        f"Project.get_detailed_allocation_usage query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 8. get_allocation_summary_with_usage — ALL active resources
# ---------------------------------------------------------------------------

def test_get_allocation_summary_with_usage_all_resources(session, count_queries):
    """Query count for allocation summary with usage across ALL active resources.

    The catastrophic Issue 1 (52,923 queries -> 42) only manifests when
    fetching ALL resources at once — the single-resource test above would
    not catch a regression in the batch bulk-fetch machinery.
    """
    from sam.queries.allocations import get_allocation_summary_with_usage
    from sam.resources.resources import Resource

    active_resources = [
        r.resource_name for r in
        session.query(Resource.resource_name)
        .filter(Resource.is_active)
        .order_by(Resource.resource_name).all()
    ]
    assert len(active_resources) >= 2, "Need multiple active resources to exercise batch path"

    baseline = get_baseline("get_allocation_summary_with_usage_all_resources")

    with count_queries() as stats:
        data = get_allocation_summary_with_usage(
            session, resource_name=active_resources,
        )

    assert isinstance(data, list), "get_allocation_summary_with_usage should return a list"
    assert stats.count <= baseline, (
        f"get_allocation_summary_with_usage (all resources) query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 9. get_project_rolling_usage
# ---------------------------------------------------------------------------

def test_get_project_rolling_usage(session, count_queries, perf_active_project):
    """Query count for rolling-window charge data."""
    from sam.queries.rolling_usage import get_project_rolling_usage

    projcode = perf_active_project.projcode
    baseline = get_baseline("get_project_rolling_usage")

    with count_queries() as stats:
        data = get_project_rolling_usage(session, projcode)

    assert isinstance(data, dict), "get_project_rolling_usage should return a dict"
    assert stats.count <= baseline, (
        f"get_project_rolling_usage query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 10. get_institutions_with_members — full fanout (include_projects=True)
# ---------------------------------------------------------------------------

def test_get_institutions_with_members_include_projects(session, count_queries):
    """Query count for the admin Institutions tab fanout path.

    Exercises the worst-case eager-load chain:
        Institution -> UserInstitution -> User -> (led_projects ∪ admin_projects)
    plus joinedload(Institution.state_prov.country).

    A regression here — e.g. a missing selectinload or a new lazy access
    during the route's chip-building loop — would produce a large N+1 over
    every institution's members.
    """
    from sam.queries.admin import get_institutions_with_members

    baseline = get_baseline("get_institutions_with_members_include_projects")

    with count_queries() as stats:
        data = get_institutions_with_members(session, include_projects=True)
        # Touch the attributes the route iterates so any lazy loads fire
        # inside the counted block, not after.
        for inst in data:
            for ui in inst.users:
                _ = ui.user.username
                _ = list(ui.user.led_projects)
                _ = list(ui.user.admin_projects)

    assert isinstance(data, list), "get_institutions_with_members should return a list"
    assert stats.count <= baseline, (
        f"get_institutions_with_members(include_projects=True) query count regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"Breakdown: {stats.summary()}"
    )


# ---------------------------------------------------------------------------
# Read-model path (READ_MODEL_ENABLED on, table fed) — the live tests above
# keep guarding the fallback.
# ---------------------------------------------------------------------------

def _assert_within(name, stats):
    baseline = get_baseline(name)
    assert stats.count <= baseline, (
        f"{name} query count regression: {stats.count} queries > {baseline} "
        f"baseline. Breakdown: {stats.summary()}"
    )


def test_get_user_dashboard_data_read_model(session, count_queries,
                                            perf_multi_project_user, read_model_on):
    from sam.queries.dashboard import get_user_dashboard_data
    with count_queries() as stats:
        data = get_user_dashboard_data(session, perf_multi_project_user.user_id)
    assert data is not None
    _assert_within("get_user_dashboard_data_read_model", stats)


def test_get_project_dashboard_data_read_model(session, count_queries,
                                               perf_active_project, read_model_on):
    from sam.queries.dashboard import get_project_dashboard_data
    with count_queries() as stats:
        data = get_project_dashboard_data(session, perf_active_project.projcode)
    assert data is not None
    _assert_within("get_project_dashboard_data_read_model", stats)


def test_get_project_dashboard_data_read_model_stale(session, count_queries,
                                                     perf_subtree_project,
                                                     read_model_on_stale):
    """A changed tree is re-projected once: the gate's rows reach the batched
    builder instead of being looked up a second time."""
    from sam.queries.dashboard import get_project_dashboard_data
    with count_queries() as stats:
        data = get_project_dashboard_data(session, perf_subtree_project.projcode)
    assert data is not None
    _assert_within("get_project_dashboard_data_read_model_stale", stats)


def test_get_carveout_frontier_indexed(session, count_queries, perf_subtree_project):
    """The admin tree view's walk over a preloaded account index."""
    from sqlalchemy.orm import selectinload
    from sam.accounting.accounts import Account
    from sam.accounting.allocations import Allocation
    from sam.manage.allocations import get_carveout_frontier
    from sam.projects.projects import Project

    nodes = [perf_subtree_project] + perf_subtree_project.get_descendants()
    ids = [n.project_id for n in nodes]
    session.query(Project).options(selectinload(Project.children)).filter(
        Project.project_id.in_(ids)).all()
    index = {(a.project_id, a.resource_id): a
             for a in session.query(Account).options(selectinload(Account.allocations))
             .filter(Account.project_id.in_(ids), Account.deleted == False)}  # noqa: E712
    parents = [a for (pid, _r), acct in index.items() if pid == perf_subtree_project.project_id
               for a in acct.allocations if not a.deleted and a.parent_allocation_id is None]
    assert parents, 'the subtree project has no dedicated allocation of its own'
    with count_queries() as stats:
        for alloc in parents:
            get_carveout_frontier(session, alloc, account_index=index)
    _assert_within("get_carveout_frontier_indexed", stats)


def test_get_fstree_data_read_model(session, count_queries, perf_hpc_resource,
                                    read_model_on):
    from sam.queries.fstree_access import get_fstree_data
    with count_queries() as stats:
        data = get_fstree_data(session, resource_name=perf_hpc_resource.resource_name)
    assert data is not None
    _assert_within("get_fstree_data_read_model", stats)


def test_get_allocation_summary_with_usage_read_model(session, count_queries,
                                                      perf_hpc_resource, read_model_on):
    from sam.queries.allocations import get_allocation_summary_with_usage
    with count_queries() as stats:
        data = get_allocation_summary_with_usage(
            session, resource_name=perf_hpc_resource.resource_name)
    assert isinstance(data, list)
    _assert_within("get_allocation_summary_with_usage_read_model", stats)


def test_get_allocation_summary_with_usage_all_resources_read_model(
        session, count_queries, read_model_on):
    from sam.queries.allocations import get_allocation_summary_with_usage
    from sam.resources.resources import Resource
    names = [r.resource_name for r in session.query(Resource.resource_name)
             .filter(Resource.is_active).order_by(Resource.resource_name).all()]
    with count_queries() as stats:
        data = get_allocation_summary_with_usage(session, resource_name=names)
    assert isinstance(data, list)
    _assert_within("get_allocation_summary_with_usage_all_resources_read_model", stats)


# ---------------------------------------------------------------------------
# CLI builders (sam-search project / user --list-projects)
# ---------------------------------------------------------------------------

def test_project_get_user_count_is_one_statement(session, count_queries):
    """Flat in members: it was ~5 statements per member, 110 for SCSG0001."""
    from sqlalchemy import func
    from sam import Project
    from sam.accounting.accounts import Account, AccountUser
    project_id = (session.query(Account.project_id)
                  .join(AccountUser, AccountUser.account_id == Account.account_id)
                  .filter(AccountUser.end_date.is_(None))
                  .group_by(Account.project_id)
                  .order_by(func.count(AccountUser.user_id).desc()).limit(1).scalar())
    project = session.get(Project, project_id)
    with count_queries() as stats:
        assert project.get_user_count() > 1
    assert stats.count == 1, f"get_user_count: {stats.summary()}"



def test_project_users_is_flat_in_members(session, count_queries):
    """One membership query plus one batched User load; it was ~5 statements per member."""
    from sqlalchemy import func
    from sam import Project
    from sam.accounting.accounts import Account, AccountUser
    project_id = (session.query(Account.project_id)
                  .join(AccountUser, AccountUser.account_id == Account.account_id)
                  .filter(AccountUser.end_date.is_(None))
                  .group_by(Account.project_id)
                  .order_by(func.count(AccountUser.user_id).desc()).limit(1).scalar())
    project = session.get(Project, project_id)
    session.expire_all()
    with count_queries() as stats:
        members = project.users
    assert len(members) > 20
    _assert_within("project_users", stats)

def test_cli_build_project_core(session, count_queries, perf_active_project):
    from cli.project.builders import build_project_core, build_project_detail
    projcode = perf_active_project.projcode
    session.expire_all()
    from sam import Project
    with count_queries() as stats:
        project = Project.get_by_projcode(session, projcode)
        build_project_core(project)
        build_project_detail(project)
    _assert_within("cli_build_project_core", stats)


def test_cli_build_user_projects(session, count_queries, perf_multi_project_user):
    from cli.user.builders import build_user_projects
    username = perf_multi_project_user.username
    session.expire_all()
    from sam import User
    with count_queries() as stats:
        rows = build_user_projects(User.get_by_username(session, username), inactive=True)
    assert len(rows) > 1
    _assert_within("cli_build_user_projects", stats)


def test_xras_pending_recipients_is_flat_in_projects(session, count_queries):
    """The XRAS card's Notify recipients: lead and admin batched, never two lazy loads a project."""
    from sam import Project
    from sam.queries.xras_activation import get_xras_pending_recipients
    ids = [pid for (pid,) in session.query(Project.project_id)
           .filter(Project.project_admin_user_id.isnot(None),
                   Project.project_admin_user_id != Project.project_lead_user_id)
           .order_by(Project.project_id).limit(40)]
    session.expire_all()
    with count_queries() as stats:
        recipients = get_xras_pending_recipients(session, ids)
    assert len(recipients) == 40
    _assert_within("xras_pending_recipients", stats)


def test_xras_worklist_preflight_is_flat_in_projects(session, count_queries):
    """The Pending Users card validates each failed action; its keyed reads load in batches."""
    import json

    from _paths import TESTS
    from sam import Project
    from sam.accounting.accounts import Account
    from sam.integration.xras import XrasActionLog
    from sam.queries.xras_accounts import records_from_action_log

    actions = TESTS / 'fixtures' / 'xras' / 'actions'
    extension = json.loads((actions / 'extension_ufsu0023_failed.json').read_text())
    new = json.loads((actions / 'new_ncar4227_failed.json').read_text())
    codes = [c for (c,) in session.query(Project.projcode).join(Account)
             .filter(Project.is_active).group_by(Project.projcode)
             .order_by(Project.projcode).limit(25)]

    def post(i, body, number):
        session.add(XrasActionLog(received_time=datetime(2026, 8, 1) + timedelta(minutes=i),
                                  remote_actor='XRAS', status='failed',
                                  action_type=body['actionType'], request_number=number,
                                  raw_payload=json.dumps({**body, 'requestNumber': number})))

    def validate(n):
        for i in range(n):
            post(2 * i, extension, codes[i])
            post(2 * i + 1, new, f'NCAR9{i:03d}')
        session.flush()
        session.expire_all()
        with count_queries() as stats:
            records = records_from_action_log(session, validate=True,
                                              since=datetime(2026, 7, 31),
                                              until=datetime(2026, 8, 2))
        assert len([r for r in records if r.ref.preflight_status]) == 2 * n
        return stats

    small = validate(5)
    session.query(XrasActionLog).filter(XrasActionLog.remote_actor == 'XRAS',
                                        XrasActionLog.received_time >= datetime(2026, 8, 1),
                                        XrasActionLog.received_time < datetime(2026, 8, 2)
                                        ).delete(synchronize_session=False)
    stats = validate(25)
    assert stats.count <= small.count + 5, (
        f"xras_worklist_preflight grows with actions: {small.count} for 10, "
        f"{stats.count} for 50. Breakdown: {stats.summary()}")
    _assert_within("xras_worklist_preflight", stats)


# ---------------------------------------------------------------------------
# "Extend or add": filing an Extension and its Supplement patches the Remediations card
# once, and that patch preflights the line's actions through one lookup memo, so the
# cost is flat in the actions the line already carries (276 statements on dev, 2026-11-21).
# ---------------------------------------------------------------------------

def _derecho_project(engine):
    from sqlalchemy.orm import Session
    from sam.accounting.accounts import Account
    from sam.integration.xras import XrasResourceRepositoryKeyResource
    from sam.projects.projects import Project
    from sam.resources.resources import Resource
    with Session(engine) as s:
        row = (s.query(Project.projcode, Project.project_id,
                       XrasResourceRepositoryKeyResource.resource_repository_key)
               .join(Account, Account.project_id == Project.project_id)
               .join(Resource, Resource.resource_id == Account.resource_id)
               .join(XrasResourceRepositoryKeyResource,
                     XrasResourceRepositoryKeyResource.resource_id == Resource.resource_id)
               .filter(Project.is_active, Resource.resource_name == 'Derecho')
               .order_by(Project.projcode).first())
    if row is None:
        pytest.skip('no active project with a keyed Derecho account in this snapshot')
    return row


def _file_pair(engine, count_queries, monkeypatch, existing):
    """Statements to file an Extension + Supplement onto a line already carrying *existing* actions."""
    import itertools, os
    from datetime import date
    from unittest.mock import MagicMock
    from xras_commit_helpers import tracking_factory, write_result
    from sam.integration.xras import XrasRemediationEvent
    from sam.integration.xras_submission import XrasSubmission
    from sam.manage import xras_submission as flow
    from sam.manage.xras_submission import ActionRequest, ResourceAmount, SamRefs
    from sam.xras.submission_preflight import draft_action

    projcode, project_id, key = _derecho_project(engine)
    ids = itertools.count(950_000_000 + (os.getpid() % 10_000) * 1_000 + existing * 50)
    rid = next(ids)
    common = dict(request_number=projcode, request_id=rid, bundle='perf',
                  sam=SamRefs(project_id=project_id))
    ext = ActionRequest(action_type='Extension', dates=(None, date(2031, 9, 30)),
                        user_comments='perf', **common)
    sup = ActionRequest(action_type='Supplement', user_comments='perf',
                        resources=(ResourceAmount(1, 1000.0),), **common)
    actions = [dict(draft_action(ext if i % 2 else sup), actionId=next(ids),
                    actionStatus='Submitted') for i in range(existing)]
    line = {'requestNumber': projcode, 'requestId': rid, 'requestStatus': 'Approved',
            'requestType': 'New', 'actions': actions,
            'roles': [{'person': {'username': 'pi1'}, 'roles': [{'roleTypeId': 13}]}]}
    reader = MagicMock()
    reader.get_request_family_by_number.return_value = [line]
    reader.get_resources.return_value = [{'resourceId': 1, 'resourceRepositoryKey': key}]
    reader.get_opportunities.return_value = []
    monkeypatch.setattr('sam.integration.xras_api.client.XrasApiClient.from_environment',
                        classmethod(lambda cls, *a, **k: reader))
    monkeypatch.setattr(flow, 'submit_armed', lambda *a, **k: True)

    admin = MagicMock()
    admin.add_action.side_effect = [write_result('add_action', extra={'action_id': next(ids)})
                                    for _ in range(2)]
    for op in ('set_action_dates', 'update_resource_amount', 'submit_action'):
        getattr(admin, op).return_value = write_result(op)
    with tracking_factory(engine, XrasSubmission, XrasRemediationEvent) as factory:
        with count_queries() as stats:
            outcomes = flow.request_actions(factory, [ext, sup], actor='pi1', xa_user='pi1',
                                            eula=('a' * 40, datetime(2026, 11, 21)),
                                            client=admin)
    assert [o.state for o in outcomes] == ['submitted', 'submitted']
    return stats


def test_xras_more_submit_pair_is_flat_in_line_actions(engine, count_queries, monkeypatch):
    small = _file_pair(engine, count_queries, monkeypatch, existing=2)
    stats = _file_pair(engine, count_queries, monkeypatch, existing=8)
    tables = {t: (len(small.by_table.get(t, ())), len(v)) for t, v in stats.by_table.items()}
    assert stats.count <= small.count + 5, (
        f"xras_more_submit_pair grows with the line: {small.count} for 2 actions, "
        f"{stats.count} for 8. Per table (2, 8): {tables}")
    _assert_within("xras_more_submit_pair", stats)


# ---------------------------------------------------------------------------
# Expiration notices: one usage build and one roster load for every expiring
# project, so the count is flat in projects (5,068 statements on a 229-project
# end-date cluster when each project loaded its own).
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def _expiring_window_start(engine):
    """The start of the 40-day notice window ending on the snapshot's busiest end date."""
    from datetime import datetime, timedelta
    from sqlalchemy import text as _text
    from sqlalchemy.orm import sessionmaker

    Session = sessionmaker(bind=engine, autoflush=False, future=True)
    with Session() as s:
        row = s.execute(_text("""
            SELECT al.end_date FROM allocation al
            JOIN account a ON a.account_id = al.account_id
            WHERE al.deleted = FALSE AND al.end_date IS NOT NULL
            GROUP BY al.end_date
            ORDER BY COUNT(DISTINCT a.project_id) DESC, al.end_date DESC LIMIT 1
        """)).first()
    assert row is not None, "snapshot has no allocation with an end date"
    return datetime.combine(row[0].date(), datetime.min.time()) - timedelta(days=39)


def _notices(session, count_queries, start):
    from datetime import timedelta
    from sam.queries.expiration_notices import MILESTONES, build_expiration_messages
    from sam.queries.expirations import get_all_expiring_allocations
    rows = get_all_expiring_allocations(session, start_date=start, end_date=start + timedelta(days=40),
                                        facility_names=['UNIV', 'WNA'], now=start)
    assert len({p.project_id for p, *_ in rows}) >= 10, 'the window holds too few projects to pin'
    with count_queries() as stats:
        messages = build_expiration_messages(rows, requested_by='perf', milestone=MILESTONES[0])
    assert messages
    return stats


def test_build_expiration_messages(session, count_queries, _expiring_window_start):
    _assert_within("build_expiration_messages",
                   _notices(session, count_queries, _expiring_window_start))


def test_build_expiration_messages_read_model(session, count_queries, _expiring_window_start,
                                              read_model_on):
    from .test_route_query_counts import _lookups
    with _lookups() as seen:
        stats = _notices(session, count_queries, _expiring_window_start)
    assert len(seen) == 1, f'one gate lookup for every project, saw {len(seen)}'
    _assert_within("build_expiration_messages_read_model", stats)


def test_storage_drift_derive_is_flat_in_items(session, count_queries):
    """A report's drift items re-checked live: account, project, lead, facility and earlier
    allocations batched. It was ~6 statements an item (lazy chain plus one look-back each)."""
    from sam.accounting.allocations import Allocation
    from sam.queries.storage_drift import derive
    allocs = (session.query(Allocation).filter(Allocation.is_active,
                                               Allocation.parent_allocation_id.is_(None))
              .order_by(Allocation.allocation_id.desc()).limit(40).all())
    assert len(allocs) == 40

    def report(rows):
        return {'resource': 'Campaign_Store', 'categories': {'allocation_without_quota': [
            {'projcode': a.account.project.projcode, 'allocation_id': a.allocation_id,
             'sam_tib': float(a.amount), 'directories': []} for a in rows]}}
    counts = []
    for rows in (allocs[:5], allocs):
        body = report(rows)
        session.expire_all()
        with count_queries() as stats:
            items = derive(session, body)
        assert len(items) == len(rows)
        counts.append(stats)
    assert counts[0].count == counts[1].count, 'derive grows with the item count'
    _assert_within("storage_drift_derive", counts[1])
