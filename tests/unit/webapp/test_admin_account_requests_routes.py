"""Admin -> Accounts: the account-request queue routes.

House rule: HTTP tests cover auth, validation, 404 and render smoke; the
writes (claim, dismiss, reconcile) are covered at the model and manage
layers. Route handlers use Flask-SQLAlchemy's own session, so a factory row
built on the test session is invisible to them anyway.
"""

import pytest

from webapp.utils.rbac import Permission



@pytest.fixture
def committed_request(app):
    """A committed open request the route handlers' session can see."""
    from sam.core.account_requests import AccountRequest
    from webapp.extensions import db

    with app.app_context():
        row = AccountRequest.create(
            db.session, email='zz.reject.test@example.invalid', first_name='Rae',
            last_name='Jekt', purpose='standalone', created_by='operator1',
            verified_by='operator1')
        db.session.commit()
        row_id = row.account_request_id

    yield row_id

    with app.app_context():
        db.session.query(AccountRequest).filter(
            AccountRequest.account_request_id == row_id).delete()
        db.session.commit()


@pytest.fixture
def sending_notifier(monkeypatch):
    """A mailer that reports `sent`; what it was handed is `.delivered`."""
    from sam.notify import NotifyConfig, Notifier, NullTransport

    transport = NullTransport()
    monkeypatch.setattr(
        'webapp.dashboards.admin.account_requests_routes.get_notifier',
        lambda **_: Notifier(config=NotifyConfig(enabled=True, transport='null'),
                             transport=transport, ledger=None))
    return transport


@pytest.fixture
def unverified_request(app):
    """A committed self-registration whose address the mail round trip never confirmed."""
    from sam.core.account_requests import CREATED_BY_SELF, AccountRequest
    from webapp.extensions import db

    with app.app_context():
        row = AccountRequest.create(
            db.session, email='zz.vouch.test@example.invalid', first_name='Vou',
            last_name='Ched', purpose='standalone', created_by=CREATED_BY_SELF)
        db.session.commit()
        row_id = row.account_request_id

    yield row_id

    with app.app_context():
        db.session.query(AccountRequest).filter(
            AccountRequest.account_request_id == row_id).delete()
        db.session.commit()


@pytest.fixture
def ticket_mailer(app, monkeypatch):
    from sam.notify.base import DeliveryResult
    monkeypatch.setitem(app.config, 'NOTIFY_ACCOUNT_TICKET_TO', 'help@example.invalid')

    class _Recorder:
        messages = []

        def send(self, message, **_):
            self.messages.append(message)
            return DeliveryResult(ok=True, status='sent', message=message)
    recorder = _Recorder()
    monkeypatch.setattr('webapp.register.handoff_mail.get_notifier', lambda **_: recorder)
    return recorder


def _row_state(app, row_id):
    from sam.core.account_requests import AccountRequest
    from webapp.extensions import db
    with app.app_context():
        row = db.session.get(AccountRequest, row_id)
        db.session.refresh(row)
        return row.state, row.closed_reason, row.closure_notified_at

PAGE = '/admin/account-requests'
FRAGMENT = '/admin/account-requests/fragment'
MISSING = 99_999_999


@pytest.fixture
def no_queue_client(auth_client, monkeypatch):
    """`benkirk` without MANAGE_ACCOUNT_REQUESTS (and without SYSTEM_ADMIN,
    which would grant everything): an admin-dashboard user who must be
    403'd off this page."""
    from webapp.utils import rbac

    real = rbac.get_user_permissions

    def _without(user):
        return {p for p in real(user)
                if p not in (Permission.MANAGE_ACCOUNT_REQUESTS, Permission.SYSTEM_ADMIN)}

    monkeypatch.setattr(rbac, 'get_user_permissions', _without)
    return auth_client


