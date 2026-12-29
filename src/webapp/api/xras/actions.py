"""``POST /api/xras/v1/actions`` -- the only writing surface on the XRAS integration.

Authenticate, parse, audit, then dispatch -- unless ``XRAS_ACTIONS_CAPTURE_ONLY``
is on. Two flags gate dispatch and they are not the same flag: that one is the
interlock, while ``XRAS_ACTIONS_ENABLED`` is the per-type triage lever checked
inside :mod:`sam.xras.dispatch`.

Order of operations, and the part that is not negotiable::

    JSON parse fails -> row (status='failed', action_type=NULL) -> 400
    schema rejects   -> row (status='failed')                   -> 422
    row (status='received')        <- BEFORE dispatch
    dispatch
      capture-only   -> stays 'received'                        -> 200
      success        -> 'processed' + projcode_result           -> 200
      validation errs-> 'failed' + error_messages               -> 422
      no serviceable -> 'manual'                                -> 200

Legacy's only record of an action is an email and its only replay mechanism is
pasting JSON into a form, so a row written only on success would be a success
log rather than an audit trail. Persisting first is what makes replay possible
when a handler explodes.

WARNING: the row is committed on its OWN connection, outside the handler
transaction. ``management_transaction`` rolls the whole session back on
exception, so an audit row enrolled in it would vanish in exactly the case it
exists for. :func:`_record` and :func:`_finish` open short-lived sessions and
commit immediately. No happy-path test would catch this.

Status codes are a deliberate improvement, not a port: legacy answers 500 with
an opaque timestamp for both a malformed body and a failed validation, and 200
for an action it silently parked. Here 400 is a malformed body and 422 a failed
validation, and the 422 body carries the accumulated ordered error list because
XRAS admins read it directly in their "Accounting Service Posts" panel.

A parked action is distinguished on the wire -- the one place this contract
deliberately leaves legacy behind, which answered a bare ``'OK'`` byte-identical
to a success. ``manual`` answers :data:`_MANUAL_MESSAGE` while ``processed``
keeps ``'OK'``. The **status stays 200**: ACCESS treats any other status as an
error, and a parked action is not one. Decision recorded at
``docs/xras/incoming/XRAS_CUTOVER_RUNBOOK.md`` gate 4.
"""

import json
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

from flask import current_app, g, request
from marshmallow import ValidationError
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from sam.integration.xras import XrasActionLog
from sam.schemas.forms import XrasActionSchema
from sam.xras.dispatch import (
    dispatch_action,
    parse_enabled_action_types,
    select_service,
)
from sam.xras.errors import XrasActionRejected
# Imported for its side effect: every handler module registers itself with the
# dispatcher at import time. Without this the registry is empty and every action
# takes the manual-fallback arm — which fails quietly, as a plausible-looking
# 'manual' row rather than an error.
import sam.xras.handlers  # noqa: F401
from webapp.api.helpers import flatten_errors
from webapp.extensions import csrf, db
from webapp.utils.api_auth import get_auth_actor

from . import bp, xras_api_required
from .serialize import xras_response

#: ``api_credentials.username`` is ``varchar(11)`` and ``xras_action_log.remote_actor``
#: matches it. ``xras_api_required`` closes the browser-session path, so the actor is
#: always an API-credential name and already within width — the slice is a guard
#: against a ``DataError`` turning an audit write into a 500, not an expected case.
_ACTOR_WIDTH = 11

#: ``xras_action_log.action_type`` / ``.request_number`` widths. Unlike the actor,
#: these are read off the *raw* payload dict on the 422 path — before the schema has
#: had a chance to reject them — so they are genuinely untrusted here.
_ACTION_TYPE_WIDTH = 32
_REQUEST_NUMBER_WIDTH = 30
#: ``projcode_result`` is ``varchar(30)``. Handler projcodes come from
#: ``project.projcode`` (also ``varchar(30)``) so this cannot bite today, but the value
#: crosses the same trust boundary as the two above — Transfer's comes straight from
#: ``requestNumber`` — and an audit write that 500s is what ``_fit`` exists to prevent.
_PROJCODE_RESULT_WIDTH = 30
#: ``xras_action_log.processed_by`` is ``varchar(35)`` — ``users.username`` width. The
#: slice lives here rather than at the four ``recheck.py`` call sites: a width guard
#: belongs next to the column it guards, or the fifth caller misses it.
_PROCESSED_BY_WIDTH = 35
#: ``service`` holds one of ``sam.xras.dispatch.SERVICES``; ``outcome_reason`` holds a
#: sentence written for whoever reads the row at 3am. Both bounded rather than ``TEXT``,
#: deliberately: a sentence that cannot overflow cannot lose the audit row.
_SERVICE_WIDTH = 16
_OUTCOME_REASON_WIDTH = 255

