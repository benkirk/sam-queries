"""HTTP tier for the XRAS account-creation worklist card.

Scope follows the house convention — auth, render smoke, and the one thing a
template change can silently break: the **permission split**.

    VIEW_XRAS    the card, the worklist, the filters, `isReconciled`
    MANAGE_XRAS  person detail (name, email, organization, academic status,
                 residence country) — real PII about researchers who are not
                 SAM users

The PII gate is enforced in the ROUTE: `row['person']` is set to None before
render for a VIEW-only viewer, so the response never carries the values and a
view-source cannot leak what the card chose not to draw. A template-only gate
would leave them sitting in the HTML.

`isReconciled` is deliberately on the VIEW_XRAS side. It is account *state*,
not a personal detail, and it is the signal that an item is closing itself.
"""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from webapp.utils.rbac import Permission
from _paths import TESTS


URL = '/allocations/xras_accounts_fragment'
ROW_TARGET = 'data-bs-target="#xras-acct-placeholder38-user-00038"'


def _recent_submit_date():
    """A submit_date comfortably inside the default 30-day window, off the same
    clock the route filters with. A fixed string sits on the boundary as the
    wall clock advances and flips in/out with the process time zone (the route's
    ``since`` is ``datetime.now() - 30d`` -- see ``pending_in_window`` in
    ``sam/queries/xras_accounts.py``)."""
    from datetime import timedelta
    return (datetime.now() - timedelta(days=5)).date().isoformat()


# WARNING: One worker at a time for this file. The committed fixtures below use
# FIXED identifiers ('placeholder38-user-00038', NCAR4227) and real COMMITs —
# required, because the routes read committed rows through `db.session` — so
# two xdist workers running these tests concurrently either collide on the
# unique username at setup, or one worker's committed user flips another's
# `absent` classification mid-assertion. See `serial_file_lock` in
# tests/conftest.py for why this is a lock and not `--dist loadgroup`.
@pytest.fixture(autouse=True)
def _one_worker_at_a_time(serial_file_lock):
    with serial_file_lock('xras_accounts_committed_fixtures'):
        yield


@pytest.fixture
def committed_worklist_action(app, committed_rows):
    """One committed `xras_action_log` row naming an unknown placeholder.

    Committed, not factory-built: route handlers read through
    Flask-SQLAlchemy's `db.session` on its own connection and only ever see
    committed rows. `committed_rows` deletes it by primary key at teardown.
    """

    from webapp.extensions import db

    from sam.integration.xras import XrasActionLog

    payload = json.loads(
        (TESTS / 'fixtures' / 'xras' / 'actions'
         / 'new_ncar4227_failed.json').read_text())

    with app.app_context():
        row = XrasActionLog(received_time=datetime.now(), remote_actor='XRAS',
                            raw_payload=json.dumps(payload), status='received',
                            action_type='New', request_number='NCAR4227')
        db.session.add(row)
        db.session.commit()
        action_id = row.xras_action_log_id
        committed_rows(row)

    yield action_id


@pytest.fixture
def merge_ready_email_user(app, committed_rows):
    """A committed ACTIVE user holding the fixture placeholder's email.

    `user38@example.invalid` is the inline person on the committed action's
    payload, so after enrichment the stamp finds this account and the row
    becomes "Ready to merge". Committed for the same reason as the rows above.
    """
    from webapp.extensions import db

    from sam.core.users import EmailAddress, User

    with app.app_context():
        user = User(username='realname38', unix_uid=999_000_039,
                    active=True, locked=False)
        db.session.add(user)
        db.session.flush()
        mail = EmailAddress(email_address='user38@example.invalid',
                            user_id=user.user_id, is_primary=True)
        db.session.add(mail)
        db.session.commit()
        committed_rows(user)     # deleted after `mail` (reverse order) — FK-safe
        committed_rows(mail)

    yield 'realname38'


@pytest.fixture
def deactivated_worklist_user(app, committed_rows):
    """A committed, INACTIVE `users` row for the worklist payload's username.

    Committed for the same reason as the action row above — the route reads
    through `db.session` on its own connection.

    This is the `inactive` half of `classify_accounts`: a `users` row that
    exists and is not active, which the card badges "Reactivation". Without it
    the same username classifies `absent` ("New account"), so the two fixtures
    together are the only way to exercise both branches of the link.
    """
    from webapp.extensions import db

    from sam.core.users import User

    with app.app_context():
        user = User(username='placeholder38-user-00038',
                    unix_uid=999_000_038, active=False, locked=False)
        db.session.add(user)
        db.session.commit()
        user_id = user.user_id
        committed_rows(user)

    yield user_id