class TestThePermissionBoundary:

    @pytest.mark.parametrize('path', [PAGE, FRAGMENT,
                                      f'/admin/account-requests/{MISSING}/dismiss-form'])
    def test_anonymous_is_refused(self, client, path):
        assert client.get(path).status_code in (302, 401, 403)

    @pytest.mark.parametrize('path', [PAGE, FRAGMENT,
                                      f'/admin/account-requests/{MISSING}/dismiss-form'])
    def test_without_the_permission_is_403(self, no_queue_client, path):
        assert no_queue_client.get(path).status_code == 403

    @pytest.mark.parametrize('path', [
        f'/admin/account-requests/{MISSING}/claim',
        f'/admin/account-requests/{MISSING}/dismiss',
        '/admin/account-requests/reconcile',
        '/admin/account-requests/digest',
    ])
    def test_without_the_permission_cannot_post(self, no_queue_client, path):
        assert no_queue_client.post(path, data={'reason': 'x'}).status_code == 403

    # Two tests, not one: `no_queue_client` monkeypatches the permission
    # reader and returns the SAME client, so requesting both fixtures in one
    # test would strip the permission from `auth_client` too.

    def test_the_tab_is_drawn_for_the_holder(self, auth_client):
        assert b'href="/admin/account-requests"' in auth_client.get('/admin/contracts').data

    def test_the_tab_is_hidden_without_the_permission(self, no_queue_client):
        """Cosmetic gate on top of the route gate: the nav entry is hidden
        from a user who would only be 403'd by it."""
        page = no_queue_client.get('/admin/contracts')
        assert page.status_code == 200
        assert b'href="/admin/account-requests"' not in page.data


class TestRenderSmoke:

    def test_the_page_renders_with_its_filter_form_and_modal_shell(self, auth_client):
        resp = auth_client.get(PAGE)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'Account requests' in html
        assert 'id="account-requests-filters"' in html
        assert 'id="auditDetailsModal"' in html
        for dim in ('state', 'purpose', 'origin', 'readiness', 'event'):
            assert f'name="{dim}" multiple hidden' in html, dim

    def test_the_fragment_renders(self, auth_client):
        resp = auth_client.get(FRAGMENT)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'Reconcile' in html and 'Send to NUSD' in html

    def test_the_fragment_honors_the_view_switch_and_sort(self, auth_client):
        resp = auth_client.get(FRAGMENT + '?show_all=1&sort_by=waiting&sort_dir=desc'
                               '&state=submitted&search=zz_nobody')
        assert resp.status_code == 200
        assert 'checked' in resp.get_data(as_text=True)


class TestNotFound:

    def test_a_missing_request_404s_the_one_click_posts(self, auth_client):
        for verb in ('claim', 'unclaim', 'verify', 'reopen'):
            resp = auth_client.post(f'/admin/account-requests/{MISSING}/{verb}')
            assert resp.status_code == 404, verb
            assert 'HX-Trigger' not in resp.headers

    def test_a_missing_request_in_a_modal_answers_200_not_found(self, auth_client):
        resp = auth_client.get(f'/admin/account-requests/{MISSING}/dismiss-form')
        assert resp.status_code == 200
        assert 'not found' in resp.get_data(as_text=True).lower()

    def test_a_missing_request_404s_the_reason_posts(self, auth_client):
        for verb in ('dismiss', 'reject'):
            resp = auth_client.post(f'/admin/account-requests/{MISSING}/{verb}',
                                    data={'reason': 'dup'})
            assert resp.status_code == 404, verb


class TestGuards:

    def test_the_digest_refuses_without_a_recipient(self, auth_client, app, monkeypatch):
        monkeypatch.delenv('NOTIFY_ACCOUNT_QUEUE_TO', raising=False)
        monkeypatch.setitem(app.config, 'NOTIFY_ACCOUNT_QUEUE_TO', '')
        resp = auth_client.post('/admin/account-requests/digest')
        assert resp.status_code == 200
        assert 'No digest recipient' in resp.get_data(as_text=True)
        assert 'refreshAccountQueue' not in resp.headers.get('HX-Trigger', '')

    def test_reconcile_answers_with_the_reload_trigger(self, auth_client):
        resp = auth_client.post('/admin/account-requests/reconcile')
        assert resp.status_code == 200
        assert 'refreshAccountQueue' in resp.headers.get('HX-Trigger', '')

    def test_reconcile_merges_new_accounts_behind_the_visitor_lever(self, auth_client,
                                                                     monkeypatch):
        from sam.integration.xras_api.config import XrasApiConfig
        from sam.manage import xras_remediation
        calls = []
        monkeypatch.setattr(xras_remediation, 'merge_fulfilled_visitors', lambda f, **kw: (
            calls.append(kw) or {'due': 1, 'waiting': 0, 'failed': 0,
                                 'merged': [('samr1-user-a1b2c3', 'real', [55])]}))
        auth_client.post('/admin/account-requests/reconcile')
        assert calls == [], 'the lever off merges nothing'
        monkeypatch.setattr(XrasApiConfig, 'visitor_merge_configured', True)
        html = auth_client.post('/admin/account-requests/reconcile').get_data(as_text=True)
        assert calls[0]['operator'] == 'benkirk'
        assert '1 placeholder(s) merged into their new account' in html


