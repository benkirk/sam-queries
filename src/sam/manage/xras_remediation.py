"""Operator write operations against XRAS, audited and made visible.

Each function here is one thing a human can do to the XRAS side from SAM:
merge a mis-reconciled placeholder into the real identity, withdraw or
re-submit an action, add or remove a role. Flask-free and import-light — the
webapp routes call these; the client is never called raw from a route.

The shape every operation follows
---------------------------------
::

    build client  ->  open an `attempted` audit row  ->  COMMIT it
                  ->  dispatch the write (the client verifies it)
                  ->  close the audit row on a FRESH session  ->  COMMIT
                  ->  best-effort: invalidate caches, patch the snapshot

**The audit row is committed before the write goes out, on its own session.**
This is the ``NotificationLedger`` idiom and it is here for the same reason: a
200 from XRAS is irreversible, so the record of it must not be rollback-able.
If the request handler explodes, if the pod is killed mid-call, if the write
succeeds and the response never arrives — a row exists saying an operator sent
that write. A row still reading ``attempted`` is not noise; it is the only
signal that a write went out and SAM never learned how it ended.

That is the inverse of ``xras_activation_event``, which commits *inside*
``management_transaction`` because it records something SAM itself did and can
therefore legitimately un-do.

Why a *session factory* rather than a session
---------------------------------------------
Callers pass ``session_factory``, not a session, precisely so this module can
open its own short-lived connections that no caller can roll back. In the
webapp that is ``lambda: Session(db.engine)``. The cost — a couple of extra
connections per operation — is the price of an audit trail that survives the
thing it audits.

Making the write visible
------------------------
The Remediations card renders from an hourly sweep snapshot, so after a
verified write the service re-fetches the affected request and patches its
entry back into that snapshot (``sam.queries.xras_requests`` builds the entry,
shared with the sweep so the two cannot drift). Without it a withdrawn action
would read "Approved" for another fifty minutes and the operator would
reasonably click again. The patch is **best-effort**: it happens after the
write is already done, verified and recorded, so its failure downgrades the
success message and nothing more.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

#: Role vocabulary for the form layer, in the order the UI should offer them.
#: Re-exported from the client so the schema, the template and the wire cannot
#: disagree about what ``User`` means.
def role_choices() -> List[Dict[str, Any]]:
    """``[{'id', 'name', 'display'}]`` — every spelling the UI or wire needs."""
    from sam.integration.xras_api.admin_client import ROLE_TYPES
    return [{'id': r.type_id, 'name': r.name, 'display': r.display}
            for r in ROLE_TYPES]


@dataclass(frozen=True)
class RemediationOutcome:
    """What a route needs to render, and nothing it should not act on."""

    event_id: Optional[int]
    result: Any = None
    status: str = 'error'
    error: Optional[str] = None
    #: False when the write landed but the card could not be refreshed — the
    #: modal appends "the card may lag until the next hourly sweep".
    patched: bool = True

    @property
    def succeeded(self) -> bool:
        return self.status == 'verified'


# audit plumbing

def _open_event(session_factory, **fields) -> Optional[int]:
    """Write the ``attempted`` row and commit it. Returns its id.

    Returns ``None`` if the audit write itself fails — logged loudly, but it
    must not stop the remediation. An operator blocked from fixing production
    because a logging table was unreachable is the worse outcome, and the XRAS
    side keeps its own history either way.
    """
    from sam.integration.xras import XrasRemediationEvent
    try:
        with session_factory() as session:
            event = XrasRemediationEvent.create(session, **fields)
            session.commit()
            return event.xras_remediation_event_id
    except Exception:                                   # noqa: BLE001
        logger.exception('xras remediation: could not open the audit row for %r',
                          fields.get('operation'))
        return None


def _close_event(session_factory, event_id, **fields) -> None:
    """Close the row on a **fresh** session — the opener's is long committed."""
    if event_id is None:
        return
    from sam.integration.xras import XrasRemediationEvent
    try:
        with session_factory() as session:
            XrasRemediationEvent.complete(session, event_id, **fields)
            session.commit()
    except Exception:                                   # noqa: BLE001
        logger.exception('xras remediation: could not close audit row %s',
                          event_id)


def _rejection_fields(exc) -> Dict[str, Any]:
    """Closing columns for a write XRAS refused.

    WARNING: **``errors`` goes into ``after_state``, not into ``outcome_reason``.**
    A 400 from XRAS carries its own list of what failed validation — six
    entries is ordinary — and that list is the single most useful thing to know
    about a rejection three weeks later. ``outcome_reason`` is VARCHAR(255) and
    holds the one-line summary; ``after_state`` is TEXT and utf8mb4, which is
    exactly what a list of free-text messages needs.

    Recording the reasons in the *after* column of a write that did not happen
    reads oddly for a heartbeat, but it is right: this is the state XRAS
    reported back, which is what both capture columns are for.
    """
    errors = list(getattr(exc, 'errors', ()) or ())
    return {
        'status': 'rejected',
        'http_status': getattr(exc, 'status', None) or None,
        'outcome_reason': str(exc),
        'after_state': {'rejected': str(exc), 'errors': errors} if errors else None,
    }


def _outcome_fields(result) -> Dict[str, Any]:
    """Map an :class:`XrasWriteResult` onto the audit row's closing columns.

    WARNING: ``before_state`` travels here rather than at ``create()``. The client
    makes its pre-capture *inside* the call, so the ``attempted`` row cannot
    carry it — and for a merge it is the whole point of the column: the source
    person's detail sheet, including ``residenceCountry``, exists nowhere else
    SAM can reach once the merge has deleted them.
    """
    return {
        'status': result.status,
        'http_status': result.http_status or None,
        'outcome_reason': result.verify_detail or result.write_error,
        'before_state': result.before,
        'after_state': result.after,
    }


