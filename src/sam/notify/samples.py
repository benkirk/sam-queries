"""Sample render contexts: the preview input and the variable palette.

``sample_context(kind)`` returns fixed literals shaped exactly like the
context the real builder passes for that kind; the builder tests pin the two
key sets against each other. The admin template editor previews against it
and lists its keys, with ``VARIABLE_NOTES``, as the variables an operator may
use. Imports only the notify vocabulary, never jinja2 or the ORM.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sam.notify.base import Recipient
from sam.notify.kinds import get_kind

#: Keys ``TemplateRenderer.render`` adds to every context from the Message.
INJECTED_KEYS = ('subject', 'recipient', 'recipient_name', 'recipient_role')

_PROJECT = {
    'project_code': 'SCSG0001',
    'project_title': 'Sample Project Title',
    'project_lead': 'Jane Lead',
    'project_lead_email': 'jane.lead@example.edu',
}

_SUBJECTS = {
    'expiration': 'NSF NCAR Project SCSG0001 Expiration Notice',
    'xras_activation': 'Lead NSF NCAR Exploratory Allocation (University) New Request Approved: SCSG0001',
    'xras_supplement': 'Lead NSF NCAR Exploratory Allocation (University) Supplement Request Approved: SCSG0001',
    'xras_extension': 'Lead NSF NCAR Exploratory Allocation (University) Extension Request Approved: SCSG0001',
    'xras_update': 'Lead NSF NCAR Exploratory Allocation (University) Renewal Request Approved: SCSG0001',
    'xras_adjustment': 'Lead NSF NCAR Exploratory Allocation (University) Adjustment Request Approved: SCSG0001',
    'task_summary': '[SAM] expiration_notices: 11 sent, 1 FAILED',
    'account_queue_summary': 'NCAR HPC account requests: 4 waiting, 3 new',
    'account_verify': 'Confirm your email for your NCAR HPC account request',
    'account_rejected': 'Your NCAR HPC account request',
    'account_invite': 'You are invited to request an NCAR HPC account',
    'account_request_received': 'Your NCAR HPC account request has been received',
    'allocation_request_received': 'Your NCAR allocation request has been received (NCAR4477)',
    'account_ticket': "New HPC User Request 'Ada Lovelace' for WRF-OCT-2026 [SAM-AR-41]",
    'xras_request_ticket': 'XRAS request NCAR4391 cannot be posted [SAM-XR-1446100]',
    'hpc_group_ticket': 'Unix group change: add 2 members to cgdoce [SAM-GM-12]',
    'storage_quota_ticket': 'Storage quota changes for Campaign_Store: 3 projects [SAM-SQ-37-20261201]',
    'project_renewal': 'Your NSF NCAR project SCSG0001 has been renewed',
    'project_activation': 'Your NSF NCAR project SCSG0001 is now active',
    'project_adjustment': 'Your NSF NCAR project SCSG0001 allocations have been updated',
}

_XRAS_ACTION_TYPES = {
    'xras_activation': 'New',
    'xras_supplement': 'Supplement',
    'xras_extension': 'Extension',
    'xras_update': 'Renewal',
    'xras_adjustment': 'Adjustment',
}


def sample_recipient(role: str = 'lead') -> Recipient:
    """The addressee a preview is rendered for."""
    names = {'lead': 'Jane Lead', 'admin': 'Alex Admin', 'user': 'Sam User',
             'operator': 'SAM operator'}
    return Recipient('preview@example.edu', name=names.get(role, 'Sam User'),
                     role=role)


def _expiration(facility: Optional[str]) -> Dict[str, Any]:
    return {
        **_PROJECT,
        'resources': [
            {'resource_name': 'Derecho', 'expiration_date': '2026-09-30',
             'days_remaining': 30, 'allocated_amount': 1_000_000.0,
             'used_amount': 650_000.0, 'remaining_amount': 350_000.0,
             'units': 'hours'},
            {'resource_name': 'Campaign Storage', 'expiration_date': '2026-09-30',
             'days_remaining': 30, 'allocated_amount': 20.0,
             'used_amount': 12.5, 'remaining_amount': 7.5, 'units': 'TiB'},
        ],
        'latest_expiration': '2026-09-30',
        'grace_expiration': '2026-12-29',
        'facility': facility or 'UNIV',
        'milestone': 'expiring',
    }


def _xras(kind: str) -> Dict[str, Any]:
    return {
        **_PROJECT,
        'resources': [
            {'resource_name': 'Casper', 'amount': '50,000', 'units': 'hours',
             'end_date': '2027-09-30',
             'details_url': 'https://sam.hpc.ucar.edu/user/resource-details/'
                            'SCSG0001?resource=Casper'},
            {'resource_name': 'Derecho', 'amount': '1.15M', 'units': 'hours',
             'end_date': '2027-09-30',
             'details_url': 'https://sam.hpc.ucar.edu/user/resource-details/'
                            'SCSG0001?resource=Derecho'},
        ],
        'manage_url': 'https://sam.hpc.ucar.edu/admin/project/SCSG0001/edit',
        'added': ([{'resource_name': 'Derecho', 'amount': '150,000',
                    'units': 'hours'}]
                  if kind == 'xras_supplement' else []),
        'changes': ([{'resource_name': 'Derecho', 'amount': '-100,000',
                      'units': 'hours'}]
                    if kind == 'xras_adjustment' else []),
        'action_type': _XRAS_ACTION_TYPES[kind],
        'approver_comment': 'Approved as recommended by the panel.',
        'addressees': ['Jane Lead', 'Sam Admin'],
        'terms_url': 'https://sam.hpc.ucar.edu/register/invite/terms',
        'request_title': 'Kilometer-scale convection over the Front Range',
        'opportunity_name': 'Exploratory Allocation (University)',
        'allocation_type': 'Exploratory',
        'pi_last_name': 'Lead',
        'pi_organization': 'University of Colorado Boulder',
        'grants': [{'number': 'AGS-2146709', 'agency': 'NSF', 'pi_name': 'Jane Lead'}],
    }


def _task_summary() -> Dict[str, Any]:
    return {
        'task_name': 'expiration_notices',
        'occurrence': '2026-09-07 09:00 Mountain',
        'headline': '11 sent, 1 FAILED',
        'aborted': False,
        'abort_reason': None,
        'per_project': [{'projcode': 'SCSG0001', 'count': 3},
                        {'projcode': 'UCUB0001', 'count': 2}],
        'failures': [{'recipient': 'bounced@example.edu',
                      'detail': '550 5.1.1 mailbox unavailable'}],
        'window_start': '2026-09-07',
        'window_end': '2026-10-17',
        'milestones': ['expiring'],
        'projects': 5,
        'selected': 40,
        'suppressed': 28,
        'audience': 12,
        'sent': 11,
        'failed': 1,
        'failed_recipients': ['bounced@example.edu'],
    }


def _account_queue_summary() -> Dict[str, Any]:
    rows = [
        {'name': 'Ada Lovelace', 'email': 'ada@example.edu',
         'organization': 'University of Example', 'desired_username': 'ada',
         'purpose': 'enrollment', 'project_code': 'SCSG0001',
         'event_code': 'WRF-TUTORIAL-2026-10', 'sponsor': 'Jane Lead',
         'waiting_days': 3, 'state': 'submitted', 'assignee': '',
         'note': 'Visiting for the tutorial week.',
         'invite': 'completed 2026-09-12'},
        {'name': 'Alan Turing', 'email': 'alan@example.edu',
         'organization': '', 'desired_username': '',
         'purpose': 'enrollment', 'project_code': 'SCSG0001',
         'event_code': 'WRF-TUTORIAL-2026-10', 'sponsor': 'Jane Lead',
         'waiting_days': 3, 'state': 'claimed', 'assignee': 'operator1',
         'note': '', 'invite': 'awaiting invitee'},
        {'name': 'Grace Hopper', 'email': 'grace@example.edu',
         'organization': 'NCAR', 'desired_username': '',
         'purpose': 'enrollment', 'project_code': 'UCUB0001',
         'event_code': '', 'sponsor': 'Alex Admin',
         'waiting_days': 1, 'state': 'submitted', 'assignee': '',
         'note': '', 'invite': ''},
        {'name': 'Linus Torvalds', 'email': 'linus@example.edu',
         'organization': '', 'desired_username': '',
         'purpose': 'submission', 'project_code': '',
         'event_code': '', 'sponsor': '',
         'waiting_days': 37, 'state': 'submitted', 'assignee': '',
         'note': 'XRAS placeholder linus-user-8f2a', 'invite': ''},
    ]
    return {
        'occurrence': '2026-09-14 08:00',
        'total': 4,
        'new_count': 3,
        'waiting_count': 1,
        'oldest_days': 37,
        'by_purpose': [{'purpose': 'enrollment', 'count': 3},
                       {'purpose': 'submission', 'count': 1}],
        'events': [{'event_code': 'WRF-TUTORIAL-2026-10',
                    'event_name': 'WRF Tutorial, October 2026',
                    'project_code': 'SCSG0001', 'deadline': '2026-10-05',
                    'count': 2}],
        'rows': rows,
        'sections': [{'label': 'XRAS Approved Pending Projects', 'rows': rows[3:]},
                     {'label': 'Other requests', 'rows': rows[2:3]}],
        'queue_url': 'https://sam.hpc.ucar.edu/dashboards/admin/account-requests',
    }


#: action word by lifecycle kind, for the sample context.
_LIFECYCLE_ACTIONS = {
    'project_renewal': 'renewed',
    'project_activation': 'activated',
    'project_adjustment': 'adjusted',
}


def _lifecycle(kind: str) -> Dict[str, Any]:
    return {
        **_PROJECT,
        'action': _LIFECYCLE_ACTIONS[kind],
        'has_subtree': True,
        'resources': [
            {'resource_name': 'Casper', 'amount': '50,000', 'units': 'hours',
             'end_date': '2027-09-30',
             'details_url': 'https://sam.hpc.ucar.edu/user/resource-details/'
                            'SCSG0001?resource=Casper'},
            {'resource_name': 'Derecho', 'amount': '1.15M', 'units': 'hours',
             'end_date': '2027-09-30',
             'details_url': 'https://sam.hpc.ucar.edu/user/resource-details/'
                            'SCSG0001?resource=Derecho'},
        ],
        'links': {
            'accounts': 'https://sam.hpc.ucar.edu/user/accounts',
            'jobs': 'https://sam.hpc.ucar.edu/user/jobs',
            'data': 'https://sam.hpc.ucar.edu/user/data',
            'status': 'https://sam.hpc.ucar.edu/status/derecho',
        },
        'manage_url': 'https://sam.hpc.ucar.edu/admin/project/SCSG0001/edit'
                      '?active_at=2026-10-01&tab=allocations',
        'operator_comment': 'Your Casper hours were added per your request.',
    }


#: A two-sentence stand-in for the vendored agreement (webapp/register/eula.py).
_EULA_TEXT = ('NWSC END USER AGREEMENT\n\nBy requesting and receiving access to NSF NCAR '
              'computing resources at NWSC, you agree to the following terms and '
              'conditions.\n\n- You will use NWSC computer and information systems in an '
              'ethical manner and in compliance with the law.\n')
_EULA_HTML = ('<h1>NWSC End User Agreement</h1><p>By requesting and receiving access to '
              'NSF NCAR computing resources at NWSC, you agree to the following terms and '
              'conditions.</p><ul><li>You will use NWSC computer and information systems '
              'in an ethical manner and in compliance with the law.</li></ul>')


def _agreement() -> Dict[str, Any]:
    return {'eula_text': _EULA_TEXT, 'eula_html': _EULA_HTML,
            'eula_accepted_on': '2026-09-24'}


def _account_verify() -> Dict[str, Any]:
    return {
        'verify_url': 'https://sam.hpc.ucar.edu/register/verify/eyJpZCI6NDF9.abc.def',
        'code': '493027',
        'expires_hours': 1,
        'event_name': 'WRF Tutorial, October 2026',
        **_agreement(),
    }


def _account_request_received() -> Dict[str, Any]:
    return {
        'name': 'Ada Lovelace',
        'project_code': 'SCSG0001',
        'event_name': 'WRF Tutorial, October 2026',
        'sponsor_name': 'Jane Lead',
        **_agreement(),
    }


def _allocation_request_received() -> Dict[str, Any]:
    return {
        'name': 'Ada Lovelace',
        'request_number': 'NCAR4477',
        'title': 'Ensemble downscaling of western U.S. snowpack',
        'allocation_type': 'Small Allocation (University)',
        'resources': [
            {'name': 'Derecho', 'amount': '500,000', 'units': 'core-hours'},
            {'name': 'Casper', 'amount': '5,000', 'units': 'core-hours'},
        ],
        'submitted_on': '2026-11-18',
        'cadence': 'Continuous',
        'status_url': 'https://sam.hpc.ucar.edu/request/status/eyJpZCI6NDF9.abc.def',
        'status_days': 365,
    }


def _account_rejected() -> Dict[str, Any]:
    return {
        'name': 'Ada Lovelace',
        'reason': 'The workshop roster is full; the organizers will contact you '
                  'about the next session.',
        'event_name': 'WRF Tutorial, October 2026',
        'project_code': 'SCSG0001',
    }


def _account_invite() -> Dict[str, Any]:
    return {
        'name': 'Ada Lovelace',
        'sponsor_name': 'Jane Lead',
        'project_code': 'SCSG0001',
        'event_name': 'WRF Tutorial, October 2026',
        'event_instructions': 'Bring a laptop; the exercises run on Casper.',
        'accounts_needed_by': '2026-10-05',
        'invite_url': 'https://sam.hpc.ucar.edu/register/invite/eyJpZCI6NDF9.abc.def',
        'expires_days': 30,
    }


def _account_ticket() -> Dict[str, Any]:
    return {
        'name': 'Ada Lovelace',
        'email': 'ada.lovelace@example.edu',
        'project_code': 'SCSG0001',
        'requested_via': 'invitation by Jane Lead',
        'organization': 'University of Example',
        'academic_status': 'Faculty',
        'residence_country': 'United Kingdom',
        'phone': '+44 20 7946 0000',
        'eula_accepted_on': '2026-09-24',
        'eula_sha7': '5c2cca1',
        'event_name': 'WRF Tutorial, October 2026',
        'event_code': 'WRF-OCT-2026',
        'deadline': '2026-10-05',
        'sponsor_name': 'Jane Lead',
        'orcid': '0000-0002-1825-0097',
        'middle_name': 'Augusta',
        'note': 'Visiting scholar for the fall term.',
        'request_id': 41,
        'queue_url': 'https://sam.hpc.ucar.edu/admin/account-requests?request=41',
        'reactivate_username': '',
        'auto_enroll': True,
    }


def _xras_request_ticket() -> Dict[str, Any]:
    return {
        'request_number': 'NCAR4391',
        'xras_request_id': 1446100,
        'action_type': 'New',
        'title': 'Sample Project Title',
        'pi': 'Jane Lead (jlead)',
        'first_refused': '2026-10-14 09:12',
        'refusals': 2,
        'person_blockers': [{'username': 'jane-user-1a2b',
                             'lines': ['Username jane-user-1a2b is missing']}],
        'other_blockers': ['Cannot find contract for grant number "AGS-2146709" ("2146709")'],
        'pointers': ['To fix a contract: create it from the seeded form (Admin > Contracts), '
                     "or waive it with the request's contract override."],
        'queued': [{'id': 41, 'handle': 'SAM-AR-41', 'name': 'Ada Lovelace',
                    'email': 'ada.lovelace@example.edu', 'purpose': 'submission',
                    'state': 'submitted'}],
        'merges': [{'placeholder': 'jane-user-1a2b', 'target': 'jlead'}],
        'card_url': 'https://sam.hpc.ucar.edu/allocations/xras?view=remediations',
    }


def _hpc_group_ticket() -> Dict[str, Any]:
    return {
        'group_name': 'cgdoce',
        'gid': 2800,
        'kind': 'adhoc',
        'source': 'Google Groups',
        'members': [{'username': 'alovelace', 'display_name': 'Ada Lovelace'},
                    {'username': 'cbabbage', 'display_name': 'Charles Babbage'}],
        'members_line': "'alovelace' (Ada Lovelace) and 'cbabbage' (Charles Babbage)",
        'member_count': 2,
        'op': 'add',
        'opened_at': '2026-11-02 17:28',
        'expires_at': '',
        'note': 'RC-39483',
        'applied': "SAM wrote alovelace and cbabbage into cgdoce's entries on hpc, hpc-data and hpc-dev at 2026-11-02 17:28.",
        'mask_id': 12,
        'masks_url': 'https://sam.hpc.ucar.edu/admin/users/group-masks?q=cgdoce',
        'requested_by': 'benkirk',
    }


def _storage_quota_ticket() -> Dict[str, Any]:
    return {
        'resource': 'Campaign_Store',
        'addendum': False,
        'report_date': '2026-12-01',
        'snapshot_date': '2026-12-01 01:05:10',
        'items': [
            {'projcode': 'UTAM0017', 'facility': 'UNIV', 'lead': 'jlead',
             'category': 'quota_mismatch', 'shape': 'single', 'action': 'adjust',
             'sam_tib': 681.0, 'quota_tib': 510.0, 'changed': '2026-11-10', 'comment': None,
             'end_date': '2027-02-28', 'prior_ticket': None,
             'filesets': [{'path': '/gpfs/csfs1/univ/utam0017', 'projcode': 'UTAM0017',
                           'limit_tib': 510.0}]},
            {'projcode': 'UCSB0029', 'facility': 'UNIV', 'lead': 'alovelace',
             'category': 'allocation_without_quota', 'shape': 'single', 'action': 'create',
             'sam_tib': 100.0, 'quota_tib': 0.0, 'changed': '2026-11-06', 'comment': 'XRAS New',
             'end_date': '2027-11-30', 'prior_ticket': 'RC-41000',
             'filesets': [{'path': '/gpfs/csfs1/univ/ucsb0029', 'projcode': 'UCSB0029',
                           'limit_tib': None}]},
            {'projcode': 'NMMM0003', 'facility': 'NCAR', 'lead': 'cbabbage',
             'category': 'quota_mismatch', 'shape': 'subtree', 'action': 'split',
             'sam_tib': 16773.0, 'quota_tib': 16567.0, 'changed': '2026-09-22', 'comment': None,
             'end_date': '2027-09-30', 'prior_ticket': None,
             'filesets': [{'path': '/gpfs/csfs1/mmm/wmr', 'projcode': 'NMMM0048',
                           'limit_tib': 3981.0},
                          {'path': '/gpfs/csfs1/mmm/parc', 'projcode': 'NMMM0049',
                           'limit_tib': 4262.0}]},
        ],
    }


def sample_context(kind: str, facility: Optional[str] = None) -> Dict[str, Any]:
    """A builder-shaped context for ``kind``; raises ValueError on an unknown kind."""
    key = get_kind(kind).key
    if key == 'expiration':
        return _expiration(facility)
    if key == 'task_summary':
        return _task_summary()
    if key == 'account_queue_summary':
        return _account_queue_summary()
    if key == 'account_verify':
        return _account_verify()
    if key == 'account_rejected':
        return _account_rejected()
    if key == 'account_invite':
        return _account_invite()
    if key == 'account_request_received':
        return _account_request_received()
    if key == 'allocation_request_received':
        return _allocation_request_received()
    if key == 'account_ticket':
        return _account_ticket()
    if key == 'xras_request_ticket':
        return _xras_request_ticket()
    if key == 'hpc_group_ticket':
        return _hpc_group_ticket()
    if key == 'storage_quota_ticket':
        return _storage_quota_ticket()
    if key in _LIFECYCLE_ACTIONS:
        return _lifecycle(key)
    return _xras(key)


def preview_context(kind: str, facility: Optional[str] = None,
                    role: str = 'lead') -> Dict[str, Any]:
    """``sample_context`` plus the four keys the renderer injects."""
    recipient = sample_recipient(role)
    context = {
        **sample_context(kind, facility),
        'subject': _SUBJECTS[get_kind(kind).key],
        'recipient': recipient.address,
        'recipient_name': recipient.name,
        'recipient_role': recipient.role,
    }
    return context


#: One line per variable, keyed by dotted name for list-item fields.
VARIABLE_NOTES: Dict[str, str] = {
    'subject': 'The mail subject line, built by the caller.',
    'recipient': 'The email address this copy is sent to.',
    'recipient_name': 'Display name of the recipient.',
    'recipient_role': "One of 'lead', 'admin', 'user' (PI mail) or 'operator'.",
    'project_code': 'The project code, e.g. SCSG0001.',
    'project_title': 'The project title.',
    'project_lead': "The project lead's display name.",
    'project_lead_email': "The project lead's primary email, or empty if none on file.",
    'resources': 'One entry per allocated resource on the project.',
    'resources.resource_name': 'Resource name, e.g. Derecho.',
    'resources.expiration_date': 'Allocation end date, formatted, or N/A.',
    'resources.days_remaining': 'Whole days until the allocation ends.',
    'resources.allocated_amount': 'Allocated amount as a number.',
    'resources.used_amount': 'Amount charged so far as a number.',
    'resources.remaining_amount': 'Allocated minus used, as a number.',
    'resources.units': "Unit label ('hours', 'TiB') or empty for unitless grants.",
    'resources.amount': 'Allocated amount, already formatted (e.g. 1.15M).',
    'resources.end_date': 'Allocation end date, formatted, or empty.',
    'latest_expiration': 'The latest end date across the expiring allocations.',
    'grace_expiration': 'The end of the 90-day data-retention grace period.',
    'facility': "Facility name ('UNIV', 'WNA'), also selects the template variant.",
    'milestone': "The notice rung label; 'expiring' today.",
    'added': 'Supplement only: the increments this request added. Empty otherwise.',
    'added.resource_name': 'Resource name.',
    'added.amount': 'Amount added, formatted, never signed.',
    'added.units': 'Unit label or empty.',
    'changes': 'Adjustment only: the signed changes this request applied. Empty otherwise.',
    'changes.resource_name': 'Resource name.',
    'changes.amount': 'Signed change, formatted (+150,000 or -100,000).',
    'changes.units': 'Unit label or empty.',
    'action_type': 'The XRAS action type as received, or empty.',
    'approver_comment': "The XRAS approver's note, or empty when there is none.",
    'addressees': 'XRAS mail: the To name, then each cc person (the project admin when distinct).',
    'terms_url': 'XRAS mail: the public End User Agreement page.',
    'request_title': 'XRAS mail: the request title as submitted, or empty.',
    'opportunity_name': 'XRAS mail: the opportunity, e.g. Exploratory Allocation (University).',
    'allocation_type': 'XRAS mail: the allocation type, e.g. Exploratory.',
    'pi_last_name': "XRAS mail: the PI's last name (SAM's lead first, else the request's PI).",
    'pi_organization': "XRAS mail: the PI's organization as XRAS has it, or empty.",
    'grants': 'XRAS mail: the funding awards on the request (only numbers with digits).',
    'grants.number': 'The award number as submitted, e.g. AGS-2146709.',
    'grants.agency': 'The funding agency, or empty.',
    'grants.pi_name': "The award's PI as submitted, or empty.",
    'action': "The lifecycle action word: 'renewed' or 'extended'.",
    'has_subtree': 'True when this project has sub-projects (shows the in-tree '
                   'allocation-adjustment note).',
    'manage_url': "Deep link to this project's Edit page (allocations tab).",
    'operator_comment': "The sending operator's optional note, or empty.",
    'resources.details_url': "This project's page for the resource (usage, jobs, disk).",
    'links': 'Lifecycle kinds: landing pages, keys accounts, jobs, data, status.',
    'task_name': 'The scheduled task that ran.',
    'occurrence': 'The scheduled slot this run filled, as local time.',
    'headline': 'One-line outcome, also used in the subject.',
    'aborted': 'True when the run sent nothing because a guard tripped.',
    'abort_reason': 'Why the run aborted, or empty.',
    'per_project': 'Recipients counted per project, sorted by code.',
    'per_project.projcode': 'Project code.',
    'per_project.count': 'Recipients addressed for that project.',
    'failures': 'One entry per delivery that failed.',
    'failures.recipient': 'The address that failed.',
    'failures.detail': "The transport's error text.",
    'window_start': 'First day of the selection window.',
    'window_end': 'Last day (exclusive) of the selection window.',
    'milestones': 'Rung labels the run selected for.',
    'projects': 'Distinct projects in the selection.',
    'selected': 'Allocations matching the window.',
    'suppressed': 'Messages dropped because they were already sent.',
    'audience': 'Messages the run intended to send.',
    'sent': 'Messages delivered. Absent when the run aborted.',
    'failed': 'Messages that failed. Absent when the run aborted.',
    'failed_recipients': 'Addresses that failed, capped.',
    'total': 'Open account requests in the digest.',
    'new_count': 'Requests never included in an earlier digest.',
    'waiting_count': 'Requests already sent in an earlier digest and still open.',
    'oldest_days': 'Age in days of the oldest open request.',
    'by_purpose': 'Open requests counted per purpose.',
    'by_purpose.purpose': "One of 'standalone', 'enrollment', 'submission', 'reactivation'.",
    'by_purpose.count': 'Requests with that purpose.',
    'events': 'The events (workshops, classes) with open requests, nearest deadline first.',
    'events.event_code': 'The event code, e.g. WRF-TUTORIAL-2026-10.',
    'events.event_name': 'The event name shown on the form.',
    'events.project_code': 'The project every fulfilled account joins.',
    'events.deadline': 'The date the accounts are needed by.',
    'events.count': 'Open requests under that event.',
    'rows': 'One entry per open request, event groups first then the rest by age.',
    'sections': 'The requests outside any event, one heading per kind.',
    'sections.label': "The heading, e.g. 'Other requests'.",
    'sections.rows': 'Entries shaped like rows.',
    'rows.name': "The requester's name.",
    'rows.email': "The requester's email address, lower-cased.",
    'rows.organization': 'Institution as typed (XRAS calls it organization), or empty.',
    'rows.desired_username': 'The username the requester asked for, or empty. A hint only.',
    'rows.purpose': "One of 'standalone', 'enrollment', 'submission', 'reactivation'.",
    'rows.project_code': 'The project a fulfilled account joins, or empty.',
    'rows.event_code': 'The event this request belongs to, or empty.',
    'rows.sponsor': 'Display name of the sponsor who invited them, or empty.',
    'rows.waiting_days': 'Days since the request was made.',
    'rows.state': "'submitted' or 'claimed'.",
    'rows.assignee': 'The operator who claimed it, or empty.',
    'rows.note': "The sponsor's or requester's note, one line, or empty.",
    'rows.invite': "Invitation link status: 'awaiting invitee', 'link expired', 'link not sent', 'completed <date>', or empty.",
    'queue_url': 'Link to the queue in SAM (the ticket: pinned to its request), or empty.',
    'verify_url': 'The signed verification link.',
    'code': 'The six-digit code to type on the page the requester is on.',
    'expires_hours': 'Hours until the link and code expire.',
    'event_name': 'The event the request is for, or empty.',
    'name': "The requester's name.",
    'reason': "The operator's reason, as written on the reject form.",
    'sponsor_name': 'Display name of the sponsor who sent the invitation, or empty.',
    'event_instructions': "The event's instructions for participants, or empty.",
    'accounts_needed_by': "The event's deadline, formatted, or empty.",
    'invite_url': 'The signed invitation link; opening it needs no login.',
    'expires_days': 'Days until the invitation link expires.',
    'eula_text': 'The NWSC end-user agreement as plain text, or empty if the gate was not accepted.',
    'eula_html': 'The same agreement as HTML, or empty.',
    'eula_accepted_on': 'The date the requester accepted the agreement, formatted, or empty.',
    'eula_sha7': 'The first seven characters of the accepted agreement text\'s SHA, or empty.',
    'email': "The requester's email address.",
    'requested_via': "How the request arrived: self-registration, an invitation, XRAS or an operator.",
    'reactivate_username': 'The inactive SAM username to reactivate, or empty for a new account.',
    'auto_enroll': 'True when SAM adds the person to the project itself once an account holds this email.',
    'organization': "The requester's institution, or empty.",
    'academic_status': "The requester's academic status, or empty.",
    'residence_country': "The requester's country of residence, or empty.",
    'phone': "The requester's phone number, or empty.",
    'event_code': "The event's code, or empty.",
    'deadline': "The event's accounts-needed-by date, formatted, or empty.",
    'orcid': "The requester's ORCID, or empty.",
    'middle_name': "The requester's middle name, or empty.",
    'note': "The requester's purpose note or the sponsor's comment, one line, or empty.",
    'request_id': 'The SAM account-request id.',
    'group_name': 'The unix group name, e.g. cgdoce.',
    'gid': 'The unix gid.',
    'kind': "'adhoc' or 'project': which kind of group the mask is over.",
    'source': 'Where the group is authored upstream (Google Groups).',
    'members': 'The members the change is about, head of the batch first.',
    'members.username': "One member's username.",
    'members.display_name': "That member's display name, or empty.",
    'members_line': "The members as prose: 'alovelace' (Ada Lovelace) and 'cbabbage' (Charles Babbage).",
    'member_count': 'How many members the ticket covers.',
    'op': "'add' or 'remove'.",
    'opened_at': 'When the operator opened the mask in SAM.',
    'expires_at': 'When the mask ends on its own, or empty for until upstream agrees.',
    'applied': 'What SAM did locally when the mask opened (recorded; the ticket text does not show it).',
    'mask_id': 'The SAM mask id of the head of the batch.',
    'masks_url': 'Link to the Group masks tab in SAM, filtered to the group, or empty.',
    'requested_by': 'The operator who opened the mask in SAM.',
    'resource': 'Storage ticket: the disk resource, e.g. Campaign_Store.',
    'addendum': "Storage ticket: true for a later run's comment adding projects to the day's ticket.",
    'report_date': "Storage ticket: the quota report's snapshot date.",
    'snapshot_date': 'Storage ticket: when the quota source was read, or empty.',
    'items': 'Storage ticket: one entry per project whose quota should change.',
    'items.projcode': 'The project code.',
    'items.facility': "The project's facility, or empty.",
    'items.lead': "The project lead's username, or empty.",
    'items.category': "'quota_mismatch' or 'allocation_without_quota'.",
    'items.shape': "'single', 'multi_fileset' or 'subtree' (filesets of child projects).",
    'items.action': "The digest section: 'create', 'adjust' or 'split'.",
    'items.sam_tib': "SAM's allocated amount in TiB: the requested quota.",
    'items.quota_tib': 'The current quota in TiB (summed over the filesets), 0 if none.',
    'items.changed': "The day SAM's amount took its current value.",
    'items.comment': "That change's transaction comment, or empty.",
    'items.end_date': 'The allocation end date, or empty.',
    'items.filesets': 'The filesets the quota covers: each a path, its owning projcode and limit_tib.',
    'items.prior_ticket': 'An earlier ticket that asked for this change and closed, or empty.',
    'request_number': 'The XRAS request number as last posted (NCAR#### or the projcode).',
    'xras_request_id': "The XRAS requestId, stable across the request's rename.",
    'title': 'The request title as XRAS posted it, or empty.',
    'resources.name': "Receipt: the resource's name as XRAS offers it.",
    'submitted_on': 'Receipt: the day the request reached XRAS.',
    'cadence': "Receipt: the type's review cadence from its guide row, or empty.",
    'status_url': "Receipt: the visitor's status page for this request.",
    'status_days': 'Receipt: how many days the status link works.',
    'pi': "The posted PI, as 'Name (username)', or empty.",
    'first_refused': 'When SAM first refused the request, formatted.',
    'refusals': 'How many posts SAM has refused for it.',
    'person_blockers': 'One entry per person the post is blocked on.',
    'person_blockers.username': 'The XRAS username.',
    'person_blockers.lines': "SAM's error strings about that person, verbatim.",
    'other_blockers': "The post's other error strings, verbatim.",
    'pointers': 'One line per blocker kind saying where it is fixed.',
    'queued': "Open account requests for the roster in SAM's Accounts queue.",
    'queued.id': 'The SAM account-request id.',
    'queued.handle': "SAM-AR-<id>, the handle its account ticket carries.",
    'queued.name': "The requester's name.",
    'queued.email': "The requester's email address.",
    'queued.purpose': "One of 'standalone', 'enrollment', 'submission', 'reactivation'.",
    'queued.state': "'submitted' or 'claimed'.",
    'merges': 'Placeholders on the roster, with the SAM account to merge each into.',
    'merges.placeholder': 'The ARC placeholder username.',
    'merges.target': 'The SAM username holding its email, or empty when none does.',
    'card_url': "Link to SAM's XRAS Remediations card, or empty.",
}


def _shape(value: Any) -> str:
    if isinstance(value, bool):
        return 'true/false'
    if isinstance(value, (int, float)):
        return 'number'
    if isinstance(value, list):
        if not value:
            return 'list (empty for this kind)'
        return 'list' if isinstance(value[0], dict) else 'list of text'
    if value is None:
        return 'text or empty'
    return 'text'


def palette(kind: str, facility: Optional[str] = None) -> List[Dict[str, Any]]:
    """Rows of ``{name, shape, example, note, parent, children}`` for the editor.

    Alphabetical at the top level; a list's item fields follow it directly,
    alphabetical too, with ``parent`` set so the table can fold them.
    """
    rows = []
    for name, value in sorted(preview_context(kind, facility).items()):
        fields = (sorted(value[0].items())
                  if isinstance(value, list) and value and isinstance(value[0], dict)
                  else [])
        rows.append({'name': name, 'shape': _shape(value),
                     'example': '' if isinstance(value, list) else value,
                     'note': VARIABLE_NOTES.get(name, ''),
                     'parent': None, 'children': len(fields)})
        for field, example in fields:
            dotted = f'{name}.{field}'
            rows.append({'name': dotted, 'shape': _shape(example),
                         'example': example,
                         'note': VARIABLE_NOTES.get(dotted, ''),
                         'parent': name, 'children': 0})
    return rows