class TestRejectNotice:
    """The notice is the operator's choice: no box, no mail."""

    def test_the_reject_form_offers_the_box_and_dismiss_does_not(
            self, auth_client, committed_request):
        reject = auth_client.get(
            f'/admin/account-requests/{committed_request}/reject-form').get_data(as_text=True)
        dismiss = auth_client.get(
            f'/admin/account-requests/{committed_request}/dismiss-form').get_data(as_text=True)
        assert 'name="notify"' in reject
        assert 'name="notify"' not in dismiss

    def test_without_the_box_nothing_is_mailed(self, auth_client, app,
                                               committed_request, sending_notifier):
        resp = auth_client.post(f'/admin/account-requests/{committed_request}/reject',
                                data={'reason': 'not eligible'})
        assert resp.status_code == 200
        assert 'refreshAccountQueue' in resp.headers.get('HX-Trigger', '')
        assert sending_notifier.delivered == []
        assert _row_state(app, committed_request) == ('rejected', 'not eligible', None)

    def test_with_the_box_one_notice_leaves_and_is_stamped(
            self, auth_client, app, committed_request, sending_notifier):
        resp = auth_client.post(f'/admin/account-requests/{committed_request}/reject',
                                data={'reason': 'not eligible', 'notify': '1'})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'Rejected Rae Jekt' in html and 'Notice sent' in html
        (message, _rendered), = sending_notifier.delivered
        assert message.kind == 'account_rejected'
        assert message.recipient.address == 'zz.reject.test@example.invalid'
        assert message.context['reason'] == 'not eligible'
        state, reason, notified = _row_state(app, committed_request)
        assert state == 'rejected' and notified is not None

    def test_a_suppressed_notice_is_reported_and_not_stamped(
            self, auth_client, app, committed_request, monkeypatch):
        from sam.notify import NotifyConfig, Notifier, NullTransport
        monkeypatch.setattr(
            'webapp.dashboards.admin.account_requests_routes.get_notifier',
            lambda **_: Notifier(config=NotifyConfig(enabled=False),
                                 transport=NullTransport(), ledger=None))
        resp = auth_client.post(f'/admin/account-requests/{committed_request}/reject',
                                data={'reason': 'not eligible', 'notify': '1'})
        assert resp.status_code == 200
        assert 'mail is off' in resp.get_data(as_text=True)
        assert _row_state(app, committed_request)[2] is None


def _refuse(*_a, **_kw):
    raise AssertionError('a preview must not do this')


class TestRejectPreview:
    """POSTed from the open reject form with its current values; writes nothing."""

    def _url(self, request_id):
        return f'/admin/account-requests/{request_id}/reject-preview'

    def test_the_form_carries_a_preview_button_and_pane(self, auth_client,
                                                        committed_request):
        html = auth_client.get(
            f'/admin/account-requests/{committed_request}/reject-form').get_data(as_text=True)
        assert f'hx-post="{self._url(committed_request)}"' in html
        assert 'id="rejectPreviewPane"' in html

    def test_no_reason_asks_for_one(self, auth_client, committed_request):
        resp = auth_client.post(self._url(committed_request), data={'reason': ' '})
        assert resp.status_code == 200
        assert 'Type a reason' in resp.get_data(as_text=True)

    def test_it_renders_the_typed_reason_and_writes_nothing(
            self, auth_client, app, committed_request, monkeypatch):
        from sam.notify.ledger import NotificationLedger
        monkeypatch.setattr(NotificationLedger, 'record', _refuse)
        resp = auth_client.post(self._url(committed_request),
                                data={'reason': 'zz-preview-reason', 'notify': '1'})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'zz-preview-reason' in html
        assert 'Your NCAR HPC account request' in html
        assert _row_state(app, committed_request) == ('submitted', None, None)

    def test_a_missing_request_answers_200(self, auth_client):
        resp = auth_client.post(self._url(MISSING), data={'reason': 'x'})
        assert resp.status_code == 200
        assert 'not found' in resp.get_data(as_text=True).lower()

    def test_it_is_guarded_like_the_send(self, no_queue_client):
        assert no_queue_client.post(self._url(MISSING),
                                    data={'reason': 'x'}).status_code == 403


