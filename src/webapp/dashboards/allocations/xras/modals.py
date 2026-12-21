"""XRAS read-only detail modals: request, user, and opportunity.

The ``@bp.route`` detail-modal bodies (request, user, opportunity, award audit) plus their context builders. The
request-detail modal is the hub the write editors (``remediation``) hang off —
its ``render_detail`` re-renders the modal in place after a write — so those
editors import it from here. This module imports only from ``_shared`` (never
from ``remediation``), which is what keeps the modals<->remediation graph
acyclic. Moved verbatim out of ``xras_remediation_routes.py``.
"""

from typing import Optional

from flask import Response, current_app, render_template, request, url_for
from flask_login import current_user, login_required

from sam.core.users import User
from sam.integration.xras_api.vocabulary import PI_ROLE_TYPE_ID, document_type_label
from sam.integration.xras_api import (
    XrasApiNotConfigured,
    XrasSourceUnavailable,
    fos_name_map,
    get_opportunity,
    xras_admin_context_available,
    xras_api_configured,
    xras_write_configured,
)
from sam.queries.xras_award_audit import (
    NoResourceCatalog, audit_awards, award_resource_keys, fetch_award_lines,
)
from sam.queries.xras_accounts import is_placeholder, iter_roster_entries, live_actions
from sam.integration.xras import lookup_request_notes, lookup_request_override
from sam.queries.xras_requests import (
    actions_from_payload,
    documents_from_action,
    in_flight_action,
    newer_than_in_flight,
    person_roles_from_payload,
    request_family,
    request_index_entry,
    row_blockers,
    with_landed_pushes,
)
from sam.schemas.forms.xras_remediation import XRAS_ACTION_TYPES
from sam.dates import parse_wire_date
from sam.text import strip_or_none
from sam.xras.wire import resource_label
from webapp.extensions import db
from webapp.utils.downloads import document_response
from webapp.utils.htmx import read_flag
from webapp.utils.rbac import Permission, has_permission, require_permission

from .. import bp
from ._shared import (
    _back_to_detail, _dialog_message, _entry, _impersonation, _live_family,
    _not_found, _primary_line, _read_client, _render_xras_modal, _role_options,
)


# ---------------------------------------------------------------------------
# read-only request detail (Part A) — the surface future editors hang off
# ---------------------------------------------------------------------------

_DETAIL_FORM = 'dashboards/allocations/partials/xras_request_detail.html'


#: The XRAS "stage" model, in the order the modal shows it: what was asked for,
#: what the panel recommended, what was awarded. Every ``resources[]`` entry in
#: a ``reports/request_numbers`` payload carries one of these as its ``type``,
#: and a resource appears once per stage — so grouping by stage is what makes
#: requested-vs-awarded legible at a glance.
_RESOURCE_STAGES = ('Requested', 'Recommended', 'Approved')