#: ``raw_payload`` and ``error_messages`` are ``TEXT`` — 65,535 **bytes**, not
#: characters, and the column is utf8mb3.
#:
#: WARNING: Under ``STRICT_TRANS_TABLES`` an oversized value does **not** truncate, it raises
#: ``1406 Data too long`` — so an unbounded write here loses the audit row entirely.
#: That is measured, not theoretical: ``tests/api/xras_audit_rows/test_audit_row_survives.py``
#: reproduced it against the test container before this guard existed.
_TEXT_WIDTH = 65_535

#: Room reserved for the truncation marker itself, which must always fit.
_TRUNCATION_MARGIN = 512

#: How long an earlier post of the same ``actionId`` with no outcome still counts as
#: running. Well past gunicorn's 120 s worker timeout, so a row a crash left at
#: ``received`` stops blocking re-pushes; short enough that it never blocks a day.
_IN_FLIGHT_WINDOW = timedelta(minutes=15)

#: The wire message a **parked** action gets, in place of the ``'OK'`` a success gets.
#:
#: WARNING: Deliberately **not** ``DispatchResult.reason``. Three of the four park causes name
#: internal machinery — ``XRAS_ACTIONS_ENABLED``, an unregistered handler — that an ACCESS
#: admin can neither act on nor should see. The internal reason keeps going to
#: ``xras_action_log.outcome_reason``, which is what the operator surfaces read; this
#: string is the half that crosses the wire, and it is a contract.
_MANUAL_MESSAGE = (
    'Received and recorded. SAM does not apply this action automatically; '
    'NSF NCAR staff will apply it by hand. Nothing was changed by this request.'
)


def _truncate_bytes(text, width):
    """Cut *text* to *width* encoded bytes without splitting a character."""
    encoded = text.encode('utf-8')
    if len(encoded) <= width:
        return text, False
    return encoded[:width].decode('utf-8', errors='ignore'), True


def _strip_astral(text):
    """Replace codepoints above the BMP with U+FFFD.

    WARNING: For the **utf8mb3** columns only. utf8mb3 cannot represent a 4-byte character
    at all, and under ``STRICT_TRANS_TABLES`` that is not a truncation — MySQL raises
    ``1366 Incorrect string value`` and the audit row is lost. Same outcome as the
    ``1406`` overflow the widths guard, reached by encoding rather than by length.

    Deliberately **not** applied to ``raw_payload`` or ``error_messages``: those two
    columns are ``utf8mb4`` (``zz-90-xras_action_log.sql``) precisely so the body XRAS
    sent is stored as sent. The identifiers cannot follow them, because
    ``sam/queries/xras_activation.py`` joins ``request_number`` and ``projcode_result``
    against ``project.projcode`` and a mixed-charset comparison stops using the index
    (measured on production: ``type: const, rows: 1`` -> ``type: index, rows: 4650``).

    Lossy, and losing nothing anyone wanted — these columns hold projcodes, usernames
    and a fixed action vocabulary, where a 4-byte glyph carries no meaning. The
    original spelling stays recoverable from ``raw_payload``.
    """
    return ''.join('�' if ord(c) > 0xFFFF else c for c in text)


def _fit_payload(raw_payload):
    """Bound ``raw_payload``, announcing the cut. Returns ``(text, was_truncated)``.

    WARNING: A truncated payload is **not replayable** — the bytes are no longer valid JSON,
    and replay reads them back through the schema. The marker says so in the stored
    value itself, because an operator deciding whether to click Replay sees the payload
    long before they see any documentation.

    Truncating rather than refusing to record is the lesser evil in both directions:
    the row survives, and the caller is separately told the action was rejected, so
    nothing is silently applied against a payload we could not keep.
    """
    text, truncated = _truncate_bytes(raw_payload, _TEXT_WIDTH - _TRUNCATION_MARGIN)
    if not truncated:
        return text, False
    original = len(raw_payload.encode('utf-8'))
    return (f'{text}\n\n[TRUNCATED — original body was {original:,} bytes, exceeding '
            f'the {_TEXT_WIDTH:,}-byte raw_payload column. THIS PAYLOAD CANNOT BE '
            f'REPLAYED. Ask XRAS to resend.]'), True