def admin_client(client=None):
    from sam.integration.xras_api.admin_client import XrasAdminClient
    return client or XrasAdminClient.from_environment()


# cache coherence

def refresh_index_entry(request_number: str, *, reader=None,
                         session_factory=None, index_key: Optional[str] = None,
                         pending_push: Optional[bool] = None, insert: bool = False) -> bool:
    """Re-read one request and patch its snapshot entry. ``True`` if patched.

    With *session_factory* the preflight is re-run too. Without it the entry
    carries no verdict, so a request the operator just fixed drops out of the
    pending-work queue until the next sweep — the first production merge did.

    Uses the **read** client (report context) because the readable state source
    is the reports family. Builds the entry through the same function the sweep
    uses, so a patched row is indistinguishable from a swept one apart from its
    ``refreshed_at`` stamp.

    WARNING: A request patched into a state that puts it *outside* the sweep's cohort
    — a whole request flipping to ``Incomplete``, say — **stays on the card**
    with its new status until the next sweep drops it naturally. The operator
    must see what their click did; a row that silently vanishes reads as a bug
    and invites a second click.

    *index_key* patches the row stored under another number: a rename reads the
    family by its new number and replaces the row keyed by the old one.
    *insert* adds the row when the index lacks it (``patch_requests_index``).

    Never raises. Every caller reaches here having already completed and
    recorded an irreversible write.
    """
    from datetime import datetime

    from sam.integration.xras_api.cache import patch_requests_index
    from sam.integration.xras_api.client import XrasApiClient
    from sam.queries.xras_requests import live_lines, primary_line, request_index_entry

    try:
        reader = reader or XrasApiClient.from_environment()
        # The family, not get_request_line: the same one fetch, and the card's
        # document count spans every line.
        key = index_key or request_number
        family = live_lines(reader.get_request_family_by_number(request_number))
        payload = primary_line(family)
        if payload is None:
            # XRAS no longer knows this number, or every line is deleted. Dropping
            # the row is right here: nothing to render, nothing left to act on.
            return patch_requests_index(key, None)

        verdicts = None
        if session_factory is not None:
            with session_factory() as session:
                verdicts, _ = _preflight_verdicts(reader, session, payload)
        pending = _still_pending(key) if pending_push is None else pending_push
        entry = request_index_entry(payload, pending_push=pending,
                                    refreshed_at=datetime.now(), preflights=verdicts,
                                    family=family)
        if entry is None:
            return False
        return patch_requests_index(key, entry, insert=insert)
    except Exception as exc:                            # noqa: BLE001
        logger.warning('xras remediation: could not refresh the card entry '
                       'for %s (%s); it will lag until the next sweep',
                       request_number, exc)
        return False


def recheck_readiness(request_number: str, *, session, reader=None) -> dict:
    """Re-run the never-writes preflight for one request and patch its snapshot.

    Read-only against XRAS (report context) and never-writes against SAM — no
    audit row, unlike the write ops. Returns ``{available, patched, counts}``;
    ``available`` is False when the read client is unavailable, so the route can
    degrade with a 200. Never raises.
    """
    from sam.integration.xras_api.cache import patch_requests_index
    from sam.integration.xras_api.client import XrasApiClient
    from sam.queries.xras_requests import live_lines, primary_line, request_index_entry

    counts = {'rechecked': 0, 'failed': 0, 'manual': 0, 'incomplete': 0}
    try:
        reader = reader or XrasApiClient.from_environment()
        family = live_lines(reader.get_request_family_by_number(request_number))
        payload = primary_line(family)
    except Exception as exc:                            # noqa: BLE001
        logger.warning('xras recheck: could not read %s (%s)', request_number, exc)
        return {'available': False, 'patched': False, 'counts': counts}

    if payload is None:
        # Gone, or deleted since the sweep — drop the row rather than leave a
        # "not checked" a re-check can never resolve.
        patch_requests_index(request_number, None)
        return {'available': True, 'patched': True, 'counts': counts}

    verdicts, counts = _preflight_verdicts(reader, session, payload)

    # No `refreshed_at`: a re-check writes nothing to XRAS or SAM, so the "updated
    # since the sweep" marker (which reads "after your change") would lie. The
    # freshly flipped verdict badge and the toast already report the outcome.
    entry = request_index_entry(payload, pending_push=_still_pending(request_number),
                                preflights=verdicts, family=family)
    patched = bool(entry) and patch_requests_index(request_number, entry)
    return {'available': True, 'patched': patched, 'counts': counts}


def _preflight_verdicts(reader, session, payload):
    """``(verdicts, counts)`` for every candidate action on one request.

    No lookback: the caller asked about this one request, so every candidate
    action it carries is checked. A raising preflight counts as ``incomplete``.
    The actions share one validate-only lookup memo, as the Pending Users worklist's do.
    """
    from sam.integration.xras_api.vocabulary import with_named_agencies
    from sam.xras.lookups import batch_lookups
    from sam.xras.preflight import (iter_candidate_actions, log_seen_for,
                                    preflight_action, verdict_to_dict)

    counts = {'rechecked': 0, 'failed': 0, 'manual': 0, 'incomplete': 0}
    candidates = list(iter_candidate_actions(payload, since=None))
    log_seen = {}
    try:
        log_seen = log_seen_for(session, (a.get('actionId') for a in candidates))
    except Exception as exc:                            # noqa: BLE001
        logger.warning('xras recheck: log_seen lookup failed (%s)', exc)

    resource_keys, opportunities = _preflight_maps(reader, payload)

    verdicts = {}
    named = with_named_agencies(payload)
    with batch_lookups(session):
        for action in candidates:
            try:
                verdict = preflight_action(session, named, action,
                                           resource_keys=resource_keys,
                                           opportunities=opportunities, enabled=None,
                                           log_seen=log_seen)
            except Exception as exc:                    # noqa: BLE001
                counts['incomplete'] += 1
                logger.warning('xras recheck: preflight raised (%s)', exc)
                continue
            counts[verdict.status] = counts.get(verdict.status, 0) + 1
            if verdict.action_id is not None:
                verdicts[verdict.action_id] = verdict_to_dict(verdict)
    return verdicts, counts


