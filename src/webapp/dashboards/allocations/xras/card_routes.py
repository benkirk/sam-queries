"""XRAS action-log page and its worklist card fragments.

The read surface of the Allocations -> XRAS tab: the ``/xras`` page shell plus
the HTMX fragment routes it loads (action log, activity/pending, the
Pending Users worklist, the shared window control, and the dialog's award check). Moved out of
``blueprint.py``; the constants and filter/facet helpers live in ``_shared``.
"""

import logging
from datetime import datetime, timedelta

from flask import render_template, request, url_for
from flask_login import current_user, login_required

from sam.dates import start_of_today
from webapp.extensions import db
from webapp.utils.project_permissions import can_edit_project_governance
from webapp.utils.rbac import (
    Permission, has_permission, has_permission_any_facility, require_permission,
)
from sam.queries.xras_actions import (
    XRAS_ACTION_SORT_COLUMNS,
    XRAS_ACTION_STATUSES,
    XRAS_REQUEST_TOKEN_EXAMPLE,
    count_recent_xras_actions,
    get_projects_by_ids,
    get_recent_xras_actions,
    summarize_xras_actions,
)
from sam.queries.xras_activation import (
    NOTICE_GRACE_DAYS,
    needs_attention,
    notices_floor,
    notify_only_project_ids,
    get_xras_activity,
    get_xras_pending_recipients,
)
from sam.integration.xras_api import XrasApiNotConfigured, XrasSourceUnavailable
from sam.queries.xras_award_audit import (
    NoResourceCatalog, audit_awards, award_resource_keys, fetch_award_lines,
)
from sam.queries.xras_accounts import (
    assemble_worklist,
    load_pending_worklist_rows,
    load_request_index,
    worklist_counts,
)

from .. import bp
from ..blueprint import window_control_context
from ._shared import (
    _activity_in_window,
    scope_rows,
    ACCOUNT_FACETS, ACTIVITY_FACETS, REMEDIATION_FACETS,
    _ACCOUNTS_ENRICH_BUDGET, _ACCOUNTS_FORM_ID, _ACCOUNTS_TARGET,
    _ACTIVITY_WINDOW_PILLS, _XRAS_ACTIVITY_FORM_ID,
    _XRAS_ACTIVITY_TARGET, _XRAS_FORM_ID, _XRAS_FRAGMENT_TARGET,
    _parse_activity_window, _parse_xras_filters,
    _back_to_detail, _dialog_message, _not_found, _read_client,
)
from webapp.utils.faceted_log import build_facet_strip
from webapp.utils.htmx import read_flag, read_sort, read_tab, sort_rows

logger = logging.getLogger(__name__)


#: Pending Users' sortable non-facet columns -> row key. Needs / Role / Source /
#: Request / Identity are the chips' job.
def _person_sort_key(row):
    person = row.get('person') or {}
    name = ((person.get('firstName') or '') + ' '
            + (person.get('lastName') or '')).strip()
    return (name or row.get('username') or '').casefold()


#: Sortable non-facet columns of the activation card; Action and State are chips.
_ACTIVITY_SORT = {
    'project': lambda r: (r.get('projcode') or '').casefold(),
    'received': lambda r: r.get('received_time'),
}

_ACCOUNTS_SORT = {
    'username': lambda r: (r.get('username') or '').casefold(),
    'person': _person_sort_key,
    'waiting': lambda r: r.get('waiting_days'),
}


# XRAS action log -- the operator surface for POST /api/xras/v1/actions.
#
# Two permissions: VIEW_XRAS covers the page, table, filters and error lists
# (swept into ALL_VIEW by name); MANAGE_XRAS covers the raw-payload panel and
# the replay button, the payload being the request body verbatim with
# participant names, emails, phones and grant-officer contacts.
#
# Plain require_permission(), NOT require_permission_any_facility(): an XRAS
# action is not facility-scopable -- it arrives before we know its facility, and
# a malformed body has none at all. See rbac.py's USER_FACILITY_PERMISSIONS.