class TestDigestPreview:
    """Two steps: the card opens this modal body; its Send posts the digest."""

    URL = '/admin/htmx/account-requests/digest-preview'

    @pytest.fixture
    def recipient(self, app, monkeypatch):
        monkeypatch.setitem(app.config, 'NOTIFY_ACCOUNT_QUEUE_TO', 'nusd@example.invalid')
        return 'nusd@example.invalid'

    @pytest.fixture
    def only_our_row(self, app, committed_request, monkeypatch):
        """Scope the queue to the committed row, so no snapshot row is touched."""
        from sam.core.account_requests import AccountRequest
        monkeypatch.setattr(
            'webapp.dashboards.admin.account_requests_routes.queue_requests',
            lambda session: [session.get(AccountRequest, committed_request)])
        return committed_request

    def test_the_card_opens_the_preview_instead_of_posting(self, auth_client):
        html = auth_client.get(FRAGMENT).get_data(as_text=True)
        assert 'hx-get="/admin/htmx/account-requests/digest-preview"' in html
        assert 'Send the open queue' not in html          # the hx-confirm is gone

    def test_it_renders_the_digest_without_reconciling(
            self, auth_client, app, recipient, only_our_row, monkeypatch):
        from sam.notify.ledger import NotificationLedger
        monkeypatch.setattr(
            'webapp.dashboards.admin.account_requests_routes.reconcile_account_requests',
            _refuse)
        monkeypatch.setattr(NotificationLedger, 'record', _refuse)
        resp = auth_client.get(self.URL)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'id="digestPreviewPane"' in html
        assert 'NCAR HPC account requests: 1 waiting' in html
        assert 'hx-post="/admin/account-requests/digest"' in html

    def test_no_recipient_is_explained_and_offers_no_send(self, auth_client, app,
                                                          monkeypatch):
        monkeypatch.delenv('NOTIFY_ACCOUNT_QUEUE_TO', raising=False)
        monkeypatch.setitem(app.config, 'NOTIFY_ACCOUNT_QUEUE_TO', '')
        html = auth_client.get(self.URL).get_data(as_text=True)
        assert 'No digest recipient' in html
        assert 'hx-post' not in html

    def test_it_is_guarded_like_the_send(self, no_queue_client):
        assert no_queue_client.get(self.URL).status_code == 403

    def test_a_successful_send_closes_the_modal(self, auth_client, recipient,
                                                only_our_row, sending_notifier,
                                                monkeypatch):
        monkeypatch.setattr(
            'webapp.dashboards.admin.account_requests_routes.reconcile_account_requests',
            lambda *a, **k: None)
        resp = auth_client.post('/admin/account-requests/digest')
        assert resp.status_code == 200
        triggers = resp.headers.get('HX-Trigger', '')
        assert 'closeActiveModal' in triggers and 'refreshAccountQueue' in triggers
        assert len(sending_notifier.delivered) == 1


class TestOperatorVerify:

    def test_vouching_puts_the_row_in_the_queue_and_files_the_ticket(
            self, auth_client, app, unverified_request, ticket_mailer):
        from sam.core.account_requests import AccountRequest
        from webapp.extensions import db
        resp = auth_client.post(f'/admin/account-requests/{unverified_request}/verify')
        assert resp.status_code == 200 and 'now in the queue' in resp.get_data(as_text=True)
        with app.app_context():
            row = db.session.get(AccountRequest, unverified_request)
            db.session.refresh(row)
            assert row.verified_by == 'benkirk'
        ticket, = ticket_mailer.messages
        assert ticket.kind == 'account_ticket'
        assert ticket.subject == f"New HPC User Request 'Vou Ched' [SAM-AR-{unverified_request}]"
        assert ticket.requested_by == 'benkirk'

    def test_vouching_a_held_request_files_no_ticket(self, auth_client, app, ticket_mailer):
        """A visitor's /request row: its ticket waits for the approved request."""
        from sam.core.account_requests import CREATED_BY_SELF, AccountRequest
        from webapp.extensions import db
        with app.app_context():
            row = AccountRequest.create(
                db.session, email='zz.vouch.held@example.invalid', first_name='Hel',
                last_name='D', purpose='submission', created_by=CREATED_BY_SELF)
            db.session.commit()
            row_id = row.account_request_id
            assert row.is_held
        try:
            resp = auth_client.post(f'/admin/account-requests/{row_id}/verify')
            assert resp.status_code == 200 and 'choose Continue' in resp.get_data(as_text=True)
            assert ticket_mailer.messages == []
        finally:
            with app.app_context():
                db.session.query(AccountRequest).filter(
                    AccountRequest.account_request_id == row_id).delete()
                db.session.commit()

    def test_an_unverified_row_shows_when_its_code_expires(self, auth_client, app,
                                                           unverified_request):
        from datetime import datetime
        from sam.core.account_requests import AccountRequest
        from webapp.extensions import db
        with app.app_context():
            db.session.get(AccountRequest, unverified_request).set_verification(
                'x' * 64, datetime(2031, 1, 2, 3, 4))
            db.session.commit()
        html = auth_client.get(f'{FRAGMENT}?request={unverified_request}').get_data(as_text=True)
        assert 'address not verified</span> (code expires 2031-01-02 03:04)' in html


