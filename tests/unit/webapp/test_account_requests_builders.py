"""The account-request message builders, unit-tested away from Flask.

The admin Send button and the weekly task both call `build_queue_summary`;
the public form and any resend both call `build_verify_message`. Each is
built once so the dedup key, the subject and the payload cannot drift --
and the sample contexts the template editor previews against are pinned to
the real builders' key sets.
"""

from datetime import date, datetime, timedelta

import pytest

from factories import (
    make_account_request,
    make_account_request_event,
    make_project,
    make_user,
)

from sam.core.users import User
from sam.notify.samples import sample_context
from sam.queries.account_notices import (
    ACCOUNT_KIND_SUBJECTS,
    build_invite_message,
    build_queue_summary,
    build_allocation_receipt_message,
    build_receipt_message,
    build_ticket_message,
    subject_token,
    ticket_subject,
    build_rejection_message,
    build_verify_message,
    invite_label,
    queue_summary_context,
)
from sam.queries.account_requests import request_views


OCC = datetime(2026, 9, 14, 8, 0)


def _dotted(mapping, prefix=''):
    names = set()
    for key, value in mapping.items():
        names.add(prefix + key)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            names |= _dotted(value[0], prefix + key + '.')
    return names


class TestQueueSummary:
    def test_the_context_matches_the_sample_shape(self, session):
        project = make_project(session)
        sponsor = make_user(session)
        event = make_account_request_event(session, project=project,
                                           accounts_needed_by=date(2026, 10, 5))
        rows = [
            make_account_request(session, purpose='enrollment', event=event,
                                 sponsor=sponsor, comment='first line\nsecond',
                                 when=datetime(2026, 9, 11)),
            make_account_request(session, purpose='submission',
                                 when=datetime(2026, 8, 8)).mark_requested(OCC),
        ]
        context = queue_summary_context(session, rows, occurrence=OCC,
                                        queue_url='https://sam/x')
        assert _dotted(context) == _dotted(sample_context('account_queue_summary'))
        assert context['total'] == 2
        assert context['new_count'] == 1 and context['waiting_count'] == 1
        assert context['oldest_days'] == 37
        assert context['by_purpose'] == [{'purpose': 'enrollment', 'count': 1},
                                         {'purpose': 'submission', 'count': 1}]
        event_out, = context['events']
        assert event_out['event_code'] == event.event_code
        assert event_out['project_code'] == project.projcode
        assert event_out['deadline'] == '2026-10-05' and event_out['count'] == 1
        first, second = context['rows']
        assert first['event_code'] == event.event_code, 'event group first'
        assert first['sponsor'] == sponsor.display_name
        assert first['note'] == 'first line', 'one line only'
        assert second['event_code'] == '' and second['sponsor'] == ''
        assert second['waiting_days'] == 37

    def test_the_message_is_keyed_on_the_day_and_the_address(self, session):
        rows = [make_account_request(session)]
        message = build_queue_summary(session, rows, recipient=' nusd@example.edu ',
                                      occurrence=OCC, requested_by='task:account_queue_digest')
        assert message.kind == 'account_queue_summary'
        assert message.recipient.address == 'nusd@example.edu'
        assert message.recipient.role == 'operator'
        assert message.dedup_key == 'account_queue_summary:2026-09-14:nusd@example.edu'
        assert message.subject == 'NCAR HPC account requests: 1 waiting, 1 new'
        assert message.requested_by == 'task:account_queue_digest'

    def test_rows_carry_the_invitation_status(self, session):
        """The digest says what the queue card says, from the one `invite_status`."""
        sponsor, now = make_user(session), datetime.now()

        def invited(sent=None):
            row = make_account_request(session, purpose='enrollment', sponsor=sponsor)
            return row.mark_invite_sent(sent) if sent else row
        awaiting = invited(now - timedelta(days=2))
        expired = invited(now - timedelta(days=45))
        unsent = invited()
        done = invited(now - timedelta(days=45))
        done.completed_at = datetime(2026, 9, 21, 11)
        plain = make_account_request(session)
        rows = [awaiting, expired, unsent, done, plain]
        want = ['awaiting invitee', 'link expired', 'link not sent', 'completed 2026-09-21', '']
        views = request_views(session, rows, resolutions={}, events={})
        assert [invite_label(v) for v in views] == want
        context = queue_summary_context(session, rows, occurrence=OCC)
        assert sorted(r['invite'] for r in context['rows']) == sorted(want)

    def test_an_empty_queue_still_builds(self, session):
        context = queue_summary_context(session, [], occurrence=OCC)
        assert context['total'] == 0 and context['oldest_days'] == 0
        assert context['rows'] == [] and context['events'] == []