#: Deep-link targets (?view=) for the XRAS page. The two tab panes plus the two
#: sibling cards (remediations/logs) — not a uniform tablist, so the two cards
#: are reached by a scroll-into-view handler (data-deeplink), not the tab
#: channel. First entry is the default.
_XRAS_VIEWS = ('activity', 'accounts', 'remediations', 'logs')


@bp.route('/xras')
@login_required
@require_permission(Permission.VIEW_XRAS)
def xras():
    """XRAS action-log page: the operator surface for the ingest endpoint."""
    end_date = start_of_today()
    start_date = end_date - timedelta(days=30)
    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')
    return render_template(
        'dashboards/allocations/xras.html',
        xras_start_date=start_str,
        xras_end_date=end_str,
        # Which worklist tab / card a ?view= deep-link opened on (see xras.html), and
        # the request the Logs card opens filtered to (?view=logs&request_number=).
        xras_view=read_tab('view', _XRAS_VIEWS, 'activity'),
        xras_request_number=(request.args.get('request_number') or '').strip(),
        # The worklist tabs share ONE window control, rendered in the shell so
        # only one start_date/end_date pair exists (see the template).
        window=_parse_activity_window(request.args),
        window_pill_choices=_ACTIVITY_WINDOW_PILLS,
        form_id='xras-window-filters',
        **window_control_context(end_date, start_str, end_str),
        activity_facets=ACTIVITY_FACETS,
        account_facets=ACCOUNT_FACETS,
        remediation_facets=REMEDIATION_FACETS,
        # Site-specific, so it lives with the token family rather than in the
        # template — see XRAS_REQUEST_TOKEN_PREFIXES.
        request_example=XRAS_REQUEST_TOKEN_EXAMPLE,
    )


@bp.route('/xras_fragment')
@login_required
@require_permission(Permission.VIEW_XRAS)
def xras_fragment():
    """HTMX fragment: sortable, paginated table of XRAS actions."""
    filters, sort, page = _parse_xras_filters(request.args)
    offset = (page['n'] - 1) * page['per_page']

    rows = get_recent_xras_actions(
        db.session,
        **filters,
        sort_by=sort['sort_by'], sort_dir=sort['sort_dir'],
        offset=offset, limit=page['per_page'],
    )
    total = count_recent_xras_actions(db.session, **filters)
    # Facet counts with SELF-EXCLUSION: each dimension's rollup omits its OWN
    # filter while honoring every other one. That is what makes the chips
    # switchers rather than dead ends -- scope a dimension by itself and picking
    # "failed" drives the other four statuses to 0, with no way to move between
    # them without clearing the filter first. Costs two GROUP BY queries instead
    # of one, both served by the (status, action_type) triage index.
    _facet_common = dict(
        request_number=filters['request_number'],
        start_date=filters['start_date'], end_date=filters['end_date'],
    )
    status_facet = summarize_xras_actions(
        db.session, action_type=filters['action_type'], **_facet_common)
    type_facet = summarize_xras_actions(
        db.session, status=filters['status'], **_facet_common)

    # Every declared status renders, including at zero, and a status outside
    # the vocabulary (only ever a bad write) appends after them, so the strip
    # agrees with the headline total. A stray chip still filters although
    # `all_statuses` offers only the declared ones: `set-filter-submit` adds a
    # missing <option>. That offer list is deliberately not widened.
    status_facets = build_facet_strip(status_facet['by_status'],
                                      XRAS_ACTION_STATUSES)
    # A NULL action_type is a real count (an unparseable body has none) but
    # not a filterable value, so the observed-only strip drops it.
    action_type_facets = build_facet_strip(type_facet['by_action_type'])

    # `configured` gates the Request # -> detail-modal link: the modal needs a
    # live outbound read, so a site with XRAS incoming-only degrades to the
    # plain/project cell (see xras_table.html). The Result column is unaffected.
    from sam.integration.xras_api import xras_api_configured

    return render_template(
        'dashboards/allocations/partials/xras_table.html',
        rows=rows, total=total,
        status_facets=status_facets, action_type_facets=action_type_facets,
        page=page, sort=sort, filters=filters,
        fragment_url=url_for('allocations_dashboard.xras_fragment'),
        target_id=_XRAS_FRAGMENT_TARGET,
        form_id=_XRAS_FORM_ID,
        sortable_columns=sorted(XRAS_ACTION_SORT_COLUMNS),
        configured=xras_api_configured(),
        can_view_projects=has_permission_any_facility(current_user, Permission.VIEW_PROJECTS),
    )