class TestTheTicketDeepLink:
    """``?request=<id>``, the link NUSD's ticket carries, pins the card to one row."""

    def test_the_page_shell_carries_the_pin_into_the_first_load(self, auth_client):
        html = auth_client.get(f'{PAGE}?request=42').get_data(as_text=True)
        assert f'hx-get="{FRAGMENT}?request=42"' in html
        assert f'hx-get="{FRAGMENT}"' in auth_client.get(PAGE).get_data(as_text=True)

    def test_a_pinned_row_shows_alone_whatever_its_state(self, auth_client, app,
                                                         committed_request):
        from sam.core.account_requests import AccountRequest
        from webapp.extensions import db
        with app.app_context():
            db.session.get(AccountRequest, committed_request).reject('benkirk', 'dup')
            db.session.commit()
        html = auth_client.get(f'{FRAGMENT}?request={committed_request}').get_data(as_text=True)
        assert f'Showing request #{committed_request} only' in html
        assert f'id="account-request-{committed_request}"' in html
        assert html.count('id="account-request-') == 1
        assert 'Show the queue' in html and f'href="{PAGE}"' in html

    def test_a_missing_id_says_so(self, auth_client):
        html = auth_client.get(f'{FRAGMENT}?request={MISSING}').get_data(as_text=True)
        assert f'Request #{MISSING} does not exist' in html
        assert 'id="account-request-' not in html


@pytest.fixture
def sweep_request(app):
    """A committed sweep row whose project does not exist yet (XRAS Approved Pending Projects)."""
    from sam.core.account_requests import CREATED_BY_SWEEP, PURPOSE_SUBMISSION, AccountRequest
    from webapp.extensions import db

    with app.app_context():
        row = AccountRequest.create(
            db.session, email='zz.pending.test@example.invalid', first_name='Pen',
            last_name='Ding', purpose=PURPOSE_SUBMISSION, xras_username='Zz-Pending-User',
            created_by=CREATED_BY_SWEEP, verified_by=CREATED_BY_SWEEP)
        db.session.commit()
        row_id = row.account_request_id

    yield row_id

    with app.app_context():
        db.session.query(AccountRequest).filter(
            AccountRequest.account_request_id == row_id).delete()
        db.session.commit()


def _pending_feed(monkeypatch, *numbers):
    """The request index names the sweep row's user, in another spelling, on these requests."""
    rows = [{'request_number': n, 'roster': [{'username': 'zz-pending-user'}]} for n in numbers]
    monkeypatch.setattr('sam.integration.xras_api.cache.load_requests_index',
                        lambda: {'rows': rows})


class TestTheRequestBehindAPendingRow:
    """No project yet: the cell names the XRAS request, and opens it for MANAGE_XRAS."""

    def test_the_number_is_plain_text_while_xras_is_unconfigured(
            self, auth_client, monkeypatch, sweep_request):
        _pending_feed(monkeypatch, 'NCAR4227')
        html = auth_client.get(f'{FRAGMENT}?request={sweep_request}').get_data(as_text=True)
        assert 'Project or Request' in html
        assert '<span class="font-monospace" title="No SAM project' in html and 'NCAR4227' in html
        assert 'xras_request_detail' not in html
        assert 'id="xrasModal"' not in auth_client.get(PAGE).get_data(as_text=True)

    def test_a_configured_xras_opens_the_request_dialog_in_place(
            self, auth_client, monkeypatch, sweep_request):
        _pending_feed(monkeypatch, 'NCAR4227', 'NCAR4228', 'NCAR4227', 'NCAR4229')
        monkeypatch.setattr('sam.integration.xras_api.xras_api_configured', lambda: True)
        html = auth_client.get(f'{FRAGMENT}?request={sweep_request}').get_data(as_text=True)
        assert 'hx-get="/allocations/xras_request_detail/NCAR4227"' in html
        assert 'data-bs-target="#xrasModal"' in html
        assert 'NCAR4229' not in html and '+1' in html
        page = auth_client.get(PAGE).get_data(as_text=True)
        assert 'id="xrasModal"' in page and 'id="xrasModalFooter"' in page

    def test_no_pending_rows_reads_nothing(self, auth_client, monkeypatch, committed_request):
        def _refuse(*_a, **_kw):
            raise AssertionError('looked up request numbers with no pending row')
        monkeypatch.setattr('sam.queries.xras_requests.request_numbers_by_username', _refuse)
        assert auth_client.get(f'{FRAGMENT}?request={committed_request}').status_code == 200