def _fit_error_messages(messages):
    """Join the ordered error list, bounded, cutting on **message** boundaries.

    Not a byte slice: half a message is worse than a missing one, because it reads as
    a complete diagnostic. Whatever is dropped is counted in a final line, so a short
    list never passes for a complete one.

    Reachable in practice — the amplification runs the wrong way. One unmapped resource
    costs ~38 bytes of payload and yields ~52 bytes of message, so a legal body well
    inside its own column can produce an error list that is not.
    """
    if not messages:
        return None
    budget = _TEXT_WIDTH - _TRUNCATION_MARGIN
    kept, used = [], 0
    for message in messages:
        cost = len(message.encode('utf-8')) + 1
        if used + cost > budget:
            break
        kept.append(message)
        used += cost
    if len(kept) == len(messages):
        return '\n'.join(messages)
    dropped = len(messages) - len(kept)
    kept.append(f'[… and {dropped:,} more message(s), truncated to fit the '
                f'{_TEXT_WIDTH:,}-byte error_messages column. The 422 response '
                f'carried the complete list.]')
    return '\n'.join(kept)


def _fit_int(value):
    """Coerce an untrusted payload value to an int, or ``None``.

    ``actionId`` is read off the raw dict on the 400/422 paths, before the schema has
    had a chance to reject it, so it may be anything at all. Anything non-numeric
    becomes ``None`` rather than raising — the same trade ``_fit`` makes, for the same
    reason: an audit write that 500s is the one failure this table cannot afford.

    Negative and out-of-range values become ``None`` too, because the column is
    ``INT UNSIGNED`` and MySQL would reject them under ``STRICT_TRANS_TABLES``.
    """
    if value is None:
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 4_294_967_295 else None


def _fit(value, width):
    """Coerce an untrusted payload value to a column-safe string, or ``None``.

    XRAS sends absent scalars as JSON ``null``, so ``None`` stays ``None`` — a
    NULL ``action_type`` is meaningful ("we could not parse the body"). Anything
    else is stringified and truncated rather than allowed to raise: an audit write
    that 500s is the one failure mode this table cannot afford.

    Two ways to raise, and this guards both. Length is the obvious one. Encoding is
    the other: every column reached through here is **utf8mb3**, which cannot hold a
    4-byte character — see :func:`_strip_astral`. Sanitize *before* slicing, so a
    replacement character cannot be cut in half.

    ``width`` counts **characters**, correctly: MySQL ``VARCHAR(n)`` is n characters,
    while ``TEXT`` is 65,535 *bytes* — which is why the two TEXT columns go through
    :func:`_fit_payload` / :func:`_fit_error_messages` and count bytes instead.
    """
    if value is None:
        return None
    return _strip_astral(str(value))[:width]


def _record(*, status, raw_payload, action_type=None, request_number=None,
            action_id=None, request_id=None, error_messages=None,
            http_status=None, remote_actor=None, source_action_id=None,
            processed_by=None):
    """Write one audit row on a private connection and commit. Returns its id.

    Deliberately does **not** use ``db.session``: this row must outlive a rollback of
    whatever transaction the handler runs in. Returns the id rather than the instance
    because the instance detaches when the session closes.

    ``remote_actor`` / ``source_action_id`` / ``processed_by`` exist for the re-check path
    (``webapp/api/xras/recheck.py``), which deliberately routes through *this* helper
    rather than its own insert: ``tests/api/test_xras_access.py``'s ``action_log``
    fixture captures rows by monkeypatching this function, so a second insert helper
    would leak committed rows into the shared xdist database.
    """
    with Session(db.engine) as session:
        row = XrasActionLog(
            # Set from the APP clock. The DDL carries NO `DEFAULT CURRENT_TIMESTAMP`
            # any more, and that removal is deliberate: the default resolves in the
            # MySQL server's timezone, which is UTC in the dev/CI container while
            # SAM's convention is naive-Mountain — so a server-defaulted
            # received_time landed 6 hours ahead of the datetime.now() that
            # _finish() writes to processed_time, making a processed row look like
            # it completed before it arrived. With no default, a hand-written INSERT
            # that forgets the column fails loudly instead of lying quietly.
            received_time=datetime.now(),
            remote_actor=(remote_actor or get_auth_actor()
                          or 'unknown')[:_ACTOR_WIDTH],
            status=status,
            raw_payload=_fit_payload(raw_payload)[0],
            # Width guards, same reasoning as _ACTOR_WIDTH: on the 422 path these
            # come straight off an *unvalidated* payload dict, so an over-long or
            # non-string actionType would turn the audit write into a 500 — losing
            # precisely the row this table exists to keep.
            action_type=_fit(action_type, _ACTION_TYPE_WIDTH),
            request_number=_fit(request_number, _REQUEST_NUMBER_WIDTH),
            action_id=_fit_int(action_id),
            request_id=_fit_int(request_id),
            error_messages=_fit_error_messages(error_messages),
            http_status=http_status,
            source_action_id=source_action_id,
            processed_by=_fit(processed_by, _PROCESSED_BY_WIDTH),
        )
        session.add(row)
        session.commit()
        return row.xras_action_log_id