@bp.route('/xras_pending_fragment')
@login_required
@require_permission(Permission.VIEW_XRAS)
def xras_pending_fragment():
    """HTMX fragment: recent XRAS outcomes — what was communicated, what needs a human.

    One row per successfully processed action. See :func:`get_xras_activity` for
    why the key is the action rather than the project, and for what this can and
    cannot see.

    The endpoint keeps its old name. It is an internal URL, ~30 tests pin it, and
    renaming it would buy nothing over changing what it renders.

    Two gates, both enforced HERE rather than only in the template:

    - ``recipients`` (project lead/admin contact details) and the per-recipient
      delivery detail are assembled only for ``MANAGE_XRAS``, so a ``VIEW_XRAS``
      response never carries the addresses at all and a view-source cannot leak
      what the page chose not to draw. Same rule as the raw-payload panel.
    - ``may_activate`` is resolved **per project** through
      ``can_edit_project_governance``, not once for the card. The helper is flat
      over the user today, so this costs one extra query and buys nothing
      immediately — but the moment it becomes project- or facility-aware the card
      follows for free, whereas a card-level flag would quietly start lying. The
      POST route calls the same helper itself, so the authority stays in one
      place and this is only ever a rendering hint.
    """
    may_manage = has_permission(current_user, Permission.MANAGE_XRAS)
    show_all = read_flag(request.args, 'show_all')
    window = _parse_activity_window(request.args)
    selected = ACTIVITY_FACETS.read(request.args)

    # All time, then scoped in Python: the queue has no date bound (a New
    # nobody activated months ago is its point) and the badges need both
    # counts. `show_all` applies the window with the same inclusive bounds.
    everything = get_xras_activity(db.session)
    now = datetime.now()

    def queue(row):
        return needs_attention(row, now=now)

    in_window = [r for r in everything if _activity_in_window(r, window)]
    attention_total = sum(1 for r in everything if queue(r))
    queued_in_window = sum(1 for r in in_window if queue(r))
    rows = scope_rows(everything, request.args,
                      queue=queue, in_window=_activity_in_window)

    facet_values = ACTIVITY_FACETS.strips(rows, selected)
    rows = ACTIVITY_FACETS.apply(rows, selected)
    sort = read_sort(request.args, set(_ACTIVITY_SORT), default_dir='desc')
    rows = sort_rows(rows, sort, _ACTIVITY_SORT)

    recipients = {}
    may_activate = {}
    if may_manage:
        project_ids = sorted({r['project_id'] for r in rows})
        recipients = get_xras_pending_recipients(db.session, project_ids)
        may_activate = {
            p.project_id: can_edit_project_governance(current_user, p)
            for p in get_projects_by_ids(db.session, project_ids)
        }

    return render_template(
        'dashboards/allocations/partials/xras_activity_card.html',
        rows=rows,
        recipients=recipients,
        may_activate=may_activate,
        may_manage=may_manage,
        sort=sort,
        sortable_columns=set(_ACTIVITY_SORT),
        facet_values=facet_values,
        selected=selected,
        show_all=show_all,
        attention_total=attention_total,
        window_total=len(in_window),
        hidden_count=len(in_window) - queued_in_window,
        outside_count=attention_total - queued_in_window,
        grace_days=NOTICE_GRACE_DAYS,
        cutover=notices_floor(),
        # Bulk "dismiss notify-only" is an ADMIN_XRAS lever: the count is over
        # the whole set (not the window), matching "skip ALL pending notices".
        notify_only_count=len(notify_only_project_ids(everything)),
        can_bulk_dismiss=has_permission(current_user, Permission.ADMIN_XRAS),
        can_view_projects=has_permission_any_facility(current_user, Permission.VIEW_PROJECTS),
        form_id=_XRAS_ACTIVITY_FORM_ID,
        fragment_url=url_for('allocations_dashboard.xras_pending_fragment'),
        target_id=_XRAS_ACTIVITY_TARGET,
    )