class TestTheUsernameLinksWhenSamHasTheAccount:
    """The username opens the shared `#userDetailsModal` — but only when there
    is something behind it.

    `classify_accounts` has already resolved every username on this card
    against `users` (an ACTIVE user never reaches the card at all), so the link
    costs no query: `absent` means no row exists, `inactive` means one does.
    Gated on the same branch as the New-account / Reactivation badge, so the
    two can never disagree.
    """

    def test_an_absent_username_is_not_a_link(self, auth_client,
                                              committed_worklist_action):
        """WARNING: The important direction. `absent` means `classify_accounts`
        found no `users` row at all, so a link would open a modal about
        nobody — an operator would read the empty body as a broken page
        rather than as 'this account does not exist', which is the very
        thing the row is telling them."""
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        assert 'New account' in body
        assert 'userDetailsModal' not in body

    def test_an_inactive_username_links_to_its_user_card(
            self, auth_client, committed_worklist_action,
            deactivated_worklist_user):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'Reactivation' in body
        assert '/admin/user/placeholder38-user-00038' in body
        assert 'data-bs-target="#userDetailsModal"' in body
        assert 'hx-target="#userDetailsModalBody"' in body

    def test_the_links_are_visibly_links(self, auth_client,
                                         committed_worklist_action,
                                         deactivated_worklist_user):
        """WARNING: Not `text-decoration-none text-reset`, the compact-table idiom
        from user_rows.html / contract_bits.html. That makes a link inherit
        its cell's color, which is right where every name in the column is
        one. Here most rows do NOT link, so a color-inheriting link was
        indistinguishable from the plain text beside it — measured in a
        browser, where UWIS0064 opened a modal and UAHV0010 did not and
        nothing on screen said which.

        `btn-entity` is the other half: `.btn` sets 1.25rem, so without it the
        identifier rendered 20px among 14px neighbors.
        """
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'btn btn-link btn-entity p-0' in body
        assert 'text-decoration-none text-reset' not in body


class TestTheRowStillExpands:
    """WARNING: The link forced the collapse toggle off the `<tr>`.

    Bootstrap registers its data-api with `useCapture`, so a toggle on an
    ancestor of the link fires FIRST — every click would open the modal and
    flip the row open behind it. `tests/unit/gates/test_collapse_trigger_rows.py`
    is the static guard; these two assert the replacement actually works.
    """

    def test_the_summary_row_no_longer_carries_the_toggle(
            self, auth_client, committed_worklist_action):
        body = auth_client.get(URL).get_data(as_text=True)
        assert '<tr class="cursor-pointer" data-bs-toggle="collapse"' not in body

        # The toggle did not vanish, it multiplied: the chevron's own span
        # plus every cell except the one holding the link.
        assert body.count(ROW_TARGET) >= 5, \
            'the row lost its expand behaviour entirely' 

    def test_the_chevron_sits_in_its_own_trigger(self, auth_client,
                                                 committed_worklist_action):
        """It stays at the START of the row — parked beside the next column's
        badge it reads as that badge's icon — so it needs a trigger of its
        own, the username cell having none."""
        body = auth_client.get(URL).get_data(as_text=True)
        cell = body.split('<td class="font-monospace text-nowrap">', 1)[1].split('</td>', 1)[0]
        button = cell.split('<button', 1)[1].split('</button>', 1)[0]
        assert ROW_TARGET in button
        assert 'collapse-icon' in button

    def test_the_drawer_is_keyed_on_the_person_not_the_position(
            self, auth_client, committed_worklist_action):
        """A positional id reopened a neighbor's drawer after a sort (sweep 39)."""
        for qs in ('', '?sort=waiting&dir=asc'):
            body = auth_client.get(URL + qs).get_data(as_text=True)
            assert '<tr class="collapse" id="xras-acct-placeholder38-user-00038">' in body


class TestAccess:

    def test_it_requires_login(self, client):
        response = client.get(URL)
        assert response.status_code in (302, 401)

    def test_view_xras_is_enough_to_see_it(self, view_only_client):
        assert view_only_client.get(URL).status_code == 200

    def test_a_user_without_view_xras_is_refused(self, non_admin_client):
        assert non_admin_client.get(URL).status_code == 403

    def test_it_is_embedded_in_the_xras_page(self, auth_client):
        body = auth_client.get('/allocations/xras').get_data(as_text=True)
        assert 'alloc-xras-accounts' in body
        assert 'xras_accounts_fragment' in body

    def test_the_filter_form_lives_outside_the_fragment(self, auth_client):
        """Controls inside the fragment vanish with an empty state, and the
        container refetches a bare hx-get on refreshXrasTab."""
        body = auth_client.get('/allocations/xras').get_data(as_text=True)
        form = body.index('id="xras-accounts-filters"')
        container = body.index('id="alloc-xras-accounts"')
        assert form < container


class TestRenderStates:
    """Both are designed states, and both are what a reviewer sees first."""

    def test_the_empty_state_is_designed_not_broken(self, auth_client):
        """Production is legitimately zero rows until ACCESS repoints."""
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'Pending Users' in body
        assert 'No users are waiting' in body or 'xras-acct-' in body

    def test_it_renders_with_the_api_unconfigured(self, auth_client, monkeypatch):
        """The shipped state, and what staging shows. The worklist is complete
        from the action log; only XRAS-sourced detail is missing."""
        monkeypatch.delenv('XRAS_OUTGOING_ENABLED', raising=False)
        monkeypatch.delenv('XRAS_API_KEY', raising=False)
        response = auth_client.get(URL)
        assert response.status_code == 200

    def test_an_api_outage_degrades_rather_than_500ing(self, auth_client,
                                                       monkeypatch):
        from sam.integration.xras_api.base import XrasSourceUnavailable

        def boom(_username):
            raise XrasSourceUnavailable('down')

        monkeypatch.setattr('sam.integration.xras_api.people.get_person', boom)
        assert auth_client.get(URL).status_code == 200

    def test_the_worklist_lists_an_unknown_placeholder(
            self, auth_client, committed_worklist_action):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        assert 'New account' in body