def _preflight_maps(reader, payload):
    """``(resource_keys, opportunities)`` for one request's preflight. Guarded."""
    from sam.integration.xras_api.people import resource_key_map
    resource_keys = None
    try:
        resource_keys = resource_key_map(reader.get_resources())
    except Exception:                                   # noqa: BLE001
        resource_keys = None

    opportunities = None
    opp_id = payload.get('opportunityId')
    try:
        found = reader.get_opportunities([opp_id]) if opp_id is not None else []
        opportunities = {o['opportunityId']: o for o in (found or ())
                         if isinstance(o, dict) and o.get('opportunityId') is not None}
    except Exception:                                   # noqa: BLE001
        opportunities = None
    return resource_keys, opportunities


def _still_pending(request_number: str) -> bool:
    """Does SAM still lack a project for this request number?

    Read straight from the published snapshot rather than the database: the
    entry being patched is replacing one the sweep produced, and this flag is
    the sweep's own set-difference. Re-deriving it from a fresh DB query would
    make a patched row disagree with its neighbors the moment a project is
    created between two sweeps — which is exactly the drift the shared builder
    exists to prevent. Defaults to ``True``: a row on this card is there
    because its handoff has not happened.
    """
    from sam.integration.xras_api.cache import load_requests_index
    payload = load_requests_index()
    rows = (payload or {}).get('rows') or []
    wanted = str(request_number).strip()
    for row in rows:
        if isinstance(row, dict) and str(row.get('request_number') or '').strip() == wanted:
            return bool(row.get('pending_push'))
    return True


# operations

def merge_placeholder(session_factory, *, source_username, target_username,
                      operator, comment=None, client=None) -> RemediationOutcome:
    """Merge an XRAS placeholder into the real identity. **Destructive.**

    XRAS deletes *source* and folds its roles into *target*, after which XRAS
    sends the real username and the blocked handoff can proceed. This does not
    create a SAM account — SAM never originates users — so a person with no SAM
    row correctly stays on *Pending Users*, re-classified from "erroneously
    reconciled placeholder" to an ordinary "create".

    The client refuses if *target* does not already resolve in XRAS: the API
    will happily *"merge a username into an existing/new username"*, so a typo
    would mint a fresh identity holding the placeholder's roles, which is worse
    than the bug being fixed.

    Both people-cache entries are invalidated afterwards, source and target.
    Without it the four-hour ``xras_people`` TTL keeps serving the placeholder
    to the very card the merge just fixed, and a second click 404s.
    """
    from sam.integration.xras_api.base import XrasSourceUnavailable, XrasWriteRejected

    admin = admin_client(client)
    event_id = _open_event(session_factory, operation='merge_person',
                           created_by=operator, username=source_username,
                           target_username=target_username, comment=comment)

    try:
        result = admin.merge_person(source_username, target_username)
    except XrasWriteRejected as exc:
        _close_event(session_factory, event_id, **_rejection_fields(exc))
        # `result=exc` on every rejection path, uniformly: the route's error
        # rendering reads `errors[]` off it, and a rejection that dropped the
        # exception would render a refusal with none of XRAS's reasons.
        return RemediationOutcome(event_id, status='rejected', error=str(exc),
                                  result=exc)
    except XrasSourceUnavailable as exc:
        _close_event(session_factory, event_id, status='error',
                     outcome_reason=str(exc))
        return RemediationOutcome(event_id, status='error', error=str(exc))

    _close_event(session_factory, event_id, **_outcome_fields(result))

    patched = True
    if result.succeeded:
        from sam.integration.xras_api.cache import (drop_pending_worklist_row,
                                                    invalidate_person)
        invalidate_person(source_username)
        invalidate_person(target_username)
        patched = _patch_requests_naming(source_username,
                                         session_factory=session_factory)
        _dismiss_merged_requests(session_factory, source_username, target_username,
                                 operator)
        _repoint_submissions(session_factory, source_username, target_username)
        # Best-effort: the Pending Users card renders the cached pending half,
        # so a just-merged placeholder would keep its row until the next sweep.
        try:
            drop_pending_worklist_row(source_username)
        except Exception:                            # noqa: BLE001
            logger.warning('merge_placeholder: could not drop the pending '
                           'worklist row for %s', source_username, exc_info=True)

    return RemediationOutcome(event_id, result=result, status=result.status,
                              patched=patched)


def _dismiss_merged_requests(session_factory, source_username, target_username,
                             operator) -> int:
    """Dismiss the placeholder's open account requests. Fulfillment matches by email,
    so a target holding another address would leave them in NUSD's queue for good.
    Best-effort: the merge already happened."""
    from sam.core.account_requests import OPEN_STATES
    from sam.queries.account_requests import requests_by_xras_username
    try:
        with session_factory() as session:
            rows = [r for reqs in requests_by_xras_username(session, [source_username]).values()
                    for r in reqs if r.state in OPEN_STATES]
            for row in rows:
                row.mark_merged(target_username, operator)
            session.commit()
            return len(rows)
    except Exception:                                   # noqa: BLE001
        logger.warning('merge_placeholder: could not dismiss the account requests for %s',
                       source_username, exc_info=True)
        return 0