class TestAFulfilledRowIsDone:
    """Under "Show everything" a fulfilled row says so and offers no queue actions."""

    def _fulfil(self, app, row_id, user_id):
        from sam.core.account_requests import AccountRequest
        from webapp.extensions import db
        with app.app_context():
            db.session.get(AccountRequest, row_id).user_id = user_id
            db.session.commit()

    def test_fulfilled_reads_fulfilled_without_actions(self, auth_client, app, sweep_request):
        html = auth_client.get(f'{FRAGMENT}?request={sweep_request}').get_data(as_text=True)
        assert '>open</span>' in html and 'aria-label="Claim"' in html
        self._fulfil(app, sweep_request, 1)
        html = auth_client.get(f'{FRAGMENT}?request={sweep_request}').get_data(as_text=True)
        assert '>fulfilled</span>' in html and '>open</span>' not in html
        assert 'aria-label="Claim"' not in html and 'aria-label="Dismiss"' not in html


@pytest.fixture
def unsent_invite(app):
    """A committed sponsor invitation whose link never went out."""
    from sam.core.account_requests import AccountRequest
    from sam.core.users import User
    from sam.projects.projects import Project
    from webapp.extensions import db

    with app.app_context():
        project = db.session.query(Project).filter(Project.is_active).first()
        sponsor = User.get_by_username(db.session, 'benkirk')
        row = AccountRequest.create(
            db.session, email='zz.unsent.invite@example.invalid', first_name='Una',
            last_name='Sent', purpose='enrollment', project_id=project.project_id,
            sponsor_user_id=sponsor.user_id, created_by='benkirk', verified_by='benkirk')
        db.session.commit()
        row_id = row.account_request_id

    yield row_id

    with app.app_context():
        db.session.query(AccountRequest).filter(
            AccountRequest.account_request_id == row_id).delete()
        db.session.commit()


class TestAStalledInvitation:
    """The queue says why a sponsor row is stuck and offers the link from the row."""

    def test_the_row_says_not_sent_and_offers_send(self, auth_client, unsent_invite):
        html = auth_client.get(f'{FRAGMENT}?request={unsent_invite}').get_data(as_text=True)
        assert 'Invitation link never sent' in html
        assert 'aria-label="Send invitation"' in html
        assert f'/requests/{unsent_invite}/invite-preview' in html
        assert 'data-bs-target="#invitationModal"' in html

    def test_the_invitation_facet_counts_it(self, auth_client, unsent_invite):
        html = auth_client.get(f'{FRAGMENT}?request={unsent_invite}').get_data(as_text=True)
        assert 'Link not sent' in html
        html = auth_client.get(f'{FRAGMENT}?request={unsent_invite}&invite=awaiting'
                               ).get_data(as_text=True)
        assert f'id="account-request-{unsent_invite}"' not in html

    def test_the_page_carries_the_dialog_shell(self, auth_client):
        assert 'id="invitationModal"' in auth_client.get(PAGE).get_data(as_text=True)

    def test_no_send_and_no_shell_with_invitations_off(self, auth_client, app, unsent_invite,
                                                       monkeypatch):
        monkeypatch.setitem(app.config, 'ACCOUNT_INVITATIONS_ENABLED', False)
        html = auth_client.get(f'{FRAGMENT}?request={unsent_invite}').get_data(as_text=True)
        assert 'aria-label="Send invitation"' not in html
        assert 'id="invitationModal"' not in auth_client.get(PAGE).get_data(as_text=True)