class TestTheRequestColumnLinksToTheDetailModal:
    """The request number IS the XRAS request, so it opens the read-only detail
    modal when an outbound read is configured — even when a SAM project by that
    name exists. With XRAS incoming-only it degrades to today's cell (project
    link / plain), so a site with no outgoing access stays fully usable."""

    def test_it_links_to_the_detail_modal_when_configured(
            self, auth_client, committed_worklist_action, monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        # Keep the best-effort enrichment off the network.
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda username: None)
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'NCAR4227' in body
        assert '/allocations/xras_request_detail/NCAR4227' in body

    def test_it_degrades_without_the_outbound_api(
            self, auth_client, committed_worklist_action, monkeypatch):
        """Incoming-only: no detail-modal link — the page must stay usable."""
        monkeypatch.delenv('XRAS_OUTGOING_ENABLED', raising=False)
        monkeypatch.delenv('XRAS_API_KEY', raising=False)
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'NCAR4227' in body
        assert 'xras_request_detail' not in body


class TestTheXrasIdentityLinksToTheUserModal:
    """The XRAS-identity column is this row's XRAS-side identity, so it opens
    the XRAS User modal — the mirror of col 1's SAM user link. Gated on the
    same outgoing-configured switch as the Request column, so an incoming-only
    site degrades to a plain badge and stays usable."""

    def test_it_links_to_the_user_modal_when_configured(
            self, auth_client, committed_worklist_action, monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda username: None)
        body = auth_client.get(URL).get_data(as_text=True)
        assert '/allocations/xras_user_detail/placeholder38-user-00038' in body
        assert 'data-bs-target="#xrasModal"' in body

    def test_it_degrades_without_the_outbound_api(
            self, auth_client, committed_worklist_action, monkeypatch):
        monkeypatch.delenv('XRAS_OUTGOING_ENABLED', raising=False)
        monkeypatch.delenv('XRAS_API_KEY', raising=False)
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' in body      # row still there
        assert 'xras_user_detail' not in body          # but no modal offered


class TestPiiGating:
    """The gate is in the route; the template checks are a second layer."""

    def _stub_person(self, monkeypatch):
        monkeypatch.setattr(
            'sam.integration.xras_api.people.get_person',
            lambda username: {
                'firstName': 'Ada', 'lastName': 'Invented',
                'email': 'ada@example.invalid',
                'organization': 'Example University',
                'academicStatus': 'Graduate Student',
                'residenceCountry': 'Kiribati',
                'isReconciled': False})

    def test_manage_xras_sees_person_detail(self, auth_client, monkeypatch,
                                            committed_worklist_action):
        """The person is the PAYLOAD's inline ``roles[].person`` — a Feed-A row
        pays no ``GET /v1/people`` round trip, so a lookup that raises proves
        the detail arrived without one."""
        monkeypatch.setattr(
            'sam.integration.xras_api.people.get_person',
            lambda username: (_ for _ in ()).throw(
                AssertionError('lookup attempted despite the inline person')))
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'user38@example.invalid' in body
        assert 'TEXAS A &amp; M UNIVERSITY' in body

    def test_view_only_never_receives_the_person_bytes(
            self, view_only_client, monkeypatch, committed_worklist_action):
        """Not merely undrawn — absent from the response."""
        self._stub_person(monkeypatch)
        body = view_only_client.get(URL).get_data(as_text=True)
        assert 'user38@example.invalid' not in body
        assert 'TEXAS A' not in body
        assert 'Surname38' not in body
        # ...while the row itself is still there to work from.
        assert 'placeholder38-user-00038' in body

    def test_identity_state_is_not_pii(self, view_only_client, monkeypatch,
                                       committed_worklist_action):
        """XRAS-side identity state is account context, not a personal detail,
        so it survives the VIEW_XRAS gate that strips the person dict.

        (It is emphatically *not* a closure signal — see
        `TestTheHeaderDoesNotConflateTwoFacts` and `enrich_worklist`.)
        The payload person carries ``isReconciled: true`` on a placeholder
        username — the merge-fixup contradiction — so the state shown is
        ``misidentified``, and it must survive the PII strip."""
        self._stub_person(monkeypatch)
        body = view_only_client.get(URL).get_data(as_text=True)
        assert 'unidentified' not in body
        assert '>misidentified<' in body


def _counts(strip):
    return {chip['value']: chip['count'] for chip in strip}