# Account-creation worklist -- who must exist in SAM before an XRAS handoff can
# succeed. Unreconciled ARC placeholder identities are 55% of production XRAS
# failures and account creation is manual, so this is the operator's queue for
# the largest single cause of failure.
#
# Read-only by design: operator notes and dismissal need storage
# `XrasActivationEvent` cannot provide, its `project_id` being NOT NULL and
# project-scoped while this worklist is username-keyed and a New request has no
# project yet. `xras_account_event` is the follow-up; buttons before it would be
# dead UI.


@bp.route('/xras_accounts_fragment')
@login_required
@require_permission(Permission.VIEW_XRAS)
def xras_accounts_fragment():
    """HTMX fragment: the Pending Users worklist — everyone who needs a SAM
    account before an XRAS handoff can land, from BOTH feeds.

    Feed A (posted ``xras_action_log`` rows) is always available; Feed B (the
    sweep's lookahead at approved, not-yet-pushed requests) is contingent on the
    outbound API and a published sweep. They are unioned on the casefolded
    username, with a per-row source badge and received-push rows pinned first.
    When Feed B is unavailable the card shows the received-push half and a
    degraded-half note says which state it is in — never a blank tab.

    PII is gated **here**, not in the template, and **after** the merge: person
    detail is assembled only for a viewer holding MANAGE_XRAS, so a VIEW_XRAS
    response never carries it. `is_reconciled` is deliberately on the VIEW_XRAS
    side of that line — a boolean about account state, not a personal detail,
    and the signal that an item is about to close itself.
    """
    from sam.integration.xras_api import xras_api_configured

    may_manage = has_permission(current_user, Permission.MANAGE_XRAS)
    window = _parse_activity_window(request.args)
    selected = ACCOUNT_FACETS.read(request.args)

    # `pending_hidden` is the Feed-B-scoped "outside the date filter" count; its
    # denominator is the snapshot's rows, not its counts total. Enrichment is
    # best-effort and never fatal: an outage leaves the rest `person=None`.
    feed = load_pending_worklist_rows()
    assembled = assemble_worklist(db.session, pending_rows=feed.rows, index=load_request_index(),
                                  since=window['since'], until=window['until'],
                                  max_lookups=_ACCOUNTS_ENRICH_BUDGET)
    rows, enrichment = assembled.rows, assembled.enrichment
    pending_hidden = assembled.pending_hidden
    # The account_request the sweep wrote for this username, if any: the
    # claim/dismiss state the card can now act on. Account state, not PII, so
    # it rides on the VIEW_XRAS side; the controls themselves are gated on
    # MANAGE_ACCOUNT_REQUESTS in the template.
    from sam.queries.account_requests import stamp_account_requests
    stamp_account_requests(db.session, rows)

    if not may_manage:
        # After the merge every row is a copy, so strip in place -- and only
        # here, never on `feed.rows`/`pending`, which are still the cached
        # snapshot's own dicts. `is_reconciled` survives -- see the docstring.
        for row in rows:
            row['person'] = None

    facet_values = ACCOUNT_FACETS.strips(rows, selected)
    rows = ACCOUNT_FACETS.apply(rows, selected)

    # No forced default: with no header clicked the source order stands
    # (received-push rows pinned first), and sort_rows is a no-op.
    sort = read_sort(request.args, set(_ACCOUNTS_SORT), default_dir='desc')
    rows = sort_rows(rows, sort, _ACCOUNTS_SORT)

    snapshot = feed.snapshot or {}
    return render_template(
        'dashboards/allocations/partials/xras_accounts_card.html',
        rows=rows,
        counts=worklist_counts(rows),
        sort=sort,
        sortable_columns=set(_ACCOUNTS_SORT),
        may_manage=may_manage,
        enrichment=enrichment,
        facet_values=facet_values,
        selected=selected,
        # The Feed-B half's state, so the card can render a degraded-half note
        # and its freshness line instead of pretending it saw everything.
        feed_checked=feed.checked,
        feed_reason=feed.reason,
        feed_generated_at=snapshot.get('generated_at'),
        feed_window_days=snapshot.get('window_days'),
        pending_hidden=pending_hidden,
        stale_dropped=assembled.stale_dropped,
        form_id=_ACCOUNTS_FORM_ID,
        fragment_url=url_for('allocations_dashboard.xras_accounts_fragment'),
        target_id=_ACCOUNTS_TARGET,
        # Gates the Request -> detail-modal link (needs a live outbound read);
        # incoming-only degrades to today's project/plain cell. See request_cell.
        configured=xras_api_configured(),
    )