class TestVerifyMessage:
    def test_the_context_carries_nothing_the_visitor_typed(self, session):
        row = make_account_request(session, first_name='Call', last_name='Me-Now',
                                   verified_by=None, organization='FREE MONEY')
        row.set_verification('a' * 64, datetime(2026, 9, 16, 12, 0))
        message = build_verify_message(row, verify_url='https://sam/register/verify/t',
                                       code='123456', expires_hours=48,
                                       event_name='WRF Tutorial')
        assert set(message.context) == set(sample_context('account_verify'))
        rendered_values = ' '.join(str(v) for v in message.context.values())
        assert 'Call' not in rendered_values and 'FREE' not in rendered_values
        assert message.context['event_name'] == 'WRF Tutorial'

    def test_the_agreement_travels_only_when_accepted(self, session):
        kwargs = dict(verify_url='u', code='000000', expires_hours=1,
                      eula_text='TERMS', eula_html='<p>TERMS</p>')
        row = make_account_request(session, verified_by=None)
        blank = build_verify_message(row, **kwargs).context
        assert (blank['eula_text'], blank['eula_html'], blank['eula_accepted_on']) == ('', '', '')
        row = make_account_request(session, verified_by=None,
                                   eula_accepted_at=datetime(2026, 9, 24, 9, 30),
                                   eula_sha='a' * 40)
        full = build_verify_message(row, **kwargs).context
        assert (full['eula_text'], full['eula_html']) == ('TERMS', '<p>TERMS</p>')
        assert full['eula_accepted_on'] == '2026-09-24'

    def test_the_key_changes_with_every_issue(self, session):
        row = make_account_request(session, verified_by=None)
        kwargs = dict(verify_url='u', code='000000', expires_hours=1)
        first = build_verify_message(row, **kwargs).dedup_key
        row.set_verification('b' * 64, datetime(2026, 9, 16, 13, 0))
        second = build_verify_message(row, **kwargs).dedup_key
        assert first != second
        assert second == f'account_verify:{row.account_request_id}:2026-09-16T13:00:00'

    def test_the_addressee_and_provenance(self, session):
        row = make_account_request(session, email='who@example.edu', verified_by=None)
        message = build_verify_message(row, verify_url='u', code='1', expires_hours=1)
        assert message.recipient.address == 'who@example.edu'
        assert message.recipient.role == 'user'
        assert message.entity == ('account_request', row.account_request_id)
        assert message.requested_by == 'self'
        assert message.subject == ACCOUNT_KIND_SUBJECTS['account_verify']