class TestFacets:

    def test_both_classifications_render_even_at_zero(self, auth_client):
        """An absent chip reads as 'not measured' — a different claim."""
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'New account' in body and 'Reactivation' in body

    def test_the_labels_do_not_tell_an_operator_to_do_what_SAM_cannot(
            self, auth_client):
        """WARNING: The remedies are somebody else's work, and the card must not
        imply otherwise.

        There is no INSERT into ``users`` anywhere in this repo, ``User`` alone
        among the models has no ``create()``, and nothing writes ``active`` or
        ``locked`` — identities are mirrored in from the enterprise directory.
        So "Create account" as a badge was an instruction to a SAM operator who
        has no way to carry it out. The wire values are unchanged; only what a
        human reads moved.
        """
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'Create account' not in body
        assert 'Reactivate account' not in body
        assert 'mirrored into SAM from the enterprise directory' in body

    def test_facets_are_self_excluding(self):
        """Scope a dimension by itself and every unselected value reads 0 the
        moment one is picked, which turns the chips into a dead end."""
        from webapp.dashboards.allocations.xras._shared import ACCOUNT_FACETS

        rows = [{'classification': 'absent', 'roles': ('PI',), 'placeholder': True},
                {'classification': 'inactive', 'roles': ('User',), 'placeholder': False}]
        selected = {'remedy': ['create']}
        # Filtering on remedy must NOT collapse the remedy rollup — it is the
        # dimension being chosen. Rows without a stamped remedy derive one.
        assert _counts(ACCOUNT_FACETS.strip(rows, selected, 'remedy')) == {
            'merge': 0, 'create': 1, 'reactivate': 1}
        # But it does scope the other dimension.
        assert _counts(ACCOUNT_FACETS.strip(rows, selected, 'role')) == {'PI': 1}

    def test_every_strip_counts_the_rows_the_other_selections_keep(self):
        """Regression: an Identity or Request selection narrowed the rows but
        not the other strips, so their counts promised rows the table lacked."""
        from webapp.dashboards.allocations.xras._shared import ACCOUNT_FACETS

        def row(remedy, role, placeholder, source, number):
            return {'remedy': remedy, 'roles': (role,), 'placeholder': placeholder,
                    'sources': (source,),
                    'actions': [{'request_number': number}]}

        rows = [row('create', 'PI', True, 'action_log', 'R1'),
                row('create', 'User', True, 'reports', 'R2'),
                row('reactivate', 'PI', False, 'action_log', 'R1'),
                row('reactivate', 'User', False, 'reports', 'R1')]
        selected = {'origin': ['known'], 'request_number': ['R1']}
        shown = ACCOUNT_FACETS.apply(rows, selected)
        assert shown == rows[2:]
        strips = ACCOUNT_FACETS.strips(rows, selected)
        assert _counts(strips['remedy']) == {'merge': 0, 'create': 0, 'reactivate': 2}
        assert _counts(strips['role']) == {'PI': 1, 'User': 1}
        assert _counts(strips['source']) == {'action_log': 1, 'reports': 1}
        # Each of those two self-excludes: origin ignores itself, as does request.
        assert _counts(strips['origin']) == {'placeholder': 1, 'known': 2, 'mergeable': 0}
        assert _counts(strips['request_number']) == {'R1': 2}

    def test_origin_of_buckets_a_row(self):
        """Mergeable wins over placeholder; the rest is placeholder-vs-known."""
        from webapp.dashboards.allocations.xras._shared import _origin_of

        assert _origin_of({'placeholder': True, 'remedy': 'merge'}) == 'mergeable'
        assert _origin_of({'placeholder': True, 'remedy': 'create'}) == 'placeholder'
        assert _origin_of({'placeholder': False, 'remedy': 'reactivate'}) == 'known'

    def test_origin_carves_mergeable_out_of_placeholder(self):
        """A mergeable placeholder leaves the placeholder count for its own."""
        from webapp.dashboards.allocations.xras._shared import ACCOUNT_FACETS

        rows = [{'placeholder': True, 'remedy': 'merge', 'roles': ()},
                {'placeholder': True, 'remedy': 'create', 'roles': ()},
                {'placeholder': False, 'remedy': 'reactivate', 'roles': ()}]
        assert _counts(ACCOUNT_FACETS.strip(rows, {}, 'origin')) == {
            'placeholder': 1, 'known': 1, 'mergeable': 1}
        assert ACCOUNT_FACETS.apply(rows, {'origin': ['mergeable']}) == [rows[0]]

    def test_filters_are_anded_across_dimensions(self):
        from webapp.dashboards.allocations.xras._shared import ACCOUNT_FACETS

        rows = [{'classification': 'absent', 'roles': ('PI',)},
                {'classification': 'absent', 'roles': ('User',)}]
        assert len(ACCOUNT_FACETS.apply(rows, {'remedy': ['create']})) == 2
        assert len(ACCOUNT_FACETS.apply(
            rows, {'remedy': ['create'], 'role': ['PI']})) == 1

    def test_a_remedy_filter_reaches_the_route(self, auth_client):
        assert auth_client.get(f'{URL}?remedy=create').status_code == 200
        assert auth_client.get(f'{URL}?role=PI').status_code == 200