@bp.route('/xras_window_fragment')
@login_required
@require_permission(Permission.VIEW_XRAS)
def xras_window_fragment():
    """HTMX fragment: just the shared window pills.

    WARNING: **The control has to re-render itself, and this is why the route
    exists.** `window_pills` marks the active pill server-side from the
    window it is handed. While the pills lived inside each worklist fragment
    that came free — a submit re-rendered the fragment and the pill state
    came with it. Sharing one control across three tabs moved it into the page
    shell, outside every swap target, so it kept whatever state the page load
    gave it: clicking 7D re-filtered the data and left the pill looking
    unchanged, which reads as a dead control.

    So the pills are their own swap target, listening for the same submit the
    panes do.
    """
    window = _parse_activity_window(request.args)
    return render_template(
        'dashboards/allocations/partials/xras_window_control.html',
        window=window, window_pill_choices=_ACTIVITY_WINDOW_PILLS,
        form_id='xras-window-filters')



_AUDIT_TITLE = 'Award check unavailable'


@bp.route('/xras_award_audit/<path:request_number>')
@login_required
# VIEW_XRAS, not the API's VIEW_XRAS_AWARD_AUDIT: this lives on the staff XRAS page, which
# already requires it. The JSON route keeps its own permission for keys.
@require_permission(Permission.VIEW_XRAS)
def xras_award_audit_fragment(request_number: str):
    """Dialog body: XRAS awarded vs SAM allocated for one request, read live on click."""
    from sam.integration.xras_api.cache import cached_resources

    try:
        client = _read_client()
        lines, complete = fetch_award_lines(client, projcode=request_number,
                                            include_expired=True)
        keys = award_resource_keys(cached_resources(client.get_resources))
    except XrasApiNotConfigured:
        logger.warning('award audit %s: XRAS API not configured', request_number)
        return _dialog_message('The XRAS API is not configured on this server, so the '
                               'award cannot be checked.', title=_AUDIT_TITLE)
    except NoResourceCatalog as exc:
        logger.warning('award audit %s: %s', request_number, exc)
        return _dialog_message('XRAS returned no resource catalog, so its awards cannot be '
                               'matched to SAM resources.', title=_AUDIT_TITLE)
    except XrasSourceUnavailable as exc:
        logger.warning('award audit %s: XRAS not answering: %s', request_number, exc)
        return _dialog_message('XRAS is not answering, so the award cannot be checked '
                               'right now.', title=_AUDIT_TITLE)
    if not lines:
        return _not_found('Request')
    audit = audit_awards(db.session, lines, keys, include_expired=True, complete=complete)
    return render_template('dashboards/allocations/partials/xras_award_audit.html',
                           audit=audit, request_number=request_number,
                           rows=audit.mismatches,
                           approximate=[r for r in audit.rows if 'approximate' in r.issues],
                           back_url=_back_to_detail(request_number))