def _finish(log_id, *, status, projcode_result=None, error_messages=None,
            warnings=None, http_status=None, service=None, outcome_reason=None):
    """Update an existing audit row to its terminal state, again on its own connection."""
    with Session(db.engine) as session:
        row = session.get(XrasActionLog, log_id)
        if row is None:                      # pragma: no cover - defensive
            # Say so. A row that vanished between _record and _finish means the
            # audit trail lost an action, which is the one thing this table exists
            # to prevent — silence here would make it undiagnosable.
            current_app.logger.error(
                'XRAS audit row %s disappeared before close-out (status=%s)',
                log_id, status)
            return
        row.status = status
        row.processed_time = datetime.now()
        if projcode_result is not None:
            row.projcode_result = _fit(projcode_result, _PROJCODE_RESULT_WIDTH)
        if error_messages:
            row.error_messages = _fit_error_messages(error_messages)
        if warnings:
            # Same message-boundary bounding as error_messages — the 1406 trap
            # is the same at any width.
            row.warnings = _fit_error_messages(warnings)
        if http_status is not None:
            row.http_status = http_status
        if service is not None:
            row.service = _fit(service, _SERVICE_WIDTH)
        if outcome_reason is not None:
            row.outcome_reason = _fit(outcome_reason, _OUTCOME_REASON_WIDTH)
        session.commit()



def _errors(error_messages, status, *, count=None):
    """The 422 body: an ordered list an XRAS admin can act on, in the envelope.
    ``count`` is the blockers alone when the list carries extra lines."""
    count = len(error_messages) if count is None else count
    summary = f'{count} error{"" if count == 1 else "s"} processing action'
    return xras_response({'errors': error_messages}, message=summary, status=status)


def _parse_action(raw_payload):
    """Parse and validate one POST body. **The single spelling of the 400/422 ladder.**

    Returns ``(action, audit)``:

    - ``action`` is the validated dict, or ``None`` if the body did not survive.
    - ``audit`` is always the ``_record`` kwargs describing the outcome —
      ``status``, ``http_status``, and (except on the two 400 arms) the three
      identity columns. Callers merge their own kwargs on top and decide what to
      return.

    WARNING: **The three message strings are on the wire contract.** XRAS administrators
    read them in their "Accounting Service Posts" panel, the same standing as the
    error vocabulary in :mod:`sam.xras.errors`. Reproduce, do not tidy.

    WARNING: **Identity is read off the *raw* dict on the 422 arm, and off the *validated*
    action on the success arm.** That asymmetry is deliberate: a rejected body never
    passed the schema, so the only ``actionType`` / ``requestNumber`` / ``actionId``
    available are untrusted — which is exactly why :func:`_fit` and :func:`_fit_int`
    guard them. On the 400 arms there is no identity at all, and a NULL
    ``action_type`` is meaningful there: it says "we could not parse the body".

    This exists because there were two copies. ``recheck.py`` carried the second, and
    it had already drifted — it never passed ``action_id``, so every re-checked row
    stored NULL in the column the runbook's triage section reaches for first ("three
    posts sharing one ``action_id`` are a duplicate, not three awards"). The copy
    predated the column and nothing pointed the two at each other. One spelling now,
    so the next column added here cannot reach one path and miss the other.
    """
    try:
        parsed = json.loads(raw_payload)
    except ValueError as exc:
        return None, {'status': 'failed', 'http_status': 400,
                      'error_messages': [f'Malformed JSON body: {exc}']}

    if not isinstance(parsed, dict):
        return None, {
            'status': 'failed', 'http_status': 400,
            'error_messages': [
                f'Expected a JSON object, got {type(parsed).__name__}'],
        }

    try:
        action = XrasActionSchema().load(parsed)
    except ValidationError as exc:
        # XRAS never retries a refused post (a person re-pushes it), so 422, not 500;
        # see docs/plans/XRAS_INGEST_IMPROVEMENTS.md § 2.6.
        return None, {'status': 'failed', 'http_status': 422,
                      'error_messages': flatten_errors(exc.messages),
                      'action_type': parsed.get('actionType'),
                      'request_number': parsed.get('requestNumber'),
                      'action_id': parsed.get('actionId'),
                      'request_id': parsed.get('requestId')}

    return action, {'status': 'received', 'http_status': 200,
                    'action_type': action.get('actionType'),
                    'request_number': action.get('requestNumber'),
                    'action_id': action.get('actionId'),
                    'request_id': action.get('requestId')}