class TestTheHeaderDoesNotConflateTwoFacts:
    """WARNING: Caught by the local smoke, and only visible in a browser.

    A *placeholder* is a username shape (`<name>-user-<token>`) XRAS mints for
    someone with no site account. *Reconciliation* is whether XRAS has since
    linked that username to a confirmed identity. They are independent: all
    three placeholders on the local corpus were reconciled, so a header badge
    reading "3 unreconciled" contradicted every row's own "identified".
    """

    def test_the_badge_counts_placeholders_by_that_name(self, auth_client,
                                                        committed_worklist_action):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder' in body
        assert 'unreconciled' not in body.split('<tbody>')[0], (
            'the header badge must not call a placeholder count "unreconciled"')


class TestTheWindowNeverHidesSilently:
    """WARNING: An OLDER unpushed pending request is usually the MORE urgent one
    — a request submitted six months ago that still has no SAM project is a
    worst case. A recency filter that quietly dropped it would invert the
    priority the card exists to surface.

    On the merged card the count is Feed-B-scoped (the pending half is the only
    one the Python window narrows; Feed A is windowed in SQL and never lands
    here), so the header reports `pending_hidden` rows outside the filter.
    """

    URL = '/allocations/xras_accounts_fragment'

    def _publish(self, rows_total, shown_total):
        from sam.integration.xras_api.cache import store_pending_worklist
        from datetime import datetime
        rows = []
        for i in range(rows_total):
            # The first `shown_total` are recent; the rest are ancient.
            submitted = _recent_submit_date() if i < shown_total else '2019-01-01'
            rows.append({
                'username': f'ghost-user-{i}', 'classification': 'absent',
                'remedy': 'create', 'placeholder': False, 'roles': ('PI',),
                'is_account_to_be_created': False, 'is_reconciled': None,
                'person': None, 'sources': ['reports'],
                'actions': [{'action_log_id': None,
                             'request_number': f'NCAR{i:04d}',
                             'action_type': 'New', 'status': 'Approved',
                             'received_time': None, 'submit_date': submitted,
                             'source': 'reports', 'would_succeed': None,
                             'reject_messages': []}],
            })
        store_pending_worklist({
            'generated_at': datetime(2026, 8, 20), 'window_days': 90,
            'status': 'Approved', 'requests_seen': 100,
            'requests_in_window': 50, 'budget_exhausted': False,
            'pending_push': rows_total, 'pending_push_sample': [],
            'counts': {'total': rows_total, 'absent': rows_total,
                       'inactive': 0, 'placeholder': 0, 'reconciled': 0},
            'rows': rows,
        })

    def test_it_reports_how_many_the_window_hid(self, auth_client, monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        # The merged card enriches; real Feed-B rows carry an inline person, so
        # no lookup fires. Belt-and-suspenders for any Feed-A snapshot rows.
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda u: None)
        self._publish(rows_total=5, shown_total=2)
        body = auth_client.get(f'{self.URL}?days=30').get_data(as_text=True)
        # 5 published, 2 within 30 days => 3 hidden, Feed-B-scoped.
        assert '3 pending-request row(s) outside the date filter' in body

    def test_it_says_nothing_when_the_window_hides_nothing(self, auth_client,
                                                           monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda u: None)
        self._publish(rows_total=3, shown_total=3)
        body = auth_client.get(f'{self.URL}?days=30').get_data(as_text=True)
        assert 'outside the date filter' not in body