class TestRejectionMessage:
    def test_it_names_the_person_and_echoes_the_reason(self, session):
        row = make_account_request(session, first_name='Ada', last_name='Lovelace',
                                   email='ada@example.edu')
        row.reject('operator1', 'Roster full', clock=datetime(2026, 9, 17, 9, 30))
        message = build_rejection_message(row, requested_by='operator1',
                                          event_name='WRF Tutorial', project_code='SCSG0001')
        assert set(message.context) == set(sample_context('account_rejected'))
        assert message.context['name'] == 'Ada Lovelace'
        assert message.context['reason'] == 'Roster full'
        assert message.recipient.address == 'ada@example.edu'
        assert message.recipient.name == 'Ada Lovelace' and message.recipient.role == 'user'
        assert message.subject == ACCOUNT_KIND_SUBJECTS['account_rejected']
        assert message.entity == ('account_request', row.account_request_id)
        assert message.dedup_key == (
            f'account_rejected:{row.account_request_id}:2026-09-17T09:30:00')

    def test_a_second_reject_after_a_reopen_mints_a_new_key(self, session):
        row = make_account_request(session).reject('op', 'no', clock=datetime(2026, 9, 1))
        first = build_rejection_message(row, requested_by='op').dedup_key
        row.reopen().reject('op', 'still no', clock=datetime(2026, 9, 2))
        assert build_rejection_message(row, requested_by='op').dedup_key != first


    def test_a_preview_overrides_reason_and_closure_on_an_open_row(self, session):
        row = make_account_request(session)
        when = datetime(2026, 9, 24, 10, 0)
        preview = build_rejection_message(row, requested_by='op', reason='Typed',
                                          closed_at=when)
        assert preview.context['reason'] == 'Typed'
        assert preview.dedup_key == (
            f'account_rejected:{row.account_request_id}:2026-09-24T10:00:00')
        assert (row.state, row.closed_reason, row.closed_at) == ('submitted', None, None)

    def test_the_defaults_match_the_rows_own_values(self, session):
        row = make_account_request(session).reject('op', 'no', clock=datetime(2026, 9, 1))
        assert build_rejection_message(row, requested_by='op') == build_rejection_message(
            row, requested_by='op', reason='no', closed_at=datetime(2026, 9, 1))


class TestInviteMessage:
    SENT = datetime(2026, 9, 24, 9, 15, 30)

    def _build(self, row, event=None, **kw):
        return build_invite_message(
            row, invite_url='https://sam/register/invite/t', sent_at=self.SENT,
            sponsor_name='Jane Lead', projcode='SCSG0001', expires_days=30,
            event=event, requested_by='jlead', **kw)

    def test_the_context_matches_the_sample_and_leaves_the_note_out(self, session):
        row = make_account_request(session, first_name='Ada', last_name='Lovelace',
                                   comment='PRIVATE: for NUSD only')
        message = self._build(row)
        assert set(message.context) == set(sample_context('account_invite'))
        assert 'PRIVATE' not in ' '.join(str(v) for v in message.context.values())
        assert message.context['name'] == 'Ada Lovelace'
        assert message.context['sponsor_name'] == 'Jane Lead'
        assert message.context['event_name'] == '' and message.context['accounts_needed_by'] == ''

    def test_an_event_invite_carries_its_instructions_and_deadline(self, session):
        event = make_account_request_event(session, accounts_needed_by=date(2026, 10, 5),
                                           instructions='Bring a laptop.')
        row = make_account_request(session, purpose='enrollment', event=event)
        context = self._build(row, event=event).context
        assert context['event_name'] == event.name
        assert context['event_instructions'] == 'Bring a laptop.'
        assert context['accounts_needed_by'] == '2026-10-05'

    def test_keyed_on_the_stamp_the_link_is_bound_to(self, session):
        row = make_account_request(session, email='inv@example.edu')
        message = self._build(row)
        assert message.kind == 'account_invite'
        assert message.dedup_key == (
            f'account_invite:{row.account_request_id}:2026-09-24T09:15:30')
        assert message.recipient.address == 'inv@example.edu'
        assert message.recipient.role == 'user'
        assert message.entity == ('account_request', row.account_request_id)
        assert message.projcode == 'SCSG0001' and message.requested_by == 'jlead'
        assert message.subject == ACCOUNT_KIND_SUBJECTS['account_invite']