def _capture_only():
    """Whether dispatch is suppressed. Default **on** until handlers land."""
    return current_app.config.get('XRAS_ACTIONS_CAPTURE_ONLY', True)


def _enabled_action_types():
    """Which action types may be dispatched — the triage lever, not a rollout switch.

    Read here rather than in ``sam.xras.dispatch`` because nothing under ``sam/``
    imports Flask. See that module's docstring for why this keys on action type and
    why an unknown token fails safe.
    """
    return parse_enabled_action_types(
        current_app.config.get('XRAS_ACTIONS_ENABLED'))


def _other_live_post(log_id, action_id):
    """``(id, status)`` of another post of this ``actionId`` that already applied or is
    still applying, or ``None``.

    Any other live post counts, whatever its id: a row gets its id at INSERT and becomes
    visible at COMMIT, so the lower-numbered of two concurrent posts can commit second and
    an "earlier only" rule would let both apply. In that race both posts refuse each other
    and the next push applies, since a ``duplicate`` row never blocks.
    """
    if action_id is None:
        return None
    in_flight = and_(XrasActionLog.status == 'received',
                     XrasActionLog.processed_time.is_(None),
                     XrasActionLog.received_time >= datetime.now() - _IN_FLIGHT_WINDOW)
    with Session(db.engine) as session:
        return (session.query(XrasActionLog.xras_action_log_id, XrasActionLog.status)
                .filter(XrasActionLog.action_id == action_id,
                        XrasActionLog.xras_action_log_id != log_id,
                        XrasActionLog.is_post,
                        or_(XrasActionLog.status == 'processed', in_flight))
                .order_by(XrasActionLog.xras_action_log_id)
                .first())


def _refuse_repeat(log_id, action_id, other):
    """Close a repeat post as ``duplicate`` and answer 422; nothing is applied.

    WARNING: Supplement and Adjustment are additive, so applying a repeat awards the
    increment again (UNVR0027, 2026-10-12: one action posted three times during a
    database stall, all three applied).
    """
    earlier_id, earlier_status = other
    if earlier_status == 'processed':
        message = (f'Action {action_id} was already applied by an earlier post '
                   f'(SAM #{earlier_id}). Nothing was changed by this request.')
    else:
        message = (f'An earlier post of action {action_id} (SAM #{earlier_id}) is still '
                   f'being applied. Nothing was changed by this request; check that '
                   f'post\'s result before posting again.')
    _finish(log_id, status='duplicate', http_status=422, error_messages=[message],
            outcome_reason=f'repeat of #{earlier_id} ({earlier_status})')
    current_app.logger.warning('XRAS action repeat refused: id=%s action_id=%s earlier=#%s (%s)',
                               log_id, action_id, earlier_id, earlier_status)
    return _errors([message], 422)