def _repoint_submissions(session_factory, source_username, target_username) -> int:
    """Point the placeholder's ``xras_submission`` rows at the target, as XRAS now does.
    Best-effort: the merge already happened."""
    from sqlalchemy import func

    from sam.core.users import User
    from sam.integration.xras_submission import XrasSubmission
    try:
        with session_factory() as session:
            user = User.get_by_username(session, target_username)
            rows = session.query(XrasSubmission).filter(
                func.lower(XrasSubmission.xa_user) == str(source_username).strip().lower()).all()
            for row in rows:
                row.repoint(target_username, user.user_id if user else None)
            session.commit()
            return len(rows)
    except Exception:                                   # noqa: BLE001
        logger.warning('merge_placeholder: could not repoint the submissions of %s',
                       source_username, exc_info=True)
        return 0


def merge_fulfilled_visitors(session_factory, *, operator: str,
                             client=None) -> Dict[str, Any]:
    """Merge each ``/request`` placeholder whose account now exists into it
    (docs/plans/implemented/XRAS_SUBMISSION_SPRINT2.md 3b).

    The target is the SAM user reconcile fulfilled the registration with, by email.
    A target XRAS does not know yet waits for the next pass: merging into it would
    create it. ``merged`` lists ``(placeholder, target, request ids)``.
    """
    from sam.integration.xras_api.base import XrasSourceUnavailable
    from sam.integration.xras_submission import submissions_for_registration
    from sam.queries.account_notices import ticket_handle
    from sam.queries.account_requests import visitors_to_merge
    with session_factory() as session:
        due = visitors_to_merge(session)
    out: Dict[str, Any] = {'due': len(due), 'waiting': 0, 'failed': 0, 'merged': []}
    if not due:
        return out
    admin = admin_client(client)
    for request_id, source, target in due:
        try:
            known = admin.get_person(target) is not None
        except XrasSourceUnavailable:
            known = False
        if not known:
            out['waiting'] += 1
            continue
        with session_factory() as session:
            lines = [r.request_id for r in submissions_for_registration(
                session, request_id, include_aborted=True) if r.request_id]
        outcome = merge_placeholder(
            session_factory, source_username=source, target_username=target,
            operator=operator, client=admin,
            comment=f'{ticket_handle(request_id)}: the account for a New filed at /request exists')
        if outcome.succeeded:
            out['merged'].append((source, target, lines))
        else:
            out['failed'] += 1
    return out


def ready_to_merge(session, *, since=None, index=None) -> List[Dict[str, Any]]:
    """The Accounts card's "Ready to merge" set, from the swept worklist; no XRAS read.

    A placeholder on an approved request (posted or not) whose email one active SAM user holds,
    checked against the request *index*'s current rosters (loaded here when not given); *since*
    bounds the pushes read (the task passes the sweep's window), so no refused push of any age
    can put one here.
    """
    from sam.queries.xras_accounts import (assemble_worklist, load_pending_worklist_rows,
                                           load_request_index)
    from sam.queries.xras_identity_report import identity_merge_report
    feed = load_pending_worklist_rows()
    if not feed.checked:
        return []
    worklist = assemble_worklist(session, validate=False, max_lookups=0, since=since,
                                 pending_rows=feed.rows,
                                 index=index if index is not None else load_request_index()).rows
    return [t for t in identity_merge_report(worklist)['targets']
            if t.get('username') and t.get('target_username') and t.get('target_active')]


def _record_gone(session_factory, operator: str, target: Dict[str, Any]) -> None:
    """A ``rejected`` merge_person row: who found the placeholder gone, and the no-retry mark."""
    event_id = _open_event(session_factory, operation='merge_person', created_by=operator,
                           username=target['username'],
                           target_username=target.get('target_username'),
                           comment='Ready to merge: XRAS holds no such person')
    _close_event(session_factory, event_id, status='rejected',
                 outcome_reason='XRAS holds no such person')


def merge_ready_placeholders(session_factory, *, operator: str, cap: int,
                             client=None, since=None) -> Dict[str, Any]:
    """Merge each "Ready to merge" placeholder into its SAM user's XRAS identity, *cap* a run.

    A placeholder a task already tried (``task_merge_attempts``) is ``refused``, never retried;
    a target XRAS does not hold yet is ``waiting`` (merging would create it); a placeholder
    XRAS no longer holds is ``gone``, recorded as a ``rejected`` event so the next run refuses
    it. ``merged`` lists ``(placeholder, target)``.
    """
    from sam.integration.xras import task_merge_attempts
    from sam.integration.xras_api.base import XrasSourceUnavailable
    with session_factory() as session:
        due = ready_to_merge(session, since=since)
        tried = task_merge_attempts(session, [t['username'] for t in due])
    out: Dict[str, Any] = {'due': len(due), 'merged': [], 'waiting': 0, 'refused': 0,
                           'gone': 0, 'failed': 0}
    if not due:
        return out
    admin = admin_client(client)
    for target in due:
        source, into = target['username'], target['target_username']
        if source.casefold() in tried:
            out['refused'] += 1
            continue
        if len(out['merged']) + out['failed'] >= cap:
            break
        try:
            if admin.get_person(source) is None:
                out['gone'] += 1
                _record_gone(session_factory, operator, target)
                continue
            if admin.get_person(into) is None:
                out['waiting'] += 1
                continue
        except XrasSourceUnavailable:
            out['waiting'] += 1
            break
        outcome = merge_placeholder(
            session_factory, source_username=source, target_username=into,
            operator=operator, client=admin,
            comment=f'Ready to merge: {target.get("email") or "the email"} resolves to {into}')
        if outcome.succeeded:
            out['merged'].append((source, into))
        else:
            out['failed'] += 1
    return out


