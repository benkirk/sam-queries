"""The ``account`` notification family's message builders.

Both consumers of each kind (the admin Send button and the weekly task; the
public form and any resend) must mint the same dedup key, so each message
is built in one place. The rejection notice has one consumer, the reject
form's checkbox, and lives here for the same reason. The read side is :mod:`sam.queries.account_requests`.

This module imports ``sam.notify``; the gate is
``tests/unit/gates/test_notify_import_graph.py``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from sam import fmt
from sam.core.account_requests import (CREATED_BY_SELF, PURPOSE_ENROLLMENT,
                                       PURPOSE_REACTIVATION, AccountRequest,
                                       AccountRequestEvent)
from sam.notify import Message, Recipient

from .account_requests import (
    GROUP_LABELS, GROUP_OTHER, GROUP_PROJECT, INVITE_AWAITING, INVITE_COMPLETED,
    INVITE_EXPIRED, INVITE_NOT_SENT, ORIGIN_SELF, ORIGIN_SWEEP, events_for,
    group_by_event, origin_of, request_views,
    waiting_days,
)

#: kind -> subject. In Python, not the template: it is also the searchable
#: ``notification_log.subject`` column.
ACCOUNT_KIND_SUBJECTS = {
    'account_queue_summary': 'NCAR HPC account requests: {total} waiting, {new} new',
    'account_verify': 'Confirm your email for your NCAR HPC account request',
    'account_rejected': 'Your NCAR HPC account request',
    'account_invite': 'You are invited to request an NCAR HPC account',
    'account_request_received': 'Your NCAR HPC account request has been received',
    'allocation_request_received': 'Your NCAR allocation request has been received',
    'account_ticket': "New HPC User Request '{name}'",
}
#: The ticket subject for a ``reactivation`` row, in place of ``account_ticket``'s.
REACTIVATION_TICKET_SUBJECT = "Reactivate HPC User '{name}'"


#: How the digest prints its as-of time; the task passes local (Mountain) time.
_STAMP = '%Y-%m-%d %H:%M'


_INVITE_WORDS = {INVITE_AWAITING: 'awaiting invitee', INVITE_EXPIRED: 'link expired',
                 INVITE_NOT_SENT: 'link not sent'}


def invite_label(view: Dict[str, Any]) -> str:
    """The queue badge text for a ``request_views`` row; '' once the link stops mattering."""
    if view['invite_status'] == INVITE_COMPLETED:
        return f"completed {fmt.date_str(view['row'].completed_at)}"
    return _INVITE_WORDS.get(view['invite_status'], '')


def queue_summary_context(session: Session, rows: Sequence[AccountRequest], *,
                          occurrence: datetime, queue_url: str = '') -> Dict[str, Any]:
    """The digest payload: event groups, then ``sections`` of the event-less rows.

    ``events`` and the flat ``rows`` stay for template overrides written
    against them. A project group shares the "Other requests" section: the
    mail lists the project per row instead of a heading per project.
    """
    events = events_for(session, rows)
    views = request_views(session, rows, resolutions={}, events=events,
                          today=occurrence.date())
    groups = group_by_event(views)

    def _row(v: Dict[str, Any]) -> Dict[str, Any]:
        r = v['row']
        note = (r.comment or r.purpose_note or '').strip().splitlines()
        return {
            'name': v['name'],
            'email': v['email'],
            'organization': r.organization or '',
            'desired_username': r.desired_username or '',
            'purpose': v['purpose'],
            'project_code': v['project_code'],
            'event_code': v['event_code'],
            'sponsor': v['sponsor'].display_name if v['sponsor'] else '',
            'waiting_days': v['waiting_days'],
            'state': v['state'],
            'assignee': r.assignee or '',
            'note': note[0] if note else '',
            'invite': invite_label(v),
        }

    out_events, out_rows = [], []
    sections: Dict[str, List[Dict[str, Any]]] = {}
    for group in groups:
        event = group['event']
        group_rows = [_row(v) for v in group['rows']]
        out_rows.extend(group_rows)
        if event:
            out_events.append({
                'event_code': event.event_code,
                'event_name': event.name,
                'project_code': group['project_code'],
                'deadline': fmt.date_str(event.accounts_needed_by),
                'count': len(group['rows']),
            })
        else:
            kind = GROUP_OTHER if group['kind'] == GROUP_PROJECT else group['kind']
            sections.setdefault(GROUP_LABELS[kind], []).extend(group_rows)
    by_purpose: Dict[str, int] = {}
    for r in rows:
        by_purpose[r.purpose] = by_purpose.get(r.purpose, 0) + 1
    today = occurrence.date()
    return {
        'occurrence': fmt.date_str(occurrence, fmt=_STAMP),
        'total': len(rows),
        'new_count': sum(1 for r in rows if r.requested_at is None),
        'waiting_count': sum(1 for r in rows if r.requested_at is not None),
        'oldest_days': max((waiting_days(r, today=today) for r in rows), default=0),
        'by_purpose': [{'purpose': p, 'count': by_purpose[p]} for p in sorted(by_purpose)],
        'events': out_events,
        'rows': out_rows,
        'sections': [{'label': label, 'rows': section_rows}
                     for label, section_rows in sections.items()],
        'queue_url': queue_url,
    }


def build_queue_summary(session: Session, rows: Sequence[AccountRequest], *,
                        recipient: str, occurrence: datetime, requested_by: str,
                        queue_url: str = '') -> Message:
    """One digest to the configured NUSD address, keyed on the day so the
    button and the weekly task cannot both send it."""
    context = queue_summary_context(session, rows, occurrence=occurrence,
                                    queue_url=queue_url)
    address = recipient.strip()
    return Message(
        kind='account_queue_summary',
        recipient=Recipient(address, name='NUSD', role='operator'),
        subject=ACCOUNT_KIND_SUBJECTS['account_queue_summary'].format(
            total=context['total'], new=context['new_count']),
        context=context,
        dedup_key=f'account_queue_summary:{occurrence.date().isoformat()}:{address}',
        requested_by=requested_by,
    )


def agreement_context(row: AccountRequest, *, eula_text: str = '',
                      eula_html: str = '') -> Dict[str, Any]:
    """The terms-of-use appendix (``_agreement.{txt,html}``): the vendored
    text, passed in by the webapp, and empty unless the row accepted the gate."""
    accepted = row.eula_accepted_at is not None
    return {
        'eula_text': eula_text if accepted else '',
        'eula_html': eula_html if accepted else '',
        'eula_accepted_on': fmt.date_str(row.eula_accepted_at) if accepted else '',
    }


def build_verify_message(row: AccountRequest, *, verify_url: str, code: str,
                         expires_hours: int, event_name: Optional[str] = None,
                         eula_text: str = '', eula_html: str = '',
                         requested_by: str = CREATED_BY_SELF) -> Message:
    """The verification mail. Its context carries NOTHING the visitor typed
    -- not even a name -- so SAM cannot be used as a relay with a UCAR
    return address. The key changes with every issue, so a resend is not
    suppressed by the last one."""
    issued = (row.verify_expires_at.isoformat(timespec='seconds')
              if row.verify_expires_at else 'unissued')
    return Message(
        kind='account_verify',
        recipient=Recipient(row.email, role='user'),
        subject=ACCOUNT_KIND_SUBJECTS['account_verify'],
        context={
            'verify_url': verify_url,
            'code': code,
            'expires_hours': expires_hours,
            'event_name': event_name or '',
            **agreement_context(row, eula_text=eula_text, eula_html=eula_html),
        },
        entity=('account_request', row.account_request_id),
        dedup_key=f'account_verify:{row.account_request_id}:{issued}',
        requested_by=requested_by,
    )


def build_rejection_message(row: AccountRequest, *, requested_by: str,
                            event_name: str = '', project_code: str = '',
                            reason: Optional[str] = None,
                            closed_at: Optional[datetime] = None) -> Message:
    """The notice an operator chose to send on Reject. The address is verified
    or sponsor-vouched, so naming the person and echoing the operator's reason
    is fine here (the "nothing typed" rule is the verify mail's). Keyed on the
    closure time, so a reopen and a second reject can notify again.
    ``reason`` / ``closed_at`` default to the row's; a preview passes them."""
    closed_at = closed_at or row.closed_at
    closed = closed_at.isoformat(timespec='seconds') if closed_at else 'open'
    reason = row.closed_reason if reason is None else reason
    return Message(
        kind='account_rejected',
        recipient=Recipient(row.email, name=row.display_name, role='user'),
        subject=ACCOUNT_KIND_SUBJECTS['account_rejected'],
        context={
            'name': row.display_name,
            'reason': reason or '',
            'event_name': event_name or '',
            'project_code': project_code or '',
        },
        entity=('account_request', row.account_request_id),
        dedup_key=f'account_rejected:{row.account_request_id}:{closed}',
        requested_by=requested_by,
    )


def build_invite_message(row: AccountRequest, *, invite_url: str, sent_at: datetime,
                         sponsor_name: str, projcode: str, expires_days: int,
                         event: Optional[AccountRequestEvent] = None,
                         requested_by: str) -> Message:
    """The sponsor-chosen link; never the sponsor's note (that is NUSD's).
    Keyed on ``sent_at``, the stamp the link is signed with, so a resend is a new key."""
    return Message(
        kind='account_invite',
        recipient=Recipient(row.email, name=row.display_name, role='user'),
        subject=ACCOUNT_KIND_SUBJECTS['account_invite'],
        context={
            'name': row.display_name,
            'sponsor_name': sponsor_name or '',
            'project_code': projcode or '',
            'event_name': event.name if event else '',
            'event_instructions': (event.instructions or '') if event else '',
            'accounts_needed_by': fmt.date_str(event.accounts_needed_by) if event else '',
            'invite_url': invite_url,
            'expires_days': expires_days,
        },
        entity=('account_request', row.account_request_id),
        projcode=projcode or None,
        dedup_key=f'account_invite:{row.account_request_id}:'
                  f'{sent_at.isoformat(timespec="seconds")}',
        requested_by=requested_by,
    )


def build_receipt_message(row: AccountRequest, *, project_code: str = '',
                          event_name: str = '', sponsor_name: str = '',
                          eula_text: str = '', eula_html: str = '',
                          requested_by: str = CREATED_BY_SELF) -> Message:
    """The invitee's receipt on completing their link. The address is the one
    the sponsor vouched for and the form keeps read-only, so the only typed
    text it echoes is the invitee's own name. Keyed on ``completed_at``."""
    completed = (row.completed_at.isoformat(timespec='seconds')
                 if row.completed_at else 'open')
    return Message(
        kind='account_request_received',
        recipient=Recipient(row.email, name=row.display_name, role='user'),
        subject=ACCOUNT_KIND_SUBJECTS['account_request_received'],
        context={
            'name': row.display_name,
            'project_code': project_code or '',
            'event_name': event_name or '',
            'sponsor_name': sponsor_name or '',
            **agreement_context(row, eula_text=eula_text, eula_html=eula_html),
        },
        entity=('account_request', row.account_request_id),
        projcode=project_code or None,
        dedup_key=f'account_request_received:{row.account_request_id}:{completed}',
        requested_by=requested_by,
    )


def build_allocation_receipt_message(row: AccountRequest, *, submission_id: int,
                                     request_number: Optional[str], title: str,
                                     allocation_type: str, resources: Sequence[dict],
                                     status_url: str, status_days: int,
                                     submitted_at: Optional[datetime] = None,
                                     cadence: str = '') -> Message:
    """A visitor's receipt for the allocation request they filed at ``/request``.

    The address is confirmed, so their own name and title are echoed. *resources* are
    ``{name, amount, units}`` already formatted. Keyed on the submission: one per filing.
    """
    subject = ACCOUNT_KIND_SUBJECTS['allocation_request_received']
    return Message(
        kind='allocation_request_received',
        recipient=Recipient(row.email, name=row.display_name, role='user'),
        subject=f'{subject} ({request_number})' if request_number else subject,
        context={
            'name': row.display_name,
            'request_number': request_number or '',
            'title': title or '',
            'allocation_type': allocation_type or '',
            'resources': [dict(r) for r in resources],
            'submitted_on': fmt.date_str(submitted_at) if submitted_at else '',
            'cadence': cadence or '',
            'status_url': status_url,
            'status_days': status_days,
        },
        entity=('account_request', row.account_request_id),
        dedup_key=f'allocation_request_received:{submission_id}',
        requested_by=CREATED_BY_SELF,
    )


def ticket_handle(request_id: int) -> str:
    """``SAM-AR-<id>``: the ticket's lookup handle, the one place its format lives.
    Jira keeps the summary verbatim, so ``summary ~ "\\"SAM-AR-<id>\\""`` finds the
    ticket later (docs/plans/implemented/TICKET_PROVIDER.md)."""
    return f'SAM-AR-{request_id}'


def subject_token(request_id: int) -> str:
    """``[SAM-AR-<id>]``, the handle as it appears in the subject."""
    return f'[{ticket_handle(request_id)}]'


def ticket_subject(name: str, *, request_id: int, event_code: str = '',
                   project_code: str = '', reactivation: bool = False) -> str:
    """``New HPC User Request '<name>' for <event code | project code> [SAM-AR-<id>]``;
    the event wins, and a standalone request carries no ``for`` clause."""
    base = (REACTIVATION_TICKET_SUBJECT if reactivation
            else ACCOUNT_KIND_SUBJECTS['account_ticket']).format(name=name)
    suffix = event_code or project_code
    head = f'{base} for {suffix}' if suffix else base
    return f'{head} {subject_token(request_id)}'


def build_ticket_message(row: AccountRequest, *, view: Dict[str, Any], recipient: str,
                         sender: Optional[str] = None, queue_url: str = '',
                         requested_by: str) -> Message:
    """NUSD's ticket: every field one line, optional ones at the end, no HTML.
    ``view`` is the row's :func:`request_views` entry. The From is the
    configured person (Jira files the ticket under the sender). Keyed on the
    row alone: one ticket per request, ever."""
    event = view['event']
    sponsor = view['sponsor'].display_name if view['sponsor'] else ''
    origin = origin_of(row)
    if origin == ORIGIN_SELF:
        # Who verified, not who created: an operator may vouch for the address.
        if row.verified_by == CREATED_BY_SELF:
            via = 'self-registration (email address verified)'
        elif row.verified_by:
            via = f'self-registration (address vouched for by {row.verified_by})'
        else:
            via = 'self-registration (email address not verified)'
    elif origin == ORIGIN_SWEEP:
        via = 'XRAS submission'
    elif sponsor:
        via = f'invitation by {sponsor}'
    else:
        via = f'operator {row.created_by}'
    note = (row.purpose_note or row.comment or '').strip()
    accepted = row.eula_accepted_at is not None
    reactivation = row.purpose == PURPOSE_REACTIVATION
    return Message(
        kind='account_ticket',
        recipient=Recipient(recipient.strip(), name='NUSD', role='operator'),
        subject=ticket_subject(row.display_name, request_id=row.account_request_id,
                               event_code=view['event_code'],
                               project_code=view['project_code'],
                               reactivation=reactivation),
        context={
            'name': row.display_name,
            'email': row.email,
            'project_code': view['project_code'],
            'requested_via': via,
            'organization': row.organization or '',
            'academic_status': row.academic_status or '',
            'residence_country': row.residence_country or '',
            'phone': row.phone or '',
            'eula_accepted_on': fmt.date_str(row.eula_accepted_at) if accepted else '',
            'eula_sha7': (row.eula_sha or '')[:7] if accepted else '',
            'event_name': event.name if event else '',
            'event_code': view['event_code'],
            'deadline': fmt.date_str(event.accounts_needed_by) if event else '',
            'sponsor_name': sponsor,
            'orcid': row.orcid or '',
            'middle_name': row.middle_name or '',
            'note': ' '.join(note.split()),
            'request_id': row.account_request_id,
            'queue_url': queue_url,
            'reactivate_username': row.xras_username if reactivation else '',
            # Reconcile adds the membership itself, matched by this email.
            'auto_enroll': bool(row.purpose == PURPOSE_ENROLLMENT and view['project_code']),
        },
        entity=('account_request', row.account_request_id),
        projcode=view['project_code'] or None,
        dedup_key=f'account_ticket:{row.account_request_id}',
        requested_by=requested_by,
        sender=sender or None,
    )