def _dispatch(log_id, action):
    """Run the dispatcher and close out the audit row. Returns the HTTP response.

    The four terminal states, and the reason each is what it is:

    - ``XrasActionRejected`` -> ``failed`` + **422** carrying the accumulated, ordered
      error list. Nothing was written: the handler contract is assemble -> check once ->
      execute, so a rejection happens before any transaction opens.
    - **any other exception** -> ``failed`` + **500**, with ``outcome_reason`` naming
      the exception class, then re-raised. Every exit from this function must leave a
      terminal status behind: the pre-dispatch row says ``received``, and so does the
      capture-only backlog, so a row left at ``received`` by a crash is invisible
      among rows that are merely waiting.
    - ``processed`` -> 200, with ``projcode_result`` recorded. This is the status that
      has never once existed in this table.
    - ``manual`` -> 200. Legacy's ``catch (BadRequestException)`` arm, except that
      legacy answers a bare 200 and leaves no trace that SAM quietly parked the action.
      The ``reason`` is logged because "nothing matched" and "the type is disabled"
      look identical in the table otherwise.

    ``projcode_result`` is recorded on **both** terminal arms. On the manual arm the
    dispatcher-level parks carry no projcode and correctly leave the column NULL; the
    one handler that parks by design (Transfer) does carry one, and a row that cannot
    say which project it is about defeats its own triage query.
    """
    try:
        result = dispatch_action(db.session, action,
                                 enabled=_enabled_action_types())
    except XrasActionRejected as exc:
        # The service is known even though it rejected — which service produced a
        # 422 is the first thing an operator wants when the same projcode fails
        # repeatedly.
        _finish(log_id, status='failed', error_messages=exc.messages,
                http_status=422, service=select_service(db.session, action))
        response = _errors(_refusal_reply(action, exc.messages), 422,
                           count=len(exc.messages))
        _release_after_refusal(response, action, exc.messages)
        return response
    except Exception as exc:
        # A handler that RAISED is not the capture backlog — but without this arm the
        # row keeps `status='received'` / `http_status=200` / `processed_time IS NULL`,
        # which is byte-identical to what CAPTURE_ONLY writes at :530. Triage week
        # queries exactly that status, so an exhausted projcode counter would read as
        # "captured, not yet dispatched". `XrasProjectCreationFailed` is deliberately
        # not an `XrasActionRejected` *because* "the route's error handling records
        # it" (sam/xras/handlers/new.py) — this is that recording.
        #
        # The whole close-out is best-effort and re-raises the ORIGINAL exception:
        # a diagnostic that throws its own error, masking the failure it was written
        # to explain, is worse than no diagnostic.
        try:
            # `db.session` may need a rollback before it can answer anything.
            # `management_transaction` rolls back on its way out, but `assemble()`
            # runs *before* that transaction opens, so this arm can be reached with
            # a session that is still poisoned.
            db.session.rollback()
            service = select_service(db.session, action)
        except Exception:                    # pragma: no cover - defensive
            service = None
        try:
            _finish(log_id, status='failed', http_status=500, service=service,
                    outcome_reason=f'handler raised: {type(exc).__name__}')
        except Exception:                    # pragma: no cover - defensive
            current_app.logger.exception(
                'XRAS audit close-out failed, row stays received: id=%s', log_id)
        current_app.logger.exception(
            'XRAS action raised: id=%s service=%s type=%s',
            log_id, service, action.get('actionType'))
        raise

    if result.warnings:
        # Non-fatal facts the action survived — an unlinkable grant, a fos
        # fallback, the defect-3 roster split. They land on the audit row below
        # (the artifact that survives into triage week); the log line keeps the
        # live-tail visibility.
        current_app.logger.warning(
            'XRAS action completed with %d warning(s): id=%s service=%s — %s',
            len(result.warnings), log_id, result.service,
            '; '.join(result.warnings))

    if result.status == 'processed':
        _finish(log_id, status='processed', projcode_result=result.projcode,
                service=result.service, warnings=result.warnings)
        current_app.logger.info(
            'XRAS action processed: id=%s service=%s projcode=%s',
            log_id, result.service, result.projcode)
        # `message` stays the legacy 'OK'; the projcode goes in `result`, which
        # ACCESS confirmed is SAM's purview (like the 422 `errors` member).
        response = xras_response({'projcode': result.projcode}, message='OK')
        _activate_after_reply(response, result, log_id)
        _rename_after_reply(response, action, result.projcode)
        return response

    # `service` and `outcome_reason` are the whole reason this arm is worth
    # distinguishing: four causes park an action and, without them, the rows are
    # byte-identical. `service` is NULL when nothing matched at all, which is itself
    # the answer to "why did this park".
    _finish(log_id, status='manual', projcode_result=result.projcode,
            service=result.service, outcome_reason=result.reason,
            warnings=result.warnings)
    current_app.logger.warning(
        'XRAS action parked for a human: id=%s service=%s projcode=%s reason=%s',
        log_id, result.service, result.projcode, result.reason)
    return xras_response(message=_MANUAL_MESSAGE)


def _refusal_reply(action, messages):
    """The blockers verbatim, a pointer per blocker kind, and (when tickets are
    armed, for a New or Renewal) a first line with the request's ticket state.
    Stored rows keep the bare list; nothing here makes an outbound call."""
    from sam.integration._config import config_bool
    from sam.queries import xras_request_tickets as tickets

    state = None
    request_id = _fit_int(action.get('requestId'))
    if (request_id is not None and action.get('actionType') in tickets.TICKET_ACTION_TYPES
            and config_bool('XRAS_REQUEST_TICKETS_ENABLED', False)):
        try:
            state = tickets.request_ticket_state(db.session, request_id,
                                                 floor=tickets.ticket_floor())
        except Exception:                               # noqa: BLE001
            current_app.logger.exception('XRAS 422: ticket state for requestId=%s failed',
                                         request_id)
    return tickets.reply_lines(messages, state=state)


@contextmanager
def _after_reply_context(app, actor):
    """An app context whose audit rows name *actor*: the request that knew it is gone."""
    with app.app_context():
        g.audit_actor = actor
        yield