def close_stale_placeholders(session_factory, *, operator: str, cap: int,
                             client=None, since=None) -> Dict[str, Any]:
    """Dismiss each fulfilled placeholder request no pending push names whose placeholder
    XRAS no longer holds (merged or removed there by hand) or holds on no request roster
    (edited off by hand, never merged: ``off_roster``); *cap* XRAS person reads a run."""
    from sam.integration.xras_api.base import XrasSourceUnavailable
    from sam.queries.account_requests import stale_placeholder_requests
    from sam.queries.xras_accounts import load_request_index
    out = {'checked': 0, 'closed': 0, 'off_roster': 0, 'kept': 0}
    index = load_request_index()
    with session_factory() as session:
        ready = [t['username'] for t in ready_to_merge(session, since=since, index=index)]
        ids = [(r.account_request_id, r.xras_username)
               for r in stale_placeholder_requests(session, exclude=ready)][:cap]
    if not ids:
        return out
    # A placeholder XRAS keeps but no roster names was edited off by hand: left "kept", it
    # costs one read and one cap slot every run (six rows, 2026-11-05). The index names the
    # pending cohort only (a posted request leaves it), so the person's own roles report
    # decides, read only for a row the index would dismiss.
    named = set().union(*index.rosters.values()) if index.checked and index.rosters else None
    admin = admin_client(client)
    gone = []
    for request_id, username in ids:
        try:
            person = admin.get_person(username)
            rostered = (person is None or named is None or username.casefold() in named
                        or _holds_a_request_role(admin.reader.get_person_roles(username)))
        except XrasSourceUnavailable:
            break
        out['checked'] += 1
        if person is None:
            gone.append((request_id, f'XRAS no longer holds placeholder {username}: '
                                     'merged or removed in XRAS'))
        elif not rostered:
            out['off_roster'] += 1
            gone.append((request_id, f'XRAS holds placeholder {username} on no request '
                                     'roster: edited off by hand; the account exists in SAM'))
        else:
            out['kept'] += 1
    if gone:
        from sam.core.account_requests import OPEN_STATES, AccountRequest
        with session_factory() as session:
            for request_id, reason in gone:
                row = session.get(AccountRequest, request_id)
                if row is not None and row.state in OPEN_STATES:
                    row.dismiss(operator, reason)
                    out['closed'] += 1
            session.commit()
    return out


def _holds_a_request_role(roles: Optional[Dict[str, Any]]) -> bool:
    """Does a ``reports/username`` payload list any request? An unreadable one (None) counts as yes."""
    if roles is None:
        return True
    return any(isinstance(g, dict) and g.get('requests')
               for g in roles.get('requestRoles') or ())


def _patch_requests_naming(username: str, *, session_factory=None) -> bool:
    """Refresh every index entry whose roster carries *username*.

    A merged placeholder is usually on one or two requests, so this is a
    handful of reads at most. Done by re-fetching rather than editing the
    cached rosters in place, because the *whole* entry changes: the username on
    the wire is now the real one.
    """
    from sam.integration.xras_api.cache import load_requests_index

    payload = load_requests_index()
    rows = (payload or {}).get('rows') or []
    wanted = str(username).strip().casefold()
    numbers = [row.get('request_number') for row in rows
               if isinstance(row, dict)
               and any(str(r.get('username') or '').casefold() == wanted
                       for r in (row.get('roster') or []))]
    if not numbers:
        return True
    return all(refresh_index_entry(number, session_factory=session_factory)
               for number in numbers if number)


def withdraw_action(session_factory, *, request_number, request_id, action_id,
                    pi_username, operator, comment,
                    client=None) -> RemediationOutcome:
    """De-approve one action back to a draft (``Incomplete``) in XRAS.

    WARNING: Not archival and not deletion — it reverts the award to a draft and
    **rewrites the XRAS record** so the history no longer shows an approval.
    A PI can re-submit it. For a single-action request the whole request follows
    to ``Incomplete``, which is what drops it out of the Approved enumeration;
    a request with a surviving approved sibling stays ``Approved``, so "close
    this request" is really "withdraw each stuck action".

    *comment* is required by the caller's schema, not by this function — a
    de-approval of someone's award with no stated reason is not an audit trail.
    """
    return _action_op('withdraw_action', session_factory,
                      request_number=request_number, request_id=request_id,
                      action_id=action_id, pi_username=pi_username,
                      operator=operator, comment=comment, client=client)


def resubmit_action(session_factory, *, request_number, request_id, action_id,
                    pi_username, operator, comment=None, preflight=True,
                    client=None) -> RemediationOutcome:
    """Re-submit a drafted action. It lands in ``Under Review``, not ``Submitted``.

    The client validates first as the same impersonated user and refuses on a
    failure, carrying XRAS's own ``errors[]`` for the modal to render.

    WARNING: That verdict is a function of *who* is impersonated — the same action can
    validate as the PI and fail as the Allocation Manager — so the preflight is
    only meaningful alongside the user it ran as.
    """
    return _action_op('submit_action', session_factory,
                      request_number=request_number, request_id=request_id,
                      action_id=action_id, pi_username=pi_username,
                      operator=operator, comment=comment, client=client,
                      preflight=preflight)