class TestAllocationReceiptMessage:
    """A visitor's receipt for the allocation request filed at /request."""

    def _message(self, session, **kw):
        row = make_account_request(session, first_name='Ada', last_name='Lovelace',
                                   email='ada@example.edu')
        return row, build_allocation_receipt_message(
            row, submission_id=77, title='Snowpack ensembles',
            allocation_type='Small Allocation (University)',
            resources=[{'name': 'Derecho', 'amount': '500,000', 'units': 'core-hours'}],
            status_url='https://sam.example/request/status/tok', status_days=365,
            submitted_at=datetime(2026, 11, 18, 9, 30), cadence='Continuous', **kw)

    def test_the_context_matches_the_sample_and_is_keyed_on_the_submission(self, session):
        row, message = self._message(session, request_number='NCAR4477')
        assert set(message.context) == set(sample_context('allocation_request_received'))
        assert message.recipient.address == 'ada@example.edu'
        assert (message.context['name'], message.context['submitted_on']) == (
            'Ada Lovelace', '2026-11-18')
        assert message.entity == ('account_request', row.account_request_id)
        assert message.dedup_key == 'allocation_request_received:77'
        assert message.subject == 'Your NCAR allocation request has been received (NCAR4477)'

    def test_no_number_yet_leaves_it_out_of_the_subject(self, session):
        _, message = self._message(session, request_number=None)
        assert message.subject == ACCOUNT_KIND_SUBJECTS['allocation_request_received']
        assert message.context['request_number'] == ''

    def test_both_bodies_render_the_number_the_amounts_and_the_link(self, session):
        from sam.notify.render import TemplateRenderer
        _, message = self._message(session, request_number='NCAR4477')
        renderer = TemplateRenderer()
        for suffix in ('txt', 'html'):
            body = renderer.env.get_template(
                f'allocation_request_received.{suffix}').render(**message.context)
            assert 'NCAR4477' in body and 'Derecho: 500,000 core-hours' in body
            assert 'https://sam.example/request/status/tok' in body and '365 days' in body
            assert 'not a decision' in ' '.join(body.split())


class TestReceiptMessage:

    def test_the_context_matches_the_sample_and_names_the_invitee(self, session):
        row = make_account_request(session, first_name='Ada', last_name='Lovelace',
                                   email='ada@example.edu',
                                   eula_accepted_at=datetime(2026, 9, 24, 9, 30),
                                   eula_sha='a' * 40)
        row.completed_at = datetime(2026, 9, 24, 9, 31)
        message = build_receipt_message(row, project_code='SCSG0001', event_name='WRF',
                                        sponsor_name='Jane Lead', eula_text='TERMS',
                                        eula_html='<p>TERMS</p>')
        assert set(message.context) == set(sample_context('account_request_received'))
        assert message.recipient.address == 'ada@example.edu'
        assert message.context['name'] == 'Ada Lovelace'
        assert message.context['eula_text'] == 'TERMS'
        assert message.projcode == 'SCSG0001'
        assert message.entity == ('account_request', row.account_request_id)
        assert message.dedup_key == (
            f'account_request_received:{row.account_request_id}:2026-09-24T09:31:00')
        assert message.subject == ACCOUNT_KIND_SUBJECTS['account_request_received']

    def test_a_transient_row_previews_with_an_open_key(self):
        from sam.core.account_requests import AccountRequest
        row = AccountRequest(email='x@example.edu', first_name='X', last_name='Y')
        assert build_receipt_message(row).dedup_key == 'account_request_received:None:open'