class TestBothFeedsShowTheSameDetail:
    """WARNING: Feed B had already diverged: it rendered name and organization only,
    so an operator who found a row there still had to go elsewhere for the
    email and country needed to actually create the account.

    One card now renders both feeds through `fragments/xras_person_detail.html`,
    whose field list IS `PERSON_FIELDS` — the same filter both feeds pass their
    person dicts through. There is no second list to keep in step.
    """

    PENDING_URL = URL

    @staticmethod
    def _person():
        return {'firstName': 'Ada', 'middleName': 'Q', 'lastName': 'Invented',
                'email': 'ada@example.invalid', 'phone': '555-0100',
                'organization': 'Example University',
                'academicStatus': 'Graduate Student',
                'residenceCountry': 'Kiribati', 'orcid': '0000-0001',
                'isReconciled': False}

    def test_every_declared_field_reaches_the_accounts_tab(
            self, auth_client, monkeypatch, committed_worklist_action):
        """Feed A renders the payload's inline person — every field the
        inbound wire carries. ``residenceCountry`` and ``orcid`` are absent
        from that wire and render as em dashes; the live person modal is
        where those two come from."""
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda u: self._person())
        body = auth_client.get(URL).get_data(as_text=True)
        for value in ('user38@example.invalid', '555-0123', 'Postdoctorate',
                      'TEXAS A &amp; M UNIVERSITY', 'Given38'):
            assert value in body, f'{value} is missing from the accounts tab'

    def test_every_declared_field_reaches_the_pending_tab(self, auth_client,
                                                          monkeypatch):
        from datetime import datetime

        from sam.integration.xras_api.cache import store_pending_worklist

        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        store_pending_worklist({
            'generated_at': datetime(2026, 8, 20), 'window_days': 90,
            'status': 'Approved', 'requests_seen': 1, 'requests_in_window': 1,
            'budget_exhausted': False, 'pending_push': 1,
            'pending_push_sample': [],
            'counts': {'total': 1, 'absent': 1, 'inactive': 0,
                       'placeholder': 0, 'reconciled': 0},
            'rows': [{'username': 'ghost-user-1', 'classification': 'absent',
                      'remedy': 'create', 'placeholder': False,
                      'roles': ('PI',), 'is_account_to_be_created': False,
                      'is_reconciled': False, 'person': self._person(),
                      'sources': ['reports'],
                      'actions': [{'action_log_id': None,
                                   'request_number': 'NCAR0001',
                                   'action_type': 'New', 'status': 'Approved',
                                   'received_time': None,
                                   'submit_date': _recent_submit_date(),
                                   'source': 'reports', 'would_succeed': None,
                                   'reject_messages': []}]}],
        })
        body = auth_client.get(self.PENDING_URL).get_data(as_text=True)
        for value in ('ada@example.invalid', '555-0100', 'Kiribati',
                      'Graduate Student', 'Example University', '0000-0001'):
            assert value in body, f'{value} is missing from the pending tab'
        # ...and the row expands to reach it.
        assert 'data-bs-toggle="collapse"' in body

    def test_the_pending_tab_still_withholds_pii_from_view_only(
            self, view_only_client, monkeypatch):
        """The macro is a second gate; the route is the real one."""
        from datetime import datetime

        from sam.integration.xras_api.cache import store_pending_worklist

        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        store_pending_worklist({
            'generated_at': datetime(2026, 8, 20), 'window_days': 90,
            'status': 'Approved', 'requests_seen': 1, 'requests_in_window': 1,
            'budget_exhausted': False, 'pending_push': 1,
            'pending_push_sample': [],
            'counts': {'total': 1, 'absent': 1, 'inactive': 0,
                       'placeholder': 0, 'reconciled': 0},
            'rows': [{'username': 'ghost-user-1', 'classification': 'absent',
                      'remedy': 'create', 'placeholder': False,
                      'roles': ('PI',), 'is_account_to_be_created': False,
                      'is_reconciled': False, 'person': self._person(),
                      'sources': ['reports'],
                      'actions': [{'action_log_id': None,
                                   'request_number': 'NCAR0001',
                                   'action_type': 'New', 'status': 'Approved',
                                   'received_time': None,
                                   'submit_date': _recent_submit_date(),
                                   'source': 'reports', 'would_succeed': None,
                                   'reject_messages': []}]}],
        })
        body = view_only_client.get(self.PENDING_URL).get_data(as_text=True)
        for value in ('ada@example.invalid', 'Kiribati', '555-0100'):
            assert value not in body
        assert 'ghost-user-1' in body


class TestTheMergedCardUnionsBothFeeds:
    """One "Pending Users" card, both feeds, a per-row source badge."""

    @staticmethod
    def _publish_reports_row(username='ghostpendingonly'):
        from sam.integration.xras_api.cache import store_pending_worklist
        store_pending_worklist({
            'generated_at': datetime(2026, 8, 20), 'window_days': 90,
            'status': 'Approved', 'requests_seen': 1, 'requests_in_window': 1,
            'budget_exhausted': False, 'pending_push': 1,
            'pending_push_sample': [],
            'counts': {'total': 1, 'absent': 1, 'inactive': 0,
                       'placeholder': 0, 'reconciled': 0},
            'rows': [{'username': username, 'classification': 'absent',
                      'remedy': 'create', 'placeholder': False,
                      'roles': ('PI',), 'is_account_to_be_created': False,
                      'is_reconciled': None, 'person': None,
                      'sources': ['reports'],
                      'actions': [{'action_log_id': None,
                                   'request_number': 'NCAR9001',
                                   'action_type': 'New', 'status': 'Approved',
                                   'received_time': None,
                                   'submit_date': _recent_submit_date(),
                                   'source': 'reports', 'would_succeed': None,
                                   'reject_messages': []}]}],
        })

    @pytest.fixture
    def _configured(self, monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        # No live person lookups: Feed-A rows carry no inline person.
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda u: None)

    def test_the_source_facet_and_badge_render(self, auth_client, _configured):
        self._publish_reports_row()
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'ghostpendingonly' in body
        # Text badge on the summary row and a facet chip, both from the label.
        assert 'Pending request' in body
        assert 'name="source"' not in body  # the select lives in xras.html
        assert body.count('Pending request') >= 2

    def test_the_source_filter_narrows_to_received_pushes(
            self, auth_client, _configured, committed_worklist_action):
        self._publish_reports_row()
        body = auth_client.get(f'{URL}?source=action_log').get_data(as_text=True)
        assert 'placeholder38-user-00038' in body     # received push, kept
        assert 'ghostpendingonly' not in body         # pending-only, filtered out

    def test_received_push_rows_sort_first(
            self, auth_client, _configured, committed_worklist_action):
        self._publish_reports_row()
        body = auth_client.get(URL).get_data(as_text=True)
        assert (body.index('placeholder38-user-00038')
                < body.index('ghostpendingonly'))

    def test_an_unconfigured_feed_lists_received_pushes_and_shows_the_note(
            self, auth_client, committed_worklist_action):
        # XRAS levers are pinned off by default in pytest_configure.
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        assert 'showing received pushes only' in body

    def test_the_route_does_not_mutate_the_cached_snapshot(
            self, auth_client, _configured):
        from sam.integration.xras_api.cache import load_pending_worklist
        self._publish_reports_row()
        auth_client.get(URL)
        # stamp_project_existence writes is_project onto the MERGED copies; the
        # cached snapshot's own action dicts must stay clean or the next render
        # reads a stale in-place flag.
        snapshot = load_pending_worklist()
        assert 'is_project' not in snapshot['rows'][0]['actions'][0]