def _action_op(operation, session_factory, *, request_number, request_id,
               action_id, pi_username, operator, comment, client,
               preflight=None) -> RemediationOutcome:
    """Withdraw or re-submit one action — the shared editor body with the
    action dispatch. Withdraw and re-submit are the two ``_act`` verbs; the
    only variation here is which one runs and whether re-submit preflights."""
    if operation == 'withdraw_action':
        def dispatch(admin):
            return admin.withdraw_action(request_id, action_id,
                                         request_number=request_number,
                                         xa_user=pi_username)
    else:
        def dispatch(admin):
            return admin.submit_action(request_id, action_id,
                                       request_number=request_number,
                                       xa_user=pi_username,
                                       preflight=bool(preflight))

    return audited_write(
        operation, session_factory, dispatch,
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def change_role(session_factory, *, add, request_number, request_id, username,
                operator, xa_user, role=None, role_id=None, comment=None,
                client=None, refresh=None) -> RemediationOutcome:
    """Add *username* to the request's roster in *role*, or remove *role_id*.

    Add and remove are one function because they are one operator gesture — a
    roster fixup — and share every piece of plumbing. They differ only in which
    identifier is authoritative: an add names a **username** and a role, while a
    removal names a **roleId**, since one person can hold two roles and only the
    id says which one goes.

    No person parameters are ever sent. The route accepts an optional set that
    XRAS uses to *create* the person, with ``isReconciled`` defaulting to
    **true** — the precise mechanism that mints the stuck placeholders this
    whole feature exists to clean up.
    """
    from sam.integration.xras_api.admin_client import role_type

    resolved = role_type(role) if role is not None else None

    if add:
        def dispatch(admin):
            return admin.add_role(request_id, resolved, username,
                                  request_number=request_number,
                                  xa_user=xa_user)
        # The roleId only exists once XRAS has assigned it, so an add's audit
        # row learns its own identifier at completion — and that identifier is
        # what an undo would need. (A remove already knows its roleId at open.)
        def close_extra(result):
            return {'role_id': result.extra.get('role_id')}
    else:
        def dispatch(admin):
            return admin.remove_role(request_id, role_id,
                                     request_number=request_number,
                                     xa_user=xa_user)
        close_extra = None

    return audited_write(
        'add_role' if add else 'remove_role', session_factory, dispatch,
        open_fields=dict(created_by=operator, xa_user=xa_user, username=username,
                         request_number=request_number, request_id=request_id,
                         role_id=None if add else role_id,
                         role_type=resolved.name if resolved else None,
                         comment=comment),
        request_number=request_number, client=client, close_extra=close_extra,
        refresh=refresh)


_MAKE_PI_VERBS = {'add': ('added', 'adding'), 'keep': ('kept', 'keeping'),
                  'remove': ('removed', 'removing')}


@dataclass(frozen=True)
class MakePiOutcome:
    """The steps :func:`make_pi` ran, in order, as ``(verb, what, outcome)``; the last may have failed."""
    steps: Tuple[Tuple[str, str, RemediationOutcome], ...]
    patched: bool = False

    @property
    def completed(self) -> bool:
        return bool(self.steps) and all(o.status == 'verified' for _, _, o in self.steps)

    @property
    def landed(self) -> Tuple[str, ...]:
        """``('added ebenedict as PI', ...)``: the steps XRAS confirmed."""
        return tuple(f'{_MAKE_PI_VERBS[verb][0]} {what}'
                     for verb, what, o in self.steps if o.status == 'verified')

    @property
    def failure(self) -> Optional[Tuple[str, RemediationOutcome]]:
        """``('removing kristenr as PI', outcome)`` for the step that stopped it, else ``None``."""
        return next(((f'{_MAKE_PI_VERBS[verb][1]} {what}', o)
                     for verb, what, o in self.steps if o.status != 'verified'), None)


def make_pi(session_factory, *, request_number, request_id, roster, target_role_id,
            operator, xa_user, client=None) -> MakePiOutcome:
    """Make the holder of *target_role_id* the request's PI, in the order XRAS allows.

    XRAS refuses to remove a role-holder's only role when SAM acts as that person, so
    removing the old PI first fails. The order here: add the target as PI (acting as
    the current PI), keep each old PI on the roster as User and drop their PI role
    (acting as the new PI), then drop the target's old role. Each step is its own
    audited write; the first that does not verify stops the rest. The card is patched
    once, at the end.
    """
    from sam.integration.xras_api.vocabulary import PI_ROLE_TYPE_ID, role_type

    user_type = role_type('User').type_id
    target = next(r for r in roster if r.get('role_id') == target_role_id)
    new_pi = target['username']
    old_pi_roles = [r for r in roster if r.get('role_type_id') == PI_ROLE_TYPE_ID
                    and r.get('role_id') is not None
                    and (r.get('username') or '').casefold() != new_pi.casefold()]
    holds_user = {(r.get('username') or '').casefold() for r in roster
                  if r.get('role_type_id') == user_type}

    plan = [('add', f'{new_pi} as PI',
             dict(add=True, username=new_pi, role='PI', xa_user=xa_user))]
    for username in dict.fromkeys(r['username'] for r in old_pi_roles):
        if username.casefold() not in holds_user:
            plan.append(('keep', f'{username} as User',
                         dict(add=True, username=username, role='User', xa_user=new_pi)))
    for r in old_pi_roles:
        plan.append(('remove', f"{r['username']} as PI",
                     dict(add=False, username=r['username'], role_id=r['role_id'],
                          xa_user=new_pi)))
    plan.append(('remove', f"{new_pi} as {target.get('role_type') or 'their old role'}",
                 dict(add=False, username=new_pi, role_id=target_role_id, xa_user=new_pi)))

    steps = []
    for verb, what, kwargs in plan:
        outcome = change_role(session_factory, request_number=request_number,
                              request_id=request_id, operator=operator, client=client,
                              refresh=lambda: False, **kwargs)
        steps.append((verb, what, outcome))
        if outcome.status != 'verified':
            break
    landed = any(o.status == 'verified' for _, _, o in steps)
    patched = landed and refresh_index_entry(request_number, session_factory=session_factory)
    return MakePiOutcome(tuple(steps), patched)


# the request editor (Part B): resources & allocation dates

def audited_write(operation, session_factory, dispatch, *, open_fields,
               request_number, client=None, close_extra=None, refresh=None
               ) -> RemediationOutcome:
    """One audited XRAS write: open -> dispatch -> close -> patch.

    Every remediation verb and every submission step runs through here. The audit
    row is committed ``attempted`` before the write leaves, closed on a fresh
    session after, and the card entry is patched only on a verified success.
    ``dispatch`` runs the client call, ``open_fields`` are the columns the
    ``attempted`` row carries, ``close_extra(result) -> dict`` adds columns to the
    success close (``add_role``'s ``roleId``), and ``refresh()`` replaces the card
    patch (the rename's; a submission on an unnumbered draft passes a no-op).
    """
    from sam.integration.xras_api.base import (
        XrasSourceUnavailable,
        XrasWriteRejected,
    )

    admin = admin_client(client)
    event_id = _open_event(session_factory, operation=operation, **open_fields)

    try:
        result = dispatch(admin)
    except XrasWriteRejected as exc:
        _close_event(session_factory, event_id, **_rejection_fields(exc))
        return RemediationOutcome(event_id, status='rejected', error=str(exc),
                                  result=exc)
    except XrasSourceUnavailable as exc:
        _close_event(session_factory, event_id, status='error',
                     outcome_reason=str(exc))
        return RemediationOutcome(event_id, status='error', error=str(exc))

    extra = close_extra(result) if close_extra else {}
    _close_event(session_factory, event_id, **extra, **_outcome_fields(result))
    if not result.succeeded:
        patched = True
    elif refresh is not None:
        patched = refresh()
    else:
        patched = refresh_index_entry(request_number, session_factory=session_factory)
    return RemediationOutcome(event_id, result=result, status=result.status,
                              patched=patched)


def update_resource_amount(session_factory, *, request_number, request_id,
                           action_id, resource_id, amount, pi_username,
                           operator, comment=None, context=None,
                           client=None) -> RemediationOutcome:
    """Set one resource's amount (add-or-update its stage line) in XRAS.

    On our current key this edits the **Requested** figure — the requested
    value, not the award. ``comment`` doubles as the resource's XRAS ``comments``
    field and the audit note.
    """
    return audited_write(
        'update_resource_amount', session_factory,
        lambda admin: admin.update_resource_amount(
            request_id, action_id, resource_id, amount,
            request_number=request_number, xa_user=pi_username,
            comments=comment, context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def remove_resource(session_factory, *, request_number, request_id, action_id,
                    resource_id, pi_username, operator, comment=None,
                    context=None, client=None) -> RemediationOutcome:
    """Delete one resource's stage line (Requested-only on our current key)."""
    return audited_write(
        'remove_resource', session_factory,
        lambda admin: admin.remove_resource(
            request_id, action_id, resource_id,
            request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def set_action_dates(session_factory, *, request_number, request_id, action_id,
                     begin_date, end_date, pi_username, operator, comment=None,
                     context=None, client=None) -> RemediationOutcome:
    """Create an allocation-date range on one action in XRAS."""
    return audited_write(
        'set_action_dates', session_factory,
        lambda admin: admin.set_action_dates(
            request_id, action_id, begin_date, end_date,
            request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def update_action_dates(session_factory, *, request_number, request_id,
                        action_id, allocation_date_id, begin_date, end_date,
                        pi_username, operator, comment=None, context=None,
                        client=None) -> RemediationOutcome:
    """Update one allocation-date range in place."""
    return audited_write(
        'update_action_dates', session_factory,
        lambda admin: admin.update_action_dates(
            request_id, action_id, allocation_date_id, begin_date, end_date,
            request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def remove_action_dates(session_factory, *, request_number, request_id,
                        action_id, allocation_date_id, pi_username, operator,
                        comment=None, context=None,
                        client=None) -> RemediationOutcome:
    """Delete one allocation-date range."""
    return audited_write(
        'remove_action_dates', session_factory,
        lambda admin: admin.remove_action_dates(
            request_id, action_id, allocation_date_id,
            request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


def update_request_attributes(session_factory, *, request_number, request_id,
                              fields, pi_username, operator, comment=None,
                              context=None, client=None) -> RemediationOutcome:
    """Set request-level text attributes. ``fields`` is a wire-named dict."""
    return audited_write(
        'update_attributes', session_factory,
        lambda admin: admin.update_request_attributes(
            request_id, request_number=request_number, xa_user=pi_username,
            context=context, **fields),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         comment=comment),
        request_number=request_number, client=client)


def update_action(session_factory, *, request_number, request_id, action_id,
                  fields, pi_username, operator, comment=None, context=None,
                  client=None) -> RemediationOutcome:
    """Set action-level text fields. ``fields`` is a wire-named dict."""
    return audited_write(
        'update_action', session_factory,
        lambda admin: admin.update_action(
            request_id, action_id, request_number=request_number,
            xa_user=pi_username, context=context, **fields),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         action_id=action_id, comment=comment),
        request_number=request_number, client=client)


# destructive lifecycle (Part C, ADMIN_XRAS only)
#
# WARNING: Irreversible in XRAS and NOT live-probed. Same audit-before-dispatch
# discipline as every op — the record survives whether or not the destructive
# call is confirmed. On a verified delete the request is patched OUT of the card
# (`refresh_index_entry` re-reads, finds nothing, drops the row).

def delete_request(session_factory, *, request_number, request_id, pi_username,
                   operator, comment=None, context=None,
                   client=None) -> RemediationOutcome:
    """Delete a whole request in XRAS. **Irreversible.**"""
    return audited_write(
        'delete_request', session_factory,
        lambda admin: admin.delete_request(
            request_id, request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         comment=comment),
        request_number=request_number, client=client)


def renew_request(session_factory, *, request_number, request_id, pi_username,
                  operator, comment=None, context=None,
                  client=None) -> RemediationOutcome:
    """Spawn a renewal of a request in XRAS."""
    return audited_write(
        'renew_request', session_factory,
        lambda admin: admin.renew_request(
            request_id, request_number=request_number, xa_user=pi_username,
            context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         comment=comment),
        request_number=request_number, client=client)


def add_action(session_factory, *, request_number, request_id, action_type,
               pi_username, operator, comment=None, context=None,
               client=None) -> RemediationOutcome:
    """Add an action to a request in XRAS."""
    return audited_write(
        'add_action', session_factory,
        lambda admin: admin.add_action(
            request_id, action_type, request_number=request_number,
            xa_user=pi_username, context=context),
        open_fields=dict(created_by=operator, xa_user=pi_username,
                         request_number=request_number, request_id=request_id,
                         comment=comment),
        request_number=request_number, client=client)


# SAM's own rename after a New lands (docs/plans/implemented/XRAS_CLOSED_LOOP.md)

#: :func:`rename_request` statuses meaning the line now answers the new number.
RENAME_DONE = ('verified', 'already_renamed')


def rename_armed() -> bool:
    """Whether the webapp renames after a post: ``XRAS_RENAME_ENABLED`` and the write lever.

    The task's own locks are ``SAM_TASKS_DISABLED`` and its env; this one is the route's.
    """
    from sam.integration._config import config_bool
    from sam.integration.xras_api.config import xras_write_configured
    return config_bool('XRAS_RENAME_ENABLED', False) and xras_write_configured()


def _rename_identity(line) -> Optional[str]:
    """The PI, else the Allocation Manager: the role holders a rename may act as."""
    from sam.queries.xras_requests import (ADMIN_ROLE_TYPE_ID, resolve_pi, resolve_role,
                                           roster_from_payload)
    roster = roster_from_payload(line or {})
    return resolve_pi(roster) or (resolve_role(roster, ADMIN_ROLE_TYPE_ID) or {}).get('username')


def rename_plan(line, *, request_id, old_number, new_number):
    """``(state, xa_user, why)`` for a line read by id; ``state`` is ``rename`` or the reason not to."""
    current = (line or {}).get('requestNumber')
    if current == new_number:
        return 'already_renamed', None, None
    if current != old_number:
        return 'skipped', None, f'requestId {request_id} answers {current!r}, not {old_number!r}'
    xa_user = _rename_identity(line)
    if xa_user is None:
        return ('no_role_holder', None,
                f'requestId {request_id} has no PI or Allocation Manager to act as')
    return 'rename', xa_user, None


def _rekey_overrides(session_factory, old_number, new_number) -> None:
    """Move the request's ingest overrides and recommender notes to its new number; never raises."""
    from sam.integration.xras import XrasRequestNote, XrasRequestOverride
    try:
        with session_factory() as session:
            moved, collided = XrasRequestOverride.rekey(
                session, old_number=old_number, new_number=new_number)
            _, notes_collided = XrasRequestNote.rekey(
                session, old_number=old_number, new_number=new_number)
            session.commit()
        if collided:
            logger.warning('xras rename %s -> %s: %s overrides left on %s; the new '
                           'number already holds that kind', old_number, new_number,
                           ', '.join(collided), old_number)
        if notes_collided:
            logger.warning('xras rename %s -> %s: notes from %s left on %s; the new '
                           'number already holds one', old_number, new_number,
                           ', '.join(notes_collided), old_number)
    except Exception:                                   # noqa: BLE001
        logger.exception('xras rename %s -> %s: could not move its overrides and notes',
                         old_number, new_number)


def rename_request(session_factory, *, request_id, old_number, new_number, operator,
                   client=None) -> RemediationOutcome:
    """Rename one request line *old_number* -> *new_number* as its PI, audited.

    Reads the line by id first, so a line already renamed (the route and the task
    can both reach it) costs no write, and one answering a third number is left alone.
    """
    from sam.integration.xras_api.base import XrasSourceUnavailable

    admin = admin_client(client)
    try:
        line = admin.reader.get_request_by_id(request_id)
    except XrasSourceUnavailable as exc:
        return RemediationOutcome(None, status='error', error=f'pre-read failed: {exc}')
    state, xa_user, why = rename_plan(line, request_id=request_id,
                                      old_number=old_number, new_number=new_number)
    if state == 'already_renamed':
        _rekey_overrides(session_factory, old_number, new_number)
    if state != 'rename':
        return RemediationOutcome(None, status=state, error=why)

    outcome = audited_write(
        'rename_request', session_factory,
        lambda a: a.rename_request(request_id, old_number=old_number,
                                   new_number=new_number, xa_user=xa_user),
        open_fields=dict(created_by=operator, xa_user=xa_user,
                         request_number=old_number, request_id=request_id,
                         comment=f'rename {old_number} -> {new_number}'),
        request_number=old_number, client=admin,
        refresh=lambda: refresh_index_entry(
            new_number, session_factory=session_factory,
            index_key=old_number, pending_push=False))
    if outcome.succeeded:
        _rekey_overrides(session_factory, old_number, new_number)
    return outcome