def _detail_actions(payload):
    """Per-action view model for the detail modal: a resource × stage matrix.

    Resources are **pivoted** — one row per resource, one column per stage that
    appears — so a resource present at several stages (the common case:
    Requested + Approved) is a single row with a cell per stage, rather than the
    same name repeated down three stacked stage lists. ``stages_present`` is the
    ordered subset of stages actually seen (Requested / Recommended / Approved,
    then a trailing ``Other`` for any unrecognised ``type``), so the template
    renders only the columns that exist. ``units`` is carried once per row (the
    same resource keeps its units across stages), which is what lets the stage
    columns hold a bare number.

    Built in Python because the pivot needs first-seen row order and a fixed
    column order together, which Jinja's ``groupby`` cannot express.
    """
    actions = []
    for action in live_actions(payload):
        column_order = list(_RESOURCE_STAGES) + ['Other']
        present = {stage: False for stage in column_order}
        rows_by_key, row_order = {}, []
        for res in action.get('resources') or ():
            if not isinstance(res, dict):
                continue
            raw = res.get('type')
            stage = raw if raw in _RESOURCE_STAGES else 'Other'
            rid = res.get('resourceId')
            name = resource_label(res, rid)
            # Key on the resource-type id (unique per resource); fall back to
            # the name only when a payload omits the id.
            key = rid if rid is not None else name
            row = rows_by_key.get(key)
            if row is None:
                row = {'resource_id': rid, 'name': name,
                       'units': res.get('resourceUnits') or '', 'cells': {}}
                rows_by_key[key] = row
                row_order.append(key)
            if not row['units']:
                row['units'] = res.get('resourceUnits') or ''
            row['cells'][stage] = {'amount': res.get('amount'),
                                   'comments': res.get('comments')}
            present[stage] = True
        stages_present = [s for s in column_order if present[s]]
        resource_rows = [rows_by_key[k] for k in row_order]
        for row in resource_rows:
            # Comments are rare and per (resource × stage); collect the
            # non-empty ones so the template can surface them under the row.
            row['comments'] = [(s, row['cells'][s]['comments'])
                               for s in column_order
                               if row['cells'].get(s)
                               and row['cells'][s].get('comments')]
        actions.append({
            'action_id': action.get('actionId'),
            'action_type': action.get('actionType'),
            'action_status': action.get('actionStatus'),
            'user_comments': action.get('userComments'),
            'admin_comments': action.get('adminComments'),
            'stages_present': stages_present,
            'resource_rows': resource_rows,
            # Dates arrive as raw ISO strings; parse to date objects here (the
            # same parser the entry builder uses) so the template can fmt_date
            # them — fmt_date raises on a str. `allocation_date_id` is carried
            # through so the edit/remove editors can target one range.
            'dates': [{'allocation_date_id': d.get('allocationDateId'),
                       'begin': parse_wire_date(d.get('beginDate')),
                       'end': parse_wire_date(d.get('endDate')),
                       # Wire key is allocationDateType (resources[] use `type`).
                       'type': d.get('allocationDateType')}
                      for d in (action.get('allocationDates') or ())
                      if isinstance(d, dict)],
            'documents': _detail_documents(action),
        })
    return actions


def _label_document(doc):
    """One document, labeled for display; ``previewable`` is a ``.pdf`` filename."""
    filename = doc['filename'] or ''
    return {**doc, 'type': document_type_label(doc['document_type']),
            'name': doc['title'] or filename or 'document',
            'previewable': filename.lower().endswith('.pdf')}


def _detail_documents(action):
    """An action's documents, labeled for display."""
    return [_label_document(doc) for doc in documents_from_action(action)]


def _detail_grants(payload):
    """Grants with their raw ISO dates parsed for ``fmt_date``."""
    grants = []
    for g in payload.get('grants') or ():
        if not isinstance(g, dict):
            continue
        grants.append({**g,
                       'begin': parse_wire_date(g.get('beginDate')),
                       'end': parse_wire_date(g.get('endDate'))})
    return grants


def _actual_log_outcomes(action_ids):
    """Latest ``xras_action_log`` outcome per action_id, for the calibration view.

    Read straight from ``db.session`` (committed rows), keyed by ``action_id``:
    the modal shows the prediction beside what actually happened when XRAS pushed.
    """
    from sam.integration.xras import latest_action_logs
    return {action_id: {'status': row.status,
                        'http_status': row.http_status,
                        'error_messages': row.error_messages,
                        'received_time': row.received_time,
                        'raw_payload': row.raw_payload}
            for action_id, row in latest_action_logs(db.session, action_ids).items()}