class TestReadyToMerge:
    """The proactive signal: SAM already holds the placeholder's email."""

    def test_a_placeholder_sam_holds_is_ready_to_merge(
            self, auth_client, committed_worklist_action, merge_ready_email_user):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'Ready to merge' in body
        assert 'ready to merge' in body, 'the header count'
        assert merge_ready_email_user in body
        # The expansion offers the merge even though XRAS calls it unidentified.
        assert 'xras_merge_form/placeholder38-user-00038' in body
        assert 'SAM already holds' in body

    def test_the_needs_facet_offers_the_third_remedy(self, auth_client,
                                                     committed_worklist_action,
                                                     merge_ready_email_user):
        body = auth_client.get(f'{URL}?remedy=merge').get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        body = auth_client.get(f'{URL}?remedy=create').get_data(as_text=True)
        assert 'placeholder38-user-00038' not in body

    def test_the_identity_column_shows_mergeable_not_unidentified(
            self, auth_client, committed_worklist_action, merge_ready_email_user):
        """The actionable state wins the identity column — the whole point of the
        badge: an operator spots the merge without opening the row."""
        body = auth_client.get(URL).get_data(as_text=True)
        identity = body.split('placeholder38-user-00038', 1)[1]
        assert '>mergeable<' in identity
        assert '>unidentified<' not in identity.split('</tr>', 1)[0]

    def test_the_identity_facet_offers_mergeable(self, auth_client,
                                                 committed_worklist_action,
                                                 merge_ready_email_user):
        body = auth_client.get(f'{URL}?origin=mergeable').get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        body = auth_client.get(f'{URL}?origin=placeholder').get_data(as_text=True)
        assert 'placeholder38-user-00038' not in body

    def test_view_only_sees_the_target_but_never_the_email(
            self, view_only_client, committed_worklist_action, merge_ready_email_user):
        body = view_only_client.get(URL).get_data(as_text=True)
        assert merge_ready_email_user in body
        assert 'user38@example.invalid' not in body
        assert 'xras_merge_form' not in body, 'view-only never sees the write'

    @pytest.fixture
    def index_without_the_placeholder(self, monkeypatch):
        """A published request index, built after the committed push, whose NCAR4227 roster
        no longer names the placeholder."""
        from sam.integration.xras_api import cache as xras_cache
        from datetime import timedelta
        monkeypatch.delenv('CACHE_REDIS_URL', raising=False)
        xras_cache._CACHE.reset_for_tests(disabled=False)
        # MySQL ROUNDS a DATETIME to the second, so the committed push can land up to a
        # second after a stamp taken now; the build must read as later than that push.
        xras_cache.store_requests_index({'generated_at': datetime.now() + timedelta(seconds=2),
                                         'rows': [{'request_number': 'NCAR4227',
                                                   'roster': [{'username': 'realname38'}]}]})
        yield
        xras_cache._CACHE.reset_for_tests(disabled=False)

    def test_a_placeholder_the_roster_no_longer_names_is_hidden(
            self, auth_client, committed_worklist_action, merge_ready_email_user,
            index_without_the_placeholder):
        """Only SAM's refused push names it: the row is history, and the header count agrees."""
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' not in body
        assert 'ready to merge' not in body
        assert '1 stale push hidden' in body


# ---------------------------------------------------------------------------
# The link to the Accounts queue
# ---------------------------------------------------------------------------

@pytest.fixture
def committed_account_request(app):
    """A committed `account_request` row for the fixture placeholder.

    Committed for the same reason as the rows above: the route reads through
    `db.session`. Keyed on `xras_username`, which is what the stamp matches
    (lower-cased on both sides). Deleted by primary key on the way out.
    """
    from webapp.extensions import db

    from sam.core.account_requests import CREATED_BY_SWEEP, AccountRequest

    with app.app_context():
        row = AccountRequest.create(
            db.session, email='user38@example.invalid', first_name='Ada',
            last_name='Invented', purpose='submission',
            xras_username='Placeholder38-User-00038',
            created_by=CREATED_BY_SWEEP, verified_by=CREATED_BY_SWEEP)
        row.claim('operator1')
        db.session.commit()
        request_id = row.account_request_id

    yield request_id

    with app.app_context():
        db.session.query(AccountRequest).filter(
            AccountRequest.account_request_id == request_id).delete()
        db.session.commit()


