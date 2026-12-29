"""Route-level query count regression tests.

These tests hit actual Flask routes via ``auth_client.get(...)`` and count
ALL SQL queries through the full stack — data fetch, template rendering,
and JSON serialization.  This catches lazy-load regressions that only
surface during ``render_template()`` or ``jsonify()`` traversal, which
are invisible to the function-level tests in ``test_query_counts.py``.

Each test mirrors one of the profiling scripts in ``utils/profiling/``:

    test_user_dashboard_route       <- profile_user_dashboard.py  (Issues 5, 6)
    test_allocations_index_route    <- profile_allocations.py     (always-on usage, Issue 1)
    test_admin_orgs_card_route      <- profile_admin_orgs.py      (Issue 7)
    test_fstree_api_route           <- production 5min cache       (expensive API)

Run::

    pytest -m perf -n 0 -v
    make perf
"""

import pytest

from .conftest import get_baseline

pytestmark = pytest.mark.perf


# ---------------------------------------------------------------------------
# 1. User dashboard — GET /user/accounts
# ---------------------------------------------------------------------------

def test_user_dashboard_route(auth_client, route_count_queries):
    """Full-stack query count for the user dashboard (My Accounts page).

    Catches cascade-suppression regressions (Issues 5, 6) that would
    cause lazy loads during template rendering — invisible to
    function-level tests.
    """
    baseline = get_baseline("user_dashboard_route")

    with route_count_queries() as stats:
        response = auth_client.get('/user/accounts')

    assert response.status_code == 200, (
        f"GET /user/accounts returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"User dashboard route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 2. Allocations index — GET /allocations/projects
# ---------------------------------------------------------------------------

def test_allocations_index_route(auth_client, route_count_queries):
    """Full-stack query count for the allocations dashboard.

    Also the critical regression test for Issue 1 — the scenario that
    produced 52,923 queries before the bulk-fetch fix. Exercises
    ``get_allocation_summary_with_usage()`` with ALL active resources,
    ``_aggregate_usage_to_total()``, and chart generation through the
    full route.
    """
    baseline = get_baseline("allocations_index_route")

    with route_count_queries() as stats:
        response = auth_client.get('/allocations/projects')

    assert response.status_code == 200, (
        f"GET /allocations/projects returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Allocations index route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 4. Admin organizations card ��� GET /admin/htmx/organizations-card
# ---------------------------------------------------------------------------

def test_admin_orgs_card_route(auth_client, route_count_queries):
    """Full-stack query count for the organizations card fragment.

    Catches cascade-suppression regressions (Issue 7) — lazy loads
    during template rendering of the deep Organization -> Institution ->
    User relationship tree.
    """
    baseline = get_baseline("admin_orgs_card_route")

    with route_count_queries() as stats:
        response = auth_client.get('/admin/htmx/organizations-card')

    assert response.status_code == 200, (
        f"GET /admin/htmx/organizations-card returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Admin orgs card route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 5. Admin institutions fragment (default) — GET /admin/htmx/institutions-fragment
# ---------------------------------------------------------------------------

def test_admin_institutions_default_route(auth_client, route_count_queries):
    """Full-stack query count for the Institutions tab fragment (default view).

    U&P toggle OFF — the route should only load Institution rows with
    joinedload(state_prov.country), plus the type tree and country
    dropdown.  The ``users`` relationship must stay lazy and untouched.
    """
    baseline = get_baseline("admin_institutions_default_route")

    with route_count_queries() as stats:
        response = auth_client.get('/admin/htmx/institutions-fragment')

    assert response.status_code == 200, (
        f"GET /admin/htmx/institutions-fragment returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Admin institutions default route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 6. Admin institutions fragment (U&P on) — GET /admin/htmx/institutions-fragment
#    ?show_users_projects=1
# ---------------------------------------------------------------------------

def test_admin_institutions_users_projects_route(auth_client, route_count_queries):
    """Full-stack query count for the Institutions tab with U&P fanout enabled.

    ``show_users_projects=1`` enables the 4-level eager-load chain
    (Institution -> UserInstitution -> User -> led_projects ∪ admin_projects)
    and the per-institution chip-building loop that iterates every user's
    project relationships.  A template or route change that accesses an
    un-eager-loaded attribute here becomes a per-user N+1 across the
    entire institution graph.
    """
    baseline = get_baseline("admin_institutions_users_projects_route")

    with route_count_queries() as stats:
        response = auth_client.get(
            '/admin/htmx/institutions-fragment?show_users_projects=1'
        )

    assert response.status_code == 200, (
        f"GET /admin/htmx/institutions-fragment?show_users_projects=1 "
        f"returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Admin institutions U&P route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 7. Fstree API — GET /api/v1/fstree_access/
# ---------------------------------------------------------------------------

def test_fstree_api_route(auth_client, route_count_queries):
    """Full-stack query count for the fstree API (all resources).

    This endpoint is cached for 5 minutes in production because it's
    expensive — builds the complete fairshare tree and serializes the
    nested facility -> allocationType -> project -> resource -> user
    structure to JSON.  Lazy loads during jsonify() traversal would
    be invisible to the function-level ``test_get_fstree_data``.
    """
    baseline = get_baseline("fstree_api_route")

    with route_count_queries() as stats:
        response = auth_client.get('/api/v1/fstree_access/')

    assert response.status_code == 200, (
        f"GET /api/v1/fstree_access/ returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Fstree API route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 8. Project detail API — GET /api/v1/projects/<projcode>
# ---------------------------------------------------------------------------

def test_project_detail_api_route(app, auth_client, route_count_queries):
    """Full-stack query count for the project detail API.

    Guards the contract graph. ``ProjectSchema.contracts`` serializes through
    ``ContractSummarySchema``, which flattens four relationships per contract
    (source, PI, monitor, program) — left lazy that is an N+1 during
    ``jsonify()`` traversal, invisible to any function-level test.

    Deliberately runs against the project carrying the *most* contracts, so
    the count reflects the worst case rather than the common 1-contract one.
    """
    from sqlalchemy import func

    from webapp.extensions import db
    from sam.projects.contracts import ProjectContract
    from sam.projects.projects import Project

    baseline = get_baseline("project_detail_api_route")

    with app.app_context():
        row = (db.session.query(ProjectContract.project_id)
               .group_by(ProjectContract.project_id)
               .order_by(func.count().desc())
               .first())
        if row is None:
            pytest.skip("snapshot has no project with a linked contract")
        projcode = db.session.get(Project, row[0]).projcode

    with route_count_queries() as stats:
        response = auth_client.get(f'/api/v1/projects/{projcode}')

    assert response.status_code == 200, (
        f"GET /api/v1/projects/{projcode} returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Project detail API route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 9. Admin contracts table — GET /admin/htmx/contracts-table
# ---------------------------------------------------------------------------

def test_admin_contracts_table_route(auth_client, route_count_queries):
    """Full-stack query count for the contracts table fragment.

    This is where the ~2,200-row contract load lives since it moved off the
    Organizations card. `get_contracts_with_pi` selectin-loads PI, monitor and
    program with lazyload guards on user accounts/emails; without a baseline
    here, a regression in those guards would be invisible — `make perf` only
    catches routes that have one.
    """
    baseline = get_baseline("admin_contracts_table_route")

    with route_count_queries() as stats:
        response = auth_client.get('/admin/htmx/contracts-table?active_only=1')

    assert response.status_code == 200, (
        f"GET /admin/htmx/contracts-table returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Admin contracts table route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


# ---------------------------------------------------------------------------
# 10. Admin expirations (Recently Expired) — GET /admin/expirations?view=expired
# ---------------------------------------------------------------------------

def test_admin_expirations_expired_route(auth_client, route_count_queries):
    """Full-stack query count for the Recently Expired card view.

    `_build_expiration_project_data` renders one card per expired project.
    It once called `get_project_dashboard_data` per project (~45 charge-summary
    queries each) — a per-project N+1 across the whole expired set. It now uses
    the batched `get_projects_dashboard_data`; without a baseline here that N+1
    could silently return. Same builder feeds the Upcoming view and the
    deactivate-expired re-render.
    """
    baseline = get_baseline("admin_expirations_expired_route")

    with route_count_queries() as stats:
        response = auth_client.get('/admin/expirations?view=expired')

    assert response.status_code == 200, (
        f"GET /admin/expirations?view=expired returned {response.status_code}"
    )
    assert stats.count <= baseline, (
        f"Admin expirations route query regression: "
        f"{stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


def test_admin_expirations_abandoned_route(auth_client, route_count_queries):
    """Abandoned Users: one bulk active-projcode query, not ``Project.users`` per expired project."""
    _route_within("admin_expirations_abandoned_route", auth_client, route_count_queries,
                  '/admin/expirations?view=abandoned')


# ---------------------------------------------------------------------------
# Read-model path (READ_MODEL_ENABLED on, table fed and committed)
# ---------------------------------------------------------------------------

def _route_within(name, auth_client, route_count_queries, url):
    baseline = get_baseline(name)
    with route_count_queries() as stats:
        response = auth_client.get(url)
    assert response.status_code == 200, f"GET {url} returned {response.status_code}"
    assert stats.count <= baseline, (
        f"{name} query regression: {stats.count} queries > {baseline} baseline. "
        f"{stats.summary()}"
    )


def test_user_dashboard_route_read_model(auth_client, route_count_queries,
                                         read_model_on_committed):
    _route_within("user_dashboard_route_read_model", auth_client,
                  route_count_queries, '/user/accounts')


def test_allocations_index_route_read_model(auth_client, route_count_queries,
                                            read_model_on_committed):
    _route_within("allocations_index_route_read_model", auth_client,
                  route_count_queries, '/allocations/projects')


def test_fstree_api_route_read_model(auth_client, route_count_queries,
                                     read_model_on_committed):
    _route_within("fstree_api_route_read_model", auth_client,
                  route_count_queries, '/api/v1/fstree_access/')


def test_admin_expirations_expired_route_read_model(auth_client, route_count_queries,
                                                    read_model_on_committed):
    _route_within("admin_expirations_expired_route_read_model", auth_client,
                  route_count_queries, '/admin/expirations?view=expired')


# ---------------------------------------------------------------------------
# Single-project pages, in all three regimes: live, served, and a stale tree
# (re-projected in memory at read time). The stale regime is the one that
# catches a page consulting the gate twice: a count baseline can absorb a
# second projection on a small fixture tree, the lookup observer cannot.
# ---------------------------------------------------------------------------

from contextlib import contextmanager

PROJECT_PAGES = [
    # (baseline stem, url template, gate lookups a stale tree must produce)
    ('admin_project_edit_route', '/admin/project/{p}/edit', 0),
    ('admin_allocation_tree_route', '/admin/htmx/project-allocation-tree/{p}', 1),
    ('admin_project_card_route', '/admin/project/{p}', 1),
    ('user_project_details_route', '/user/project-details-modal/{p}', 1),
]


@contextmanager
def _lookups():
    """Collect every Lookup the gate returns, forwarding to the app's observer."""
    from sam.queries import allocation_state as als
    seen, before = [], als._LOOKUP_OBSERVER

    def collect(lookup):
        seen.append(lookup)
        if before is not None:
            before(lookup)
    als.set_lookup_observer(collect)
    try:
        yield seen
    finally:
        als.set_lookup_observer(before)


@pytest.mark.parametrize('stem,url,_n', PROJECT_PAGES, ids=[p[0] for p in PROJECT_PAGES])
def test_project_page_route(auth_client, route_count_queries, perf_subtree_project,
                            stem, url, _n):
    _route_within(stem, auth_client, route_count_queries,
                  url.format(p=perf_subtree_project.projcode))


@pytest.mark.parametrize('stem,url,_n', PROJECT_PAGES, ids=[p[0] for p in PROJECT_PAGES])
def test_project_page_route_read_model(auth_client, route_count_queries,
                                       perf_subtree_project, read_model_on_committed,
                                       stem, url, _n):
    _route_within(f'{stem}_read_model', auth_client, route_count_queries,
                  url.format(p=perf_subtree_project.projcode))


@pytest.mark.parametrize('stem,url,n', PROJECT_PAGES, ids=[p[0] for p in PROJECT_PAGES])
def test_project_page_route_read_model_stale(auth_client, route_count_queries,
                                             perf_subtree_project,
                                             read_model_on_committed_stale,
                                             stem, url, n):
    with _lookups() as seen:
        _route_within(f'{stem}_read_model_stale', auth_client, route_count_queries,
                      url.format(p=perf_subtree_project.projcode))
    assert [(l.reason, l.patched) for l in seen] == [('ok-patched', 1)] * n, (
        f'{stem}: a stale tree must be re-projected {n}x, saw '
        f'{[(l.reason, l.patched) for l in seen]}')


def test_users_me_projects_dashboard_route(auth_client, route_count_queries):
    """One batched usage build for the signed-in user's projects, not one per project."""
    _route_within("users_me_projects_dashboard_route", auth_client, route_count_queries,
                  '/api/v1/users/me/projects?format=dashboard')


# ---------------------------------------------------------------------------
# Exchange-allocation form: candidate usage is one batched build, so a stale
# tree is re-projected once, not once per candidate (408 queries in prod).
# ---------------------------------------------------------------------------

def _exchange_form(auth_client, route_count_queries, stem, target):
    """Run the form within its baseline; return the gate lookups it made."""
    url = '/admin/htmx/exchange-allocation-form/{}/{}'.format(*target[:2])
    with _lookups() as seen:
        _route_within(stem, auth_client, route_count_queries, url)
    assert 'name="from_allocation_id"' in auth_client.get(url).get_data(as_text=True)
    return [(l.reason, l.patched) for l in seen]


def test_exchange_form_route(auth_client, route_count_queries, _exchange_target):
    assert len(_exchange_form(auth_client, route_count_queries, 'exchange_form_route',
                              _exchange_target)) <= 1


def test_exchange_form_route_read_model(auth_client, route_count_queries, _exchange_target,
                                        read_model_on_committed):
    assert len(_exchange_form(auth_client, route_count_queries, 'exchange_form_route_read_model',
                              _exchange_target)) == 1


def test_exchange_form_route_read_model_stale(auth_client, route_count_queries, _exchange_target,
                                              read_model_on_committed_stale_exchange):
    seen = _exchange_form(auth_client, route_count_queries, 'exchange_form_route_read_model_stale',
                          _exchange_target)
    assert seen == [('ok-patched', 1)], f'a stale tree must be re-projected once, saw {seen}'


# ---------------------------------------------------------------------------
# Project Directories card: every row's project is joined in, and the
# Project's selectin `accounts` load is suppressed -- one query per distinct
# project (x2 with the cascade) was 895 queries / 5 s in prod.
# ---------------------------------------------------------------------------

def test_admin_project_directories_route(auth_client, route_count_queries):
    _route_within("admin_project_directories_route", auth_client,
                  route_count_queries, '/admin/htmx/admin/project-directories')


def test_admin_project_directories_active_route(auth_client, route_count_queries):
    _route_within("admin_project_directories_active_route", auth_client,
                  route_count_queries, '/admin/htmx/admin/project-directories?active_only=1')


# ---------------------------------------------------------------------------
# Allocations calendar: Burn adds one cached month-sums pass per resource and
# date (comp/dav + adjustments per routing path), never a per-allocation query.
# ---------------------------------------------------------------------------

_CALENDAR = '/allocations/htmx/calendar/Derecho?active_at=2026-10-03'


def test_allocations_calendar_route(auth_client, route_count_queries):
    _route_within("allocations_calendar_route", auth_client, route_count_queries,
                  _CALENDAR + '&mode=used')


def test_allocations_calendar_burn_route(auth_client, route_count_queries):
    _route_within("allocations_calendar_burn_route", auth_client, route_count_queries,
                  _CALENDAR + '&mode=burn')


def test_allocations_calendar_burn_rows_route(auth_client, route_count_queries):
    _route_within("allocations_calendar_burn_rows_route", auth_client, route_count_queries,
                  '/allocations/htmx/calendar/Derecho/rows?active_at=2026-10-03&mode=burn'
                  '&facility=UNIV&allocation_type=Small')


def test_allocations_pace_route(auth_client, route_count_queries):
    """Pace reads the calendar's rows and month sums: the same statements as Burn."""
    _route_within("allocations_pace_route", auth_client, route_count_queries,
                  '/allocations/htmx/pace-chart/Derecho?active_at=2026-10-03&sort_by=size')


# ---------------------------------------------------------------------------
# Sunburst expand modal: one usage (or window-charge) fetch, one project_panels
# query and the facility index, never a per-project query.
# ---------------------------------------------------------------------------

def test_allocations_sunburst_expanded_route(auth_client, route_count_queries):
    _route_within("allocations_sunburst_expanded_route", auth_client, route_count_queries,
                  '/allocations/htmx/sunburst-expanded/Derecho?active_at=2026-10-03&measure=alloc')


def test_allocations_sunburst_expanded_used_route(auth_client, route_count_queries):
    _route_within("allocations_sunburst_expanded_used_route", auth_client, route_count_queries,
                  '/allocations/htmx/sunburst-expanded/Derecho?active_at=2026-10-03'
                  '&measure=used&days=90')


# ---------------------------------------------------------------------------
# Project list under a type row: titles in one query, so the count is flat in
# the number of rows (239 here; one find_project_by_code per row was 495).
# ---------------------------------------------------------------------------

def test_allocations_project_table_route(auth_client, route_count_queries):
    _route_within("allocations_project_table_route", auth_client, route_count_queries,
                  '/allocations/htmx/project_table?resource=Derecho&facility=UNIV'
                  '&allocation_type=Small&active_at=2026-10-03&force_refresh=true')


# ---------------------------------------------------------------------------
# HEUV API — GET /api/protected/heuv/v1/report/usage/project/<p> and user/<u>/group
# ---------------------------------------------------------------------------

def _heuv_get(client, monkeypatch, rule):
    from xras_helpers import basic_auth, role_keys
    role_keys(monkeypatch, {'heuv': ['ROLE_API_HEUV']}, 'pw')
    return client.get(f'/api/protected/heuv/v1/{rule}', headers={'Authorization': basic_auth('heuv', 'pw')})


def test_heuv_report_usage(app, client, monkeypatch, route_count_queries):
    """The portal's busiest route, on the active project with the most accounts: flat in accounts."""
    from sqlalchemy import func

    from sam.accounting.accounts import Account
    from sam.projects.projects import Project
    from webapp.extensions import db

    baseline = get_baseline("heuv_report_usage")
    with app.app_context():
        projcode = (db.session.query(Project.projcode).join(Account, Account.project_id == Project.project_id)
                    .filter(Project.is_active, Project.parent_id.isnot(None))
                    .group_by(Project.projcode).order_by(func.count().desc(), Project.projcode).first())[0]

    with route_count_queries() as stats:
        response = _heuv_get(client, monkeypatch, f'report/usage/project/{projcode}')

    assert response.status_code == 200, response.data
    assert stats.count <= baseline, (
        f"HEUV report/usage {projcode}: {stats.count} queries > {baseline} baseline. {stats.summary()}")


def test_heuv_group(app, client, monkeypatch, route_count_queries, multi_project_user):
    """``group`` reads the group directory filtered to one user; flat in the user's projects."""
    baseline = get_baseline("heuv_group")

    with route_count_queries() as stats:
        response = _heuv_get(client, monkeypatch, f'user/{multi_project_user.username}/group')

    assert response.status_code == 200, response.data
    assert stats.count <= baseline, (
        f"HEUV group: {stats.count} queries > {baseline} baseline. {stats.summary()}")


# ---------------------------------------------------------------------------
# My Requests: the led projects in one query and the action-log rows in one IN query,
# never a query per project or per request (XRAS_SUBMISSION_SPRINT1.md § 7).
# ---------------------------------------------------------------------------

def test_user_my_requests_route(auth_client, route_count_queries):
    _route_within("user_my_requests_route", auth_client, route_count_queries,
                  '/user/requests')


# ---------------------------------------------------------------------------
# The public /request overview: the guide rows, the resource map and the type limits each
# read once for every card, never per card (XRAS_SUBMISSION_SPRINT2.md § 6).
# ---------------------------------------------------------------------------

#: XRAS resource id -> repository key, for the SAM resources a card lists.
_OVERVIEW_KEYS = {1: 145575, 2: 145576, 3: 144650, 4: 146036, 5: 144646, 6: 145145}


@pytest.fixture
def visitor_overview(app, monkeypatch):
    """The visitor lever on; every guide type open with six resources, no XRAS call (the
    visitor's overview and the Configuration page's cards read the same opportunities)."""
    from dataclasses import replace

    from sam.accounting.allocation_type_guide import AllocationTypeGuide
    from sam.integration.xras_api import cache as xras_cache
    from sam.integration.xras_api.config import XrasApiConfig
    from webapp.extensions import db
    from webapp.dashboards.allocations.xras import configuration_routes
    from webapp.register import allocation_request as mod
    from webapp.utils import xras as xras_utils
    config = replace(XrasApiConfig(enabled=True, write_enabled=True, api_key='k'),
                     submit_enabled=True, submit_anonymous_enabled=True,
                     submit_action_types=frozenset({'New'}))
    with app.app_context():
        types = [g.xras_allocation_type_id for g in db.session.query(AllocationTypeGuide)]
    if not types:
        pytest.skip('no allocation_type_guide rows in this snapshot')
    opportunities = [{'opportunity_id': 700000 + n, 'opportunity_name': f'Type {t}',
                      'allocation_type_id': t, 'allocation_type': f'Type {t}',
                      'description': None, 'award_months': 12, 'can_submit': True,
                      'reason': None, 'eua_attribute_id': None,
                      'resources': [{'resource_id': rid, 'name': f'R{rid}', 'units': 'Hours'}
                                    for rid in _OVERVIEW_KEYS]}
                     for n, t in enumerate(types)]

    class Reader:
        def required_fields(self, *a):
            return {}

        def get_document_types(self):
            return []

    xras_cache._CACHE.reset_for_tests()
    monkeypatch.setattr(mod, 'interactive_config', lambda: config)
    monkeypatch.setattr(mod, 'report_opportunities', lambda c: (opportunities, False))
    monkeypatch.setattr(configuration_routes, 'report_opportunities',
                        lambda c: (opportunities, False))
    monkeypatch.setattr(xras_utils, 'read_client', lambda c=None: Reader())
    monkeypatch.setattr(xras_utils, 'resource_keys', lambda c=None: dict(_OVERVIEW_KEYS))
    yield len(types)
    xras_cache._CACHE.reset_for_tests(disabled=False)


def test_request_overview_route(client, route_count_queries, visitor_overview):
    baseline = get_baseline('request_overview_route')
    with route_count_queries() as stats:
        response = client.get('/request/')
    assert response.status_code == 200, f'GET /request/ returned {response.status_code}'
    html = response.get_data(as_text=True)
    assert html.count('type-card-limits') >= 2, 'the cards carry their SAM limits'
    assert stats.count <= baseline, (
        f'/request overview: {stats.count} queries > {baseline} baseline '
        f'({visitor_overview} guide rows). {stats.summary()}')


def test_xras_configuration_cards_route(auth_client, route_count_queries, visitor_overview):
    baseline = get_baseline('xras_configuration_cards_route')
    with route_count_queries() as stats:
        response = auth_client.get('/allocations/xras/configuration/cards')
    assert response.status_code == 200, f'cards returned {response.status_code}'
    assert response.get_data(as_text=True).count('type-card-limits') >= 2
    assert stats.count <= baseline, (
        f'XRAS configuration cards: {stats.count} queries > {baseline} baseline '
        f'({visitor_overview} guide rows). {stats.summary()}')


def test_user_my_requests_new_route(auth_client, route_count_queries, visitor_overview,
                                    monkeypatch):
    """The New dialog's type stage: the same card reads as the overview, flat in cards."""
    from dataclasses import replace
    from sam.integration.xras_api.config import XrasApiConfig
    from webapp.dashboards.user import requests_routes
    from webapp.register import allocation_request
    opportunities = allocation_request.report_opportunities(None)[0]
    config = replace(XrasApiConfig(enabled=True, write_enabled=True, api_key='k'),
                     submit_enabled=True, submit_action_types=('New',))
    admin = type('Admin', (), {'new_request_opportunities': lambda self, u: opportunities})()
    monkeypatch.setattr(requests_routes, '_config', lambda: config)
    monkeypatch.setattr(requests_routes, 'admin_client', lambda c=None: admin)
    baseline = get_baseline('user_my_requests_new_route')
    with route_count_queries() as stats:
        response = auth_client.get('/user/requests/new')
    assert response.status_code == 200, f'the type stage returned {response.status_code}'
    assert response.get_data(as_text=True).count('type-card-pick ') >= 2
    assert stats.count <= baseline, (
        f'New type stage: {stats.count} queries > {baseline} baseline '
        f'({visitor_overview} guide rows). {stats.summary()}')



def test_user_my_requests_more_route(auth_client, route_count_queries, monkeypatch, app):
    """The More dialog: the line's resources, their limits and the supplement advice, one
    usage build and one trailing-window read for the project, not a read per resource."""
    from dataclasses import replace
    from sam.integration.xras import XrasResourceRepositoryKeyResource
    from sam.integration.xras_api.config import XrasApiConfig
    from sam.resources.resources import Resource
    from webapp.dashboards.user import requests_routes
    from webapp.extensions import db
    with app.app_context():
        keys = dict(db.session.query(Resource.resource_name,
                                     XrasResourceRepositoryKeyResource.resource_repository_key)
                    .join(XrasResourceRepositoryKeyResource,
                          XrasResourceRepositoryKeyResource.resource_id == Resource.resource_id)
                    .filter(Resource.resource_name.in_(('Derecho', 'Casper'))))
    if len(keys) < 2:
        pytest.skip('Derecho and Casper carry no XRAS repository key in this snapshot')
    line = {'requestNumber': 'UHSS0001', 'requestId': 1449367, 'requestStatus': 'Approved',
            'requestType': 'New', 'actions': [{'actionId': 1, 'actionType': 'New',
                                               'actionStatus': 'Approved', 'resources': [
                {'resourceId': 1, 'resourceName': 'Derecho', 'resourceUnits': 'Core-hours'},
                {'resourceId': 2, 'resourceName': 'Casper', 'resourceUnits': 'Core-hours'}]}],
            'roles': [{'person': {'username': 'benkirk'}, 'roles': [{'roleTypeId': 13}]}]}
    reader = type('Reader', (), {'get_request_family_by_number': lambda self, n: [line]})()
    config = replace(XrasApiConfig(enabled=True, write_enabled=True, api_key='k'),
                     submit_enabled=True, submit_action_types=('Extension', 'Supplement'))
    monkeypatch.setattr(requests_routes, '_config', lambda: config)
    monkeypatch.setattr(requests_routes, 'read_client', lambda c=None: reader)
    monkeypatch.setattr(requests_routes, 'resource_keys',
                        lambda c=None: {1: keys['Derecho'], 2: keys['Casper']})
    baseline = get_baseline('user_my_requests_more_route')
    with route_count_queries() as stats:
        response = auth_client.get('/user/requests/UHSS0001/more')
    assert response.status_code == 200, f'the More form returned {response.status_code}'
    assert 'name="amount_1"' in response.get_data(as_text=True)
    assert stats.count <= baseline, (
        f'More form: {stats.count} queries > {baseline} baseline. {stats.summary()}')


def _remediation_rows(n):
    from datetime import datetime as _dt
    from sam.queries.xras_requests import request_index_entry
    today = _dt.now().strftime('%Y-%m-%dT00:00:00Z')
    return [request_index_entry({
        'requestId': 950000 + i, 'requestNumber': f'PERF{i:04d}', 'requestStatus': 'Approved',
        'requestType': 'New', 'opportunityId': 5, 'opportunity_name': 'Small Allocation',
        'submitDate': today,
        'roles': [{'person': {'username': 'pi-user', 'firstName': 'P', 'lastName': 'Eye',
                              'isReconciled': True},
                   'roles': [{'roleId': 1, 'role': 'PI', 'roleTypeId': 13}]}],
        'actions': [{'actionId': 960000 + i, 'actionType': 'Supplement',
                     'actionStatus': 'Approved'}]}, pending_push=True,
        # Every row owes a push, so the card's one action-log read is in the count.
        preflights={960000 + i: {'status': 'rechecked', 'push_state': 'unknown'}})
        for i in range(n)]


def test_xras_remediations_card_route(auth_client, route_count_queries, monkeypatch):
    """The card's recommender markers: one note query for every row in view, flat in rows."""
    from datetime import datetime as _dt
    from sam.integration.xras_api import cache as xras_cache
    monkeypatch.delenv('CACHE_REDIS_URL', raising=False)
    monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
    monkeypatch.setenv('XRAS_API_KEY', 'k')
    baseline = get_baseline('xras_remediations_card_route')
    counts = {}
    try:
        for n in (5, 25):
            xras_cache._CACHE.reset_for_tests(disabled=False)
            xras_cache.store_requests_index({
                'generated_at': _dt.now(), 'statuses': ['Approved'], 'extra_statuses': {},
                'rows': _remediation_rows(n)})
            with route_count_queries() as stats:
                response = auth_client.get('/allocations/xras_remediations',
                                           query_string={'show_all': '1'})
            assert response.status_code == 200
            assert response.get_data(as_text=True).count('PERF0') >= n
            assert len(stats.by_table.get('xras_request_note', [])) == 1, stats.by_table.keys()
            counts[n] = stats
    finally:
        xras_cache._CACHE.reset_for_tests(disabled=False)
    assert counts[25].count <= baseline, (
        f'XRAS Remediations card: {counts[25].count} queries > {baseline} baseline. '
        f'{counts[25].summary()}')
    assert counts[25].count == counts[5].count, (
        f'not flat in rows: {counts[5].count} at 5, {counts[25].count} at 25')


def test_xras_award_audit_fragment_route(auth_client, route_count_queries, session, monkeypatch):
    """The dialog's award check: flat in the number of awards."""
    from datetime import datetime as _dt
    from sam.accounting.accounts import Account
    from sam.accounting.allocations import Allocation
    from sam.integration.xras import XrasResourceRepositoryKeyResource as KeyMap
    from sam.integration.xras_api import XrasApiClient, cache as xras_cache
    from sam.integration.xras_api.config import XrasApiConfig
    from sam.projects.projects import Project
    from sam.resources.resources import Resource

    row = (session.query(Allocation, KeyMap.resource_repository_key)
           .join(Account, Account.account_id == Allocation.account_id)
           .join(Project, Project.project_id == Account.project_id)
           .join(Resource, Resource.resource_id == Account.resource_id)
           .join(KeyMap, KeyMap.resource_id == Resource.resource_id)
           .filter(Project.is_active, Resource.is_active, Allocation.is_active,
                   Allocation.deleted.is_(False), Allocation.end_date.isnot(None),
                   Allocation.start_date >= Resource.commission_date,
                   Allocation.start_date <= _dt.now())
           .order_by(Allocation.allocation_id).first())
    if row is None:
        pytest.skip('snapshot has no live allocation on an XRAS-mapped resource')
    alloc, key = row
    projcode = alloc.account.project.projcode

    def family(n):
        return [{'requestId': 1, 'requestNumber': projcode, 'actions': [{
            'actionId': 1, 'actionType': 'New', 'actionStatus': 'Approved',
            'allocationDates': [{'allocationDateType': 'Approved',
                                 'beginDate': alloc.start_date.date().isoformat(),
                                 'endDate': alloc.end_date.date().isoformat()}],
            'resources': [{'resourceId': 4242 + i, 'resourceName': f'Mapped{i}', 'type': 'Approved',
                           'amount': alloc.amount + 1, 'resourceUnits': 'Core-hours'}
                          for i in range(n)]}]}]

    state = {'n': 1}
    client = XrasApiClient(XrasApiConfig(enabled=True, api_key='test-only'))
    client._get = lambda path, **_: (
        [{'resourceId': 4242 + i, 'resourceRepositoryKey': key} for i in range(3)]
        if path == '/v1/resources' else family(state['n']))
    monkeypatch.setattr(XrasApiClient, 'from_environment', classmethod(lambda cls, *a, **k: client))
    monkeypatch.setattr(xras_cache, 'cached_resources', lambda compute: compute())
    baseline = get_baseline('xras_award_audit_fragment_route')
    counts = {}
    for n in (1, 3):
        state['n'] = n
        with route_count_queries() as stats:
            response = auth_client.get(f'/allocations/xras_award_audit/{projcode}')
        assert response.status_code == 200
        assert response.get_data(as_text=True).count('Amount differs') == n
        counts[n] = stats
    assert counts[3].count <= baseline, (
        f'Award audit fragment: {counts[3].count} queries > {baseline} baseline. '
        f'{counts[3].summary()}')
    assert counts[3].count == counts[1].count, (
        f'not flat in awards: {counts[1].count} at 1, {counts[3].count} at 3')


def test_xras_repost_wait_card_route(auth_client, app, committed_rows, route_count_queries):
    """Re-post wait card: the measurement batches by table, so queries stay flat in episodes."""
    from datetime import datetime, timedelta

    from sam.integration.xras import XrasActionLog
    from webapp.extensions import db

    baseline = get_baseline("xras_repost_wait_card_route")
    now = datetime.now()
    counts = {}

    def seed(first, n):
        with app.app_context():
            rows = []
            for i in range(first, first + n):
                rid = 8_900_000 + i
                for when, status, http, msg in (
                        (now - timedelta(days=3), 'failed', 422,
                         'Cannot find contract for grant number "PERF-%04d" ("%04d")' % (i, i)),
                        (now - timedelta(days=1), 'processed', 200, None)):
                    row = XrasActionLog(
                        received_time=when, remote_actor='XRAS', raw_payload='{}',
                        status=status, http_status=http, action_type='New',
                        request_number='PERF%04d' % i, action_id=rid, error_messages=msg)
                    row.request_id = rid
                    db.session.add(row)
                    rows.append(row)
            db.session.commit()
            for row in rows:
                committed_rows(row)

    for total, (first, n) in ((5, (0, 5)), (25, (5, 20))):
        seed(first, n)
        with route_count_queries() as stats:
            response = auth_client.get('/allocations/xras_repost_wait_fragment')
        assert response.status_code == 200
        assert response.get_data(as_text=True).count('PERF') >= min(total, 25)
        counts[total] = stats
    assert counts[25].count <= baseline, (
        f'XRAS re-post wait card: {counts[25].count} queries > {baseline} baseline. '
        f'{counts[25].summary()}')
    assert counts[25].count == counts[5].count, (
        f'not flat in episodes: {counts[5].count} at 5, {counts[25].count} at 25')