def _activate_after_reply(response, result, log_id) -> None:
    """Activate the project a New just created, once the reply has gone
    (docs/plans/XRAS_POST_AUTOMATION.md § 3 B), then, behind ``XRAS_AUTO_NOTIFY``,
    send its award mail (phase C). Only ``add`` creates one: a New whose projcode
    exists dispatches as ``update``. A failure leaves the project inactive for the
    card's Activate, or the notice for the ``xras_notices`` task."""
    from sam.manage import xras_activation

    if result.service != 'add' or not result.projcode:
        return
    if not xras_activation.auto_activate_armed():
        return
    app = current_app._get_current_object()
    actor = f'xras:{get_auth_actor() or "api"}'[:_PROCESSED_BY_WIDTH]
    projcode = result.projcode

    def activate():
        try:
            with _after_reply_context(app, actor), Session(db.engine) as session:
                outcome = xras_activation.activate_posted_project(
                    session, projcode, by=actor, xras_action_log_id=log_id)
                app.logger.info('XRAS activate after reply: %s %s', projcode, outcome)
                if outcome == 'activated' and xras_activation.auto_notify_armed():
                    from webapp.utils.notify import get_notifier
                    sent = xras_activation.notify_activated_project(
                        session, projcode, get_notifier(), by=actor, xras_action_log_id=log_id,
                        site_url=app.config.get('PUBLIC_BASE_URL') or None)
                    app.logger.info('XRAS notify after activation: %s %s', projcode, sent)
                if outcome == 'activated':
                    _invite_after_activation(session, projcode, actor)
        except Exception:                               # noqa: BLE001
            app.logger.exception('XRAS activate/notify after reply failed: %s', projcode)

    response.call_on_close(activate)


def _release_after_refusal(response, action, messages) -> None:
    """A visitor's New refused for its SAM-minted PI was approved: hand the registration
    to NUSD (``requested_at`` releases it) and file its account ticket, once the reply has
    gone (docs/plans/implemented/XRAS_SUBMISSION_SPRINT2.md 3a). ``send_ticket`` files once per row.
    No ticket when one active SAM user already holds the address: reconcile fulfills the
    released row by that match and the merge follows."""
    from sam.manage.account_requests import refused_visitor_registration
    if action.get('actionType') != 'New':
        return
    row = refused_visitor_registration(db.session, _fit_int(action.get('requestId')), messages)
    if row is None:
        return
    app = current_app._get_current_object()
    actor = f'xras:{get_auth_actor() or "api"}'[:_PROCESSED_BY_WIDTH]
    row_id = row.account_request_id

    def release():
        from sam.core.account_requests import AccountRequest
        from sam.manage import management_transaction
        from sam.manage.account_requests import release_visitor_registration
        from webapp.register.handoff_mail import send_ticket
        try:
            with _after_reply_context(app, actor):
                held = db.session.get(AccountRequest, row_id)
                with management_transaction(db.session):
                    holder = release_visitor_registration(db.session, held)
                if holder:
                    app.logger.info('XRAS approval of a visitor New: request %s released; '
                                    '%s already holds the address, no ticket', row_id, holder)
                else:
                    result = send_ticket(held, requested_by=actor)
                    app.logger.info('XRAS approval of a visitor New: request %s released; '
                                    'ticket %s', row_id,
                                    getattr(result, 'status', 'not configured'))
        except Exception:                               # noqa: BLE001
            app.logger.exception('XRAS approval of a visitor New: request %s failed', row_id)

    response.call_on_close(release)


def _invite_after_activation(session, projcode, actor) -> None:
    """Invite the people the New named that XRAS could not hold; its failure is only logged."""
    from sam.projects.projects import Project
    from webapp.register.invite_mail import invite_activated_roster
    project = Project.get_by_projcode(session, projcode)
    if project is None:
        return
    try:
        rows = invite_activated_roster(session, project, by=actor)
        current_app.logger.info('XRAS roster invites after activation: %s %d', projcode,
                                len(rows))
    except Exception:                                   # noqa: BLE001
        current_app.logger.exception('XRAS roster invites after activation failed: %s',
                                     projcode)