def _detail_context(request_number, *, flash=None, flash_error=None):
    """Everything the detail modal renders, or ``None`` if the request is gone.

    Shared by the read-only GET and by every editor's success re-render, so the
    modal looks identical however it was reached. Raises
    :class:`XrasSourceUnavailable` on an outage — the caller degrades.
    """
    # The whole family in one fetch. A projcode can have several request lines
    # (a New plus Renewals, each its own requestId); the modal anchors on the
    # PRIMARY line (the one holding the globally most-recent action) so header,
    # roster and every write target the current request deterministically —
    # never lines[0], which is XRAS's arbitrary order.
    lines = _live_family(request_number)
    if not lines:
        return None
    payload = _primary_line(lines)
    family = request_family(lines)

    entry = _landed_entry(request_number)
    # The preflight verdicts live in the sweep snapshot (keyed by actionId); the
    # modal reads a live payload, so carry them across rather than re-running the
    # never-writes preflight per modal open.
    preflights = {a['action_id']: a['preflight']
                  for a in (entry or {}).get('actions', ())
                  if a.get('preflight')}
    # Reproduces the exact `row` shape the roster editor expects (roster + PI),
    # from the primary line. `pending_push` only feeds the card's SAM badge,
    # which the include does not render — default it safely.
    row = request_index_entry(
        payload, pending_push=bool((entry or {}).get('pending_push', True)),
        preflights=preflights)
    _stamp_roster_targets(payload, row['roster'])

    # One action list spanning EVERY request line, chronological by action_id.
    # Only the single globally-most-recent action is editable/withdrawable; the
    # rest are applied history. `offers` (status-derived withdraw/resubmit) comes
    # from the line-scoped entry builder; the modal re-gates it on `is_latest`.
    offers = {a['action_id']: a
              for line in lines for a in actions_from_payload(line)}
    detail_actions = []
    for line in lines:
        for action in _detail_actions(line):
            o = offers.get(action['action_id'], {})
            action['request_id'] = line.get('requestId')
            action['request_type'] = strip_or_none(line.get('requestType'))
            action['entry_date'] = o.get('entry_date')
            action['submit_date'] = o.get('submit_date')
            action['can_withdraw'] = bool(o.get('can_withdraw'))
            action['can_resubmit'] = bool(o.get('can_resubmit'))
            detail_actions.append(action)
    detail_actions.sort(key=lambda a: a['action_id'])
    latest_id = detail_actions[-1]['action_id'] if detail_actions else None
    for action in detail_actions:
        action['is_latest'] = action['action_id'] == latest_id
        # Only the most-recent action may be edited; older ones are history.
        action['can_withdraw'] = action['can_withdraw'] and action['is_latest']
        action['can_resubmit'] = action['can_resubmit'] and action['is_latest']

    actuals = _actual_log_outcomes(a['action_id'] for a in detail_actions)
    for action in detail_actions:
        action['preflight'] = preflights.get(action['action_id'])
        # The real push outcome, if this action has since been posted — the
        # calibration comparison the request modal renders against the prediction.
        action['actual'] = actuals.get(action['action_id'])
    xa_user, is_pi, placeholder = _impersonation(entry, live=payload)
    # Every action's documents in one list: they sit on the original New, which
    # is collapsed once any later action exists.
    documents = [{**doc, 'action_id': action['action_id'],
                  'action_type': action['action_type'],
                  'request_id': action['request_id'],
                  'date': action['entry_date'] or action['submit_date']}
                 for action in detail_actions for doc in action['documents']]

    request_id = (row or {}).get('request_id')
    return {
        'request_number': request_number,
        'payload': payload,
        'row': row,
        # Per-request operator overrides — same shared controls as the readiness
        # modal (row_blockers counts a PI SAM holds but cannot affiliate as mnemonic,
        # and a PI SAM does not hold as person, which no mnemonic override fixes).
        'request_id': request_id,
        'blockers': row_blockers(row) if row else set(),
        'overrides': {kind: lookup_request_override(db.session, request_number, kind)
                      for kind in ('mnemonic', 'ignore_contract')},
        'can_edit_overrides': has_permission(current_user, Permission.ADMIN_XRAS),
        'recommender_notes': lookup_request_notes(db.session, request_number),
        # The whole project lifecycle (all request lines + counts), for the
        # danger-zone delete confirm and any family-level display.
        'family': family,
        'detail_actions': detail_actions,
        # The header's action, by the card's rule: a still-Submitted action outranks a newer applied one.
        'headline_action': in_flight_action(detail_actions),
        'newer_action': newer_than_in_flight(detail_actions),
        'documents': documents,
        'grants': _detail_grants(payload),
        'xa_user': xa_user,
        'xa_user_is_pi': is_pi,
        'xa_user_is_placeholder': placeholder,
        'write_enabled': xras_write_configured(),
        # Resolve the request's id-only fos[] to names. A reports payload spells
        # fos as {fosTypeId, fosNum} with no name, so without this the modal
        # renders "FoS 30". Best-effort (empty on outage) — a FoS name is a
        # nicety, never worth failing the request view for. Cached a day.
        'fos_names': fos_name_map(),
        'configured': xras_api_configured(),
        # Approved/Recommended editors render disabled until the elevated XRAS
        # key lands (Phase 0.5); this is the flip-point flag.
        'admin_context_available': xras_admin_context_available(),
        # The destructive lifecycle buttons render only for ADMIN_XRAS holders
        # (Part C) — effectively SYSTEM_ADMIN. A MANAGE_XRAS operator never sees
        # them, and the routes 403 anyway.
        'is_xras_admin': has_permission(current_user, Permission.ADMIN_XRAS),
        'action_types': list(XRAS_ACTION_TYPES),
        # The roster editor is inline in the modal now (no separate Roles form):
        # `row.roster` already carries `role_id` (roster_from_payload), and these
        # two feed the add-role control below it.
        'role_options': _role_options(),
        'role_add_url': url_for('allocations_dashboard.xras_role_add',
                                request_number=request_number),
        'pi_role_type_id': PI_ROLE_TYPE_ID,
        'flash': flash,
        'flash_error': flash_error,
    }