class TestTicketMessage:

    def _view(self, session, row):
        from sam.queries.account_requests import events_for, request_views
        return request_views(session, [row], resolutions={},
                             events=events_for(session, [row]))[0]

    def test_the_subject_prefers_the_event_code_over_the_project(self):
        assert ticket_subject('Ada Lovelace', request_id=41, event_code='WRF-OCT',
                              project_code='SCSG0001') == \
            "New HPC User Request 'Ada Lovelace' for WRF-OCT [SAM-AR-41]"
        assert ticket_subject('Ada Lovelace', request_id=41, project_code='SCSG0001') == \
            "New HPC User Request 'Ada Lovelace' for SCSG0001 [SAM-AR-41]"
        assert ticket_subject('Ada Lovelace', request_id=41) == \
            "New HPC User Request 'Ada Lovelace' [SAM-AR-41]"

    def test_the_subject_token_is_the_jql_handle(self):
        # Jira's phrase search matches whole tokens: "SAM-AR-4" must not find 41.
        assert subject_token(41) == '[SAM-AR-41]'
        assert subject_token(4) not in subject_token(41)

    def test_the_context_matches_the_sample_and_the_envelope_is_the_configured_person(
            self, session):
        from tests.factories.account_requests import make_account_request_event
        event = make_account_request_event(session)
        sponsor = session.query(User).filter(User.is_active).first()
        row = make_account_request(session, first_name='Ada', last_name='Lovelace',
                                   purpose='enrollment', event=event, sponsor=sponsor,
                                   phone='+44 20 7946 0000', organization='Example U',
                                   purpose_note='  two\nlines ', orcid='0000-0002-1825-0097',
                                   eula_accepted_at=datetime(2026, 9, 24, 9, 30),
                                   eula_sha='5c2cca1c8b5180f791670276d5bb55832ba6a2e2')
        message = build_ticket_message(row, view=self._view(session, row),
                                       recipient=' help@example.invalid ',
                                       sender='person@ucar.edu', queue_url='https://sam/q',
                                       requested_by='benkirk')
        assert set(message.context) == set(sample_context('account_ticket'))
        assert message.recipient.address == 'help@example.invalid'
        assert message.recipient.role == 'operator'
        assert message.sender == 'person@ucar.edu'
        assert message.subject == (f"New HPC User Request 'Ada Lovelace' for {event.event_code}"
                                   f" [SAM-AR-{row.account_request_id}]")
        ctx = message.context
        assert ctx['requested_via'] == f'invitation by {sponsor.display_name}'
        assert ctx['event_code'] == event.event_code and ctx['deadline']
        assert ctx['eula_accepted_on'] == '2026-09-24' and ctx['eula_sha7'] == '5c2cca1'
        assert ctx['note'] == 'two lines'
        assert ctx['request_id'] == row.account_request_id
        assert message.dedup_key == f'account_ticket:{row.account_request_id}'
        assert message.entity == ('account_request', row.account_request_id)
        assert message.requested_by == 'benkirk'

    def _body(self, session, row):
        from sam.notify.render import TemplateRenderer
        message = build_ticket_message(row, view=self._view(session, row),
                                       recipient='help@example.invalid', requested_by='op')
        body = TemplateRenderer().env.get_template('account_ticket.txt').render(
            **message.context)
        return message, ' '.join(body.split())

    def test_an_enrollment_says_the_membership_waits_on_a_matching_email(self, session):
        row = make_account_request(session, purpose='enrollment')
        message, body = self._body(session, row)
        assert message.context['auto_enroll'] is True
        assert 'Create the account only' in body
        assert 'ONLY IF the new account carries this email' in body
        assert row.email in body.split('primary or a secondary address:')[1]
        assert 'NOT added' in body

    def test_a_standalone_request_has_no_membership_line(self, session):
        message, body = self._body(session, make_account_request(session))
        assert message.context['auto_enroll'] is False
        assert 'Create the account only' not in body

    def test_a_self_registration_without_an_agreement(self, session):
        row = make_account_request(session, by='self', verified_by='self')
        message = build_ticket_message(row, view=self._view(session, row),
                                       recipient='help@example.invalid', requested_by='self')
        assert message.subject == (f"New HPC User Request '{row.display_name}'"
                                   f" [SAM-AR-{row.account_request_id}]")
        assert message.context['requested_via'].startswith('self-registration')
        assert message.context['eula_accepted_on'] == '' and message.context['eula_sha7'] == ''
        assert message.sender is None, 'falls back to MAIL_DEFAULT_FROM'

    @pytest.mark.parametrize('verified_by,expected', [
        ('self', 'self-registration (email address verified)'),
        ('oper1', 'self-registration (address vouched for by oper1)'),
        (None, 'self-registration (email address not verified)'),
    ])
    def test_the_via_line_names_who_verified(self, session, verified_by, expected):
        row = make_account_request(session, by='self', verified_by=verified_by)
        message = build_ticket_message(row, view=self._view(session, row),
                                       recipient='help@example.invalid', requested_by='x')
        assert message.context['requested_via'] == expected

    def test_it_renders_as_text_only(self, session):
        from sam.notify.render import TemplateRenderer
        row = make_account_request(session, first_name='Ada', last_name='Lovelace')
        message = build_ticket_message(row, view=self._view(session, row),
                                       recipient='help@example.invalid', requested_by='x')
        rendered = TemplateRenderer().render(message)
        assert rendered.html is None and rendered.template_html is None
        assert 'Name:            Ada Lovelace' in rendered.text
        assert 'Sponsor:' not in rendered.text and 'Note:' not in rendered.text