def _rename_after_reply(response, action, projcode) -> None:
    """Rename the XRAS line to *projcode* once the reply has gone (docs/plans/implemented/XRAS_CLOSED_LOOP.md).

    XRAS waits on the reply and has timed out connecting, so the rename runs from
    ``call_on_close``; the ``xras_rename`` task covers a failure here. The outbound
    client stays behind ``sam.manage`` (``test_xras_incoming_boundary.py``).
    """
    from sam.manage import xras_remediation as remediation

    old_number = (action.get('requestNumber') or '').strip()
    request_id = _fit_int(action.get('requestId'))
    if not projcode or request_id is None or old_number in ('', projcode):
        return
    if not remediation.rename_armed():
        return
    app = current_app._get_current_object()
    operator = f'xras:{get_auth_actor() or "api"}'[:_PROCESSED_BY_WIDTH]

    def rename():
        started = time.monotonic()
        try:
            with _after_reply_context(app, operator):
                outcome = remediation.rename_request(
                    lambda: Session(db.engine), request_id=request_id,
                    old_number=old_number, new_number=projcode, operator=operator)
            app.logger.info('XRAS rename after reply: %s -> %s requestId=%s status=%s '
                            'event=%s %dms%s', old_number, projcode, request_id,
                            outcome.status, outcome.event_id,
                            (time.monotonic() - started) * 1000,
                            f' ({outcome.error})' if outcome.error else '')
        except Exception:                               # noqa: BLE001
            app.logger.exception('XRAS rename after reply failed: %s -> %s requestId=%s',
                                 old_number, projcode, request_id)

    response.call_on_close(rename)


@bp.route('/actions', methods=['POST'])
@bp.route('/actions/<int:action_id>/<int:request_id>/<action_type>', methods=['POST'])
@csrf.exempt
@xras_api_required()
def post_action(action_id=None, request_id=None, action_type=None):
    """Ingest one XRAS action.

    Two URL forms are mapped on purpose. All 175 real production posts go to the bare
    ``/v1/actions``, the only form legacy maps — but the ACCESS/XRAS specification
    documents ``/v1/actions/<actionId>/<requestId>/<actionType>``. If the broker is
    ever corrected to match its own published spec, every post would 404. The path
    segments are ignored in favor of the body, which is authoritative and which the
    bare form has always relied on.

    ``@csrf.exempt`` is required: ``CSRFProtect`` covers every POST, and a token-auth
    caller has no cookie to carry a token. ``webapp/api/v1/status.py`` is the
    precedent.

    ``xras_api_required`` rather than ``api_key_required`` — the latter's challenge
    emits a ``WWW-Authenticate`` header and an ``{'error': ...}`` body, neither of
    which is byte-compatible with legacy's 41-byte 401.
    """
    # request.get_data() rather than request.get_json(): the raw bytes are what the
    # audit row must store, verbatim, before anything interprets them.
    raw_payload = request.get_data(as_text=True)

    if len(raw_payload.encode('utf-8')) > _TEXT_WIDTH - _TRUNCATION_MARGIN:
        # A body we cannot store is a body we cannot audit or replay. Applying it
        # anyway would write allocations against a record that does not survive, so
        # this refuses and says why — in the 422 list, which is where an XRAS admin
        # reads it. The row is still written, with the payload truncated and marked.
        #
        # 422 rather than 413: the response envelope is a wire contract and the error
        # list is the part XRAS's panel renders. A status code their panel does not
        # expect would be an unreadable rejection.
        #
        # Cannot bite normal traffic — the largest payload ever observed is 4,819
        # bytes, roughly 13x under the limit.
        message = (
            f'Payload is {len(raw_payload.encode("utf-8")):,} bytes, which exceeds '
            f'the {_TEXT_WIDTH:,}-byte limit SAM can record. The action was not '
            f'applied. Please split the request or contact CISL.')
        _record(status='failed', raw_payload=raw_payload, http_status=422,
                error_messages=[message])
        return _errors([message], 422)

    # Legacy 500s on a malformed body (an unconfigured ObjectMapper inside a
    # RuntimeException). That is the client's error, so 400 — and it still gets a
    # row, with action_type NULL because we genuinely do not know it.
    action, audit = _parse_action(raw_payload)
    if action is None:
        _record(raw_payload=raw_payload, **audit)
        return _errors(audit['error_messages'], audit['http_status'])

    # The row lands here — before dispatch, so a handler that explodes leaves a
    # replayable record behind. http_status is 200 unless dispatch changes it.
    log_id = _record(raw_payload=raw_payload, **audit)

    if _capture_only():
        # Recorded and deliberately not acted on. The row stays 'received', which is
        # precisely true and is distinguishable from 'manual' ("a human must do this"):
        # querying status='received' gives operators the capture backlog.
        current_app.logger.info(
            'XRAS action captured (no dispatch): id=%s type=%s request=%s',
            log_id, action.get('actionType'), action.get('requestNumber'))
        return xras_response(message='OK')

    action_id = _fit_int(audit.get('action_id'))
    other = _other_live_post(log_id, action_id)
    if other is not None:
        return _refuse_repeat(log_id, action_id, other)

    return _dispatch(log_id, action)