@bp.route('/xras_request_detail/<path:request_number>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_request_detail(request_number: str):
    """Modal body: the full detail of one request, read-only plus the editors.

    Renders resources grouped by XRAS stage (Requested / Recommended /
    Approved) so requested-vs-awarded is visible, the rich request sections
    (abstract, FoS, grants, documents), and — via the shared
    ``_xras_remediation_actions`` include — the roster and write buttons. This
    modal is the single opener the Remediations card's Request cell links to
    (the old per-request expansion was folded into it). The Requested-stage
    rows carry the amount/date editors (Part B); the Approved editors render
    fail-visible until the elevated key lands.

    Degrades with a **200** on an XRAS outage, like every modal GET here: htmx
    will not swap a 4xx into an already-open modal.
    """
    return _render_xras_modal(
        build=lambda: _detail_context(request_number),
        template=_DETAIL_FORM, noun='request',
        not_found=lambda: _not_found('Request'),
        log_label='xras request detail')


_AUDIT_TITLE = 'Award check unavailable'


@bp.route('/xras_award_audit/<path:request_number>')
@login_required
@require_permission(Permission.MANAGE_XRAS)  # as the dialog; VIEW_XRAS_AWARD_AUDIT gates the JSON API
def xras_award_audit_fragment(request_number: str):
    """Dialog body: XRAS awarded vs SAM allocated for one request, read live on click."""
    from sam.integration.xras_api.cache import cached_resources

    log = current_app.logger
    try:
        client = _read_client()
        lines, complete = fetch_award_lines(client, projcode=request_number,
                                            include_expired=True)
        keys = award_resource_keys(cached_resources(client.get_resources))
    except XrasApiNotConfigured:
        log.warning('award audit %r: XRAS API not configured', request_number)
        return _dialog_message('The XRAS API is not configured on this server, so the '
                               'award cannot be checked.', title=_AUDIT_TITLE)
    except NoResourceCatalog as exc:
        log.warning('award audit %r: %s', request_number, exc)
        return _dialog_message('XRAS returned no resource catalog, so its awards cannot be '
                               'matched to SAM resources.', title=_AUDIT_TITLE)
    except XrasSourceUnavailable as exc:
        log.warning('award audit %r: XRAS not answering: %s', request_number, exc)
        return _dialog_message('XRAS is not answering, so the award cannot be checked '
                               'right now.', title=_AUDIT_TITLE)
    if not lines:
        return _not_found('Request')
    try:
        audit = audit_awards(db.session, lines, keys, include_expired=True, complete=complete)
    except Exception:
        log.exception('award audit %r failed', request_number)
        return _dialog_message('The award check failed. The error is in the server log.',
                               title=_AUDIT_TITLE, variant='danger')
    awards = [r for r in audit.rows if r.xras_resource]
    # A truncated read cannot say a SAM allocation lacks an award, so sam_only rows are withheld.
    shown = [r for r in audit.rows if audit.complete or 'sam_only' not in r.issues]
    return render_template('dashboards/allocations/partials/xras_award_audit.html',
                           audit=audit, request_number=request_number, awards=awards,
                           rows=audit.mismatches,
                           sam_only=[r for r in shown if 'sam_only' in r.issues],
                           notes=[r for r in shown if not r.mismatched and any(
                               k in r.issues for k in ('sam_only', 'project_inactive',
                                                       'renamed_pending'))],
                           approximate=[r for r in audit.rows if 'approximate' in r.issues],
                           back_url=_back_to_detail(request_number))


def _find_document(lines, action_id, document_id):
    """``(line, document)`` for a document on a live line's action, else ``(None, None)``."""
    for line in lines or ():
        if not isinstance(line, dict) or line.get('isDeleted'):
            continue
        for action in line.get('actions') or ():
            if isinstance(action, dict) and action.get('actionId') == action_id:
                for doc in documents_from_action(action):
                    if doc['document_id'] == document_id:
                        return line, doc
    return None, None


def _plain(message, status):
    return Response(message, status=status, mimetype='text/plain')


@bp.route('/xras_document/<path:request_number>/<int:action_id>/<int:document_id>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_document(request_number: str, action_id: int, document_id: int):
    """A request document, proxied from XRAS as that request line's PI. Nothing is stored.

    Inline by default (the browser's PDF viewer); ``?download=1`` saves it.
    The type is decided from the bytes, never from XRAS's header
    (``document_response``).
    """
    from webapp.utils.xras import admin_client

    try:
        line, doc = _find_document(_live_family(request_number), action_id, document_id)
        if doc is None:
            return _plain('No such document on this request.', 404)
        xa_user, _, _ = _impersonation(None, live=line)
        client = admin_client()
        fetched = client.get_document(line.get('requestId'), action_id, document_id,
                                      xa_user=xa_user)
    except XrasSourceUnavailable as exc:
        current_app.logger.warning('xras document %s/%s/%s: %s',
                                   request_number, action_id, document_id, exc)
        return _plain('XRAS is not answering, or would not release this document.', 502)
    if fetched is None:
        return _plain('XRAS no longer has this document.', 404)

    body, _ = fetched
    current_app.logger.info('xras document: %s fetched %s action %s document %s',
                            current_user.username, request_number, action_id, document_id)
    return document_response(body, doc['filename'] or f'document-{document_id}.pdf',
                             download=read_flag(request.args, 'download'))


_DOCUMENT_PREVIEW_FORM = 'dashboards/allocations/partials/xras_document_preview.html'


def _document_preview_context(request_number, action_id, document_id):
    """The preview's context, or ``None`` when the document is not on a live line."""
    _, doc = _find_document(_live_family(request_number), action_id, document_id)
    if doc is None:
        return None
    return {'request_number': request_number,
            'doc': _label_document(doc),
            'doc_url': url_for('allocations_dashboard.xras_document',
                               request_number=request_number, action_id=action_id,
                               document_id=document_id),
            'back_url': _back_to_detail(request_number)}


@bp.route('/xras_document_preview/<path:request_number>/<int:action_id>/<int:document_id>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_document_preview(request_number: str, action_id: int, document_id: int):
    """Modal body: one request document in a frame, read through :func:`xras_document`."""
    return _render_xras_modal(
        build=lambda: _document_preview_context(request_number, action_id, document_id),
        template=_DOCUMENT_PREVIEW_FORM, noun='document',
        not_found=lambda: _not_found('Document', 'XRAS has no such document on this request.'),
        log_label='xras document preview')


def render_detail(request_number, *, flash=None, flash_error=None, changed=True):
    """Re-render the detail modal in place after a write, with a flash.

    The write is already done, verified and recorded by the time this runs, so
    an outage here only costs the operator a fresh view — the change stands.
    *changed* False (a refusal) skips the card reloads behind the dialog.
    """
    try:
        context = _detail_context(request_number, flash=flash,
                                  flash_error=flash_error)
    except XrasSourceUnavailable:
        context = None
    if context is None:
        note = flash or flash_error or 'Done.'
        return _dialog_message(f'{note} The card may lag until the next hourly sweep.',
                               variant='danger' if flash_error else 'success')
    response = current_app.make_response(render_template(_DETAIL_FORM, **context))
    if changed:
        response.headers['HX-Trigger'] = 'refreshXrasTab'
    return response


# ---------------------------------------------------------------------------
# focused push-readiness modal — the verdict badge's own evidence view
# ---------------------------------------------------------------------------

READINESS_FORM = 'dashboards/allocations/partials/xras_readiness_modal.html'


def _landed_entry(request_number):
    """The swept entry with its owed pushes' log rows stamped on, as the card shows it."""
    entry = _entry(request_number)
    return with_landed_pushes(db.session, [entry])[0] if entry else None


def readiness_context(request_number):
    """The focused readiness modal's context, or ``None`` if the sweep holds no
    such entry. Snapshot-only — the verdicts are already swept, so no live XRAS
    read; a committed-rows lookup adds the calibration outcome where one exists."""
    entry = _landed_entry(request_number)
    if entry is None:
        return None
    actions = [a for a in (entry.get('actions') or []) if a.get('preflight')]
    actuals = _actual_log_outcomes(a.get('action_id') for a in actions)
    for action in actions:
        action['actual'] = actuals.get(action.get('action_id'))
    request_id = entry.get('request_id')
    blockers = row_blockers(entry)
    overrides = {kind: lookup_request_override(db.session, request_number, kind)
                 for kind in ('mnemonic', 'ignore_contract')}
    return {'request_number': request_number, 'request_id': request_id,
            'actions': actions, 'rollup': entry.get('preflight_rollup'),
            'blockers': blockers, 'overrides': overrides,
            'can_edit_overrides': has_permission(current_user, Permission.ADMIN_XRAS),
            'write_enabled': xras_write_configured()}


@bp.route('/xras_readiness_detail/<path:request_number>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_readiness_detail(request_number: str):
    """Modal body: the push-readiness evidence behind a request's verdict badge.

    Snapshot-only, so unlike the sibling detail modals it never needs a live XRAS
    read — it degrades to not-found only when the sweep has no such entry.
    """
    context = readiness_context(request_number)
    if context is None:
        return _not_found('Request')
    return render_template(READINESS_FORM, **context)


# ---------------------------------------------------------------------------
# read-only XRAS user detail — the analogue of the request detail modal
# ---------------------------------------------------------------------------

_USER_DETAIL_FORM = 'dashboards/allocations/partials/xras_user_detail.html'


def _merge_target_for(person) -> Optional[dict]:
    """``{'username', 'active'}`` of the SAM account holding *person*'s email, or None."""
    from sam.queries.xras_accounts import sam_merge_targets
    email = ((person or {}).get('email') or '').strip().lower()
    if not email:
        return None
    target = sam_merge_targets(db.session, [email]).get(email)
    if not target or not target.get('username'):
        return None
    return {'username': target['username'], 'active': target['active']}


def _stamp_roster_targets(payload, roster) -> None:
    """Stamp ``merge_target`` onto each placeholder roster row from the payload's emails."""
    from sam.queries.xras_accounts import sam_merge_targets
    emails = {}
    for person, _roles in iter_roster_entries(payload):
        username = (person.get('username') or '').strip()
        email = (person.get('email') or '').strip().lower()
        if username and email:
            emails[username.casefold()] = email
    targets = sam_merge_targets(db.session, emails.values())
    for member in roster:
        target = None
        if member.get('placeholder'):
            target = targets.get(emails.get((member.get('username') or '').casefold(), ''))
        member['merge_target'] = (
            {'username': target['username'], 'active': target['active']}
            if target and target.get('username') else None)


def _user_context(username, *, back_request_number=None):
    """Everything the XRAS User modal renders, or ``None`` if XRAS has no such
    person. Raises :class:`XrasSourceUnavailable` on an outage — caller degrades.

    Read-only apart from the reused merge: the only person-level write our key
    holds is the identity merge, offered for a placeholder that is either
    misidentified (reconciled yet still a placeholder) or unidentified with
    an active SAM account holding its email -- every active SAM user resolves
    in XRAS, so that account is a merge target already. ``merge_target``
    carries the matched username only; the email stays on ``person``.
    """
    person = _read_client().get_person(username)
    if person is None:
        return None

    # A merged-away or unknown placeholder 404s here just as get_person does;
    # person_roles_from_payload tolerates the resulting None.
    role_groups = person_roles_from_payload(
        _read_client().get_person_roles(username) or {})

    sam_user = User.get_by_username(db.session, username)
    placeholder = is_placeholder(username)
    is_reconciled = person.get('isReconciled')
    merge_target = _merge_target_for(person) if placeholder else None

    back_url = _back_to_detail(back_request_number)

    return {
        'username': username,
        'person': person,
        'role_groups': role_groups,
        # SAM cross-reference, informational only: the SAM user modal lives
        # inside its own #userDetailsModal, and opening it from within this
        # already-open #xrasModal would stack two Bootstrap modals — an
        # idiom this page does not use. The Accounts-Needed card keeps the SAM
        # user opener in its non-modal home.
        'in_sam': sam_user is not None,
        'sam_active': bool(sam_user is not None and sam_user.is_active),
        'placeholder': placeholder,
        'is_reconciled': is_reconciled,
        'stuck_placeholder': bool(placeholder and is_reconciled),
        'merge_target': merge_target,
        'mergeable': bool(placeholder and (is_reconciled or
                                           (merge_target and merge_target['active']))),
        'merge_url': url_for('allocations_dashboard.xras_merge_form',
                             username=username),
        'back_url': back_url,
        'back_request_number': back_request_number,
        'write_enabled': xras_write_configured(),
        'configured': xras_api_configured(),
    }


@bp.route('/xras_user_detail/<path:username>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_user_detail(username: str):
    """Modal body: the XRAS-side person behind a username.

    The analogue of ``xras_request_detail`` — reached from any roster username
    (a plain ``hx-get`` into the open modal body, no ``data-bs-toggle``) and
    from the Accounts-Needed card's XRAS-identity column (``data-bs-toggle``
    from the closed modal). Person detail is PII, so ``MANAGE_XRAS`` gates it,
    matching the sibling cards. Degrades with a **200** on an outage.
    """
    back = request.args.get('request_number') or None
    return _render_xras_modal(
        build=lambda: _user_context(username, back_request_number=back),
        template=_USER_DETAIL_FORM, noun='user',
        not_found=lambda: _not_found(
            'XRAS user', f'XRAS has no account named "{username}". A placeholder is '
            'often gone because it was merged into a real identity; the card will '
            'catch up on the next sweep.'),
        log_label='xras user detail')


# ---------------------------------------------------------------------------
# read-only opportunity detail — the "what is this allocation call" modal
# ---------------------------------------------------------------------------

_OPPORTUNITY_DETAIL_FORM = \
    'dashboards/allocations/partials/xras_opportunity_detail.html'


def _opportunity_context(opportunity_id, *, back_request_number=None):
    """The opportunity modal's context, or ``None`` if XRAS has no such id.

    Read-only — an opportunity is an allocation call SAM never writes. Raises
    :class:`XrasSourceUnavailable` on an outage; the caller degrades.
    """
    opportunity = get_opportunity(opportunity_id)
    if opportunity is None:
        return None
    back_url = _back_to_detail(back_request_number)
    return {
        'opportunity_id': opportunity_id,
        'opportunity': opportunity,
        # Parsed here (like grants/dates) — the wire carries a raw ISO string
        # and the template's fmt_date raises on a str.
        'announcement_date': parse_wire_date(opportunity.get('announcementDate')),
        'back_url': back_url,
        'back_request_number': back_request_number,
        'configured': xras_api_configured(),
    }


@bp.route('/xras_opportunity_detail/<int:opportunity_id>')
@login_required
@require_permission(Permission.MANAGE_XRAS)
def xras_opportunity_detail(opportunity_id: int):
    """Modal body: the allocation opportunity behind a request's header.

    Reached from the Remediations group header (``data-bs-toggle`` from the
    closed modal) and the request detail header (a plain ``hx-get`` into the
    open body, carrying ``request_number`` for a Back link). Read-only, so no
    write lever — but it still degrades with a **200** on an outage, like every
    modal GET here.
    """
    back = request.args.get('request_number') or None
    return _render_xras_modal(
        build=lambda: _opportunity_context(opportunity_id,
                                           back_request_number=back),
        template=_OPPORTUNITY_DETAIL_FORM, noun='opportunity',
        not_found=lambda: _not_found(
            'Opportunity', f'XRAS has no opportunity #{opportunity_id}.'),
        log_label='xras opportunity detail')