class TestTheQueueLink:
    """Each Pending Users row points at the `account_request` the sweep wrote
    for it, so the claim/dismiss state and controls are reachable from here."""

    def test_a_row_with_no_request_says_so(self, auth_client,
                                           committed_worklist_action):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'placeholder38-user-00038' in body
        assert 'No account request yet' in body
        assert '/admin/account-requests/' not in body

    def test_a_stamped_row_shows_its_state_and_controls(
            self, auth_client, committed_worklist_action, committed_account_request):
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'claimed · operator1' in body
        assert f'/admin/account-requests/{committed_account_request}/unclaim' in body
        assert f'/admin/account-requests/{committed_account_request}/dismiss-form' in body

    def test_view_only_sees_the_state_but_not_the_controls(
            self, view_only_client, monkeypatch, committed_worklist_action,
            committed_account_request):
        from webapp.utils import rbac
        real = rbac.get_user_permissions
        monkeypatch.setattr(rbac, 'get_user_permissions',
                            lambda user, *a, **k: {p for p in real(user, *a, **k)
                                                   if p not in (Permission.MANAGE_ACCOUNT_REQUESTS,
                                                                Permission.MANAGE_XRAS,
                                                                Permission.SYSTEM_ADMIN)})
        body = view_only_client.get(URL).get_data(as_text=True)
        assert 'claimed · operator1' in body, 'queue state is account state, not PII'
        assert f'/admin/account-requests/{committed_account_request}/' not in body

    def test_a_fulfilled_row_reads_fulfilled_without_controls(
            self, auth_client, app, committed_worklist_action, committed_account_request):
        from webapp.extensions import db
        from sam.core.account_requests import AccountRequest
        with app.app_context():
            db.session.get(AccountRequest, committed_account_request).user_id = 1
            db.session.commit()
        body = auth_client.get(URL).get_data(as_text=True)
        assert '>fulfilled</span>' in body and ': fulfilled' in body
        assert 'claimed · operator1' not in body
        assert f'/admin/account-requests/{committed_account_request}/' not in body


class TestAParkedActionIsNotGreen:
    """A ``manual`` pre-flight renders as a warning verdict, never as success."""

    @staticmethod
    def _publish(preflight, would_succeed, messages):
        from sam.integration.xras_api.cache import store_pending_worklist
        store_pending_worklist({
            'generated_at': datetime(2026, 8, 20), 'window_days': 90,
            'status': 'Approved', 'requests_seen': 1, 'requests_in_window': 1,
            'budget_exhausted': False, 'pending_push': 1,
            'pending_push_sample': [],
            'counts': {'total': 1, 'absent': 1, 'inactive': 0,
                       'placeholder': 0, 'reconciled': 0},
            'rows': [{'username': 'ghostparked', 'classification': 'absent',
                      'remedy': 'create', 'placeholder': False,
                      'roles': ('PI',), 'is_account_to_be_created': False,
                      'is_reconciled': None, 'person': None,
                      'sources': ['reports'],
                      'actions': [{'action_log_id': None,
                                   'request_number': 'NCAR9002',
                                   'action_type': 'Date Adjustment',
                                   'status': 'Approved', 'received_time': None,
                                   'submit_date': _recent_submit_date(),
                                   'source': 'reports',
                                   'would_succeed': would_succeed,
                                   'preflight_status': preflight,
                                   'reject_messages': list(messages)}]}],
        })

    @pytest.fixture
    def _configured(self, monkeypatch):
        monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '1')
        monkeypatch.setenv('XRAS_API_KEY', 'k')
        monkeypatch.setattr('sam.integration.xras_api.people.get_person',
                            lambda u: None)

    def _verdict(self, auth_client):
        body = auth_client.get(URL).get_data(as_text=True)
        start = body.index('xras-verdict')
        return body[body.rindex('<span', 0, start):body.index('</span>', start)]

    def test_manual_renders_the_warning_verdict_with_the_hand_tooltip(
            self, auth_client, _configured):
        self._publish('manual', False, ['no handler is registered for X'])
        cell = self._verdict(auth_client)
        assert 'Would park' in cell
        assert 'text-warning-emphasis' in cell
        assert 'fa-circle-pause' in cell
        assert 'text-success-emphasis' not in cell
        assert 'Needs hand-application: no handler is registered for X' in cell

    def test_manual_without_a_reason_still_says_hand_application(
            self, auth_client, _configured):
        self._publish('manual', False, [])
        assert 'title="Needs hand-application"' in self._verdict(auth_client)

    @pytest.mark.parametrize('preflight, word, tone', [
        ('rechecked', 'Would succeed', 'success'),
        ('failed', 'Would fail', 'danger'),
        ('incomplete', 'Incomplete', 'info'),
    ])
    def test_the_other_statuses_are_unchanged(
            self, auth_client, _configured, preflight, word, tone):
        self._publish(preflight, preflight == 'rechecked', [])
        cell = self._verdict(auth_client)
        assert word in cell
        assert f'text-{tone}-emphasis' in cell
        assert 'Needs hand-application' not in cell
