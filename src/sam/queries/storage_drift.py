"""Storage quota drift: the one derivation from a stored ``quota_reconcile`` report.

Facility-blind: every facility's items are derived, listed and counted; what is filed
is the caller's lever. Each mismatch or missing-quota item is re-checked against live
SAM (allocation still active, amount unchanged since the report) and dated by when the
account's amount took its current value. States (``STATES``) follow the rules table in
``docs/plans/STORAGE_QUOTA_DRIFT.md``, plus ``changed`` for an item SAM moved since the
report and ``hidden`` / ``hidden_active`` from the lane's probe. Also the report gate, the
ticket plan and ``load_resource``, the one read the task, CLI and API share.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, joinedload, selectinload

from sam.queries.directory_access import ACCESS_GRACE_PERIOD
from sam.summaries.disk_summaries import BYTES_PER_TIB

#: An amount held longer than this is SAM-side review, never a ticket.
RECENT_DAYS = 90
#: A stored report older than this (by report_date) is not acted on.
STALE_DAYS = 3
TICKETED = ('quota_mismatch', 'allocation_without_quota')
STATES = ('ticket', 'review', 'in_grace', 'past_grace', 'changed', 'hidden', 'hidden_active')
#: The quota source each resource's task trusts (the lane's hourly JSON sources).
TRUSTED_SOURCES = {'Campaign_Store': 'glade-json', 'Destor': 'desc1-json'}
#: What is filed, and what the actions API returns by default; empty = every facility.
FACILITIES_ENV = 'SAM_TASKS_STORAGE_FACILITIES'
#: The ``external_ticket`` entity a resource's digest links to.
ENTITY_TYPE = 'storage_quota_digest'
TIB_TOLERANCE = 0.01
#: SAM's and the lane's wall clock: ``external_ticket.closed_at`` and ``snapshot_date``.
_TZ = ZoneInfo('America/Denver')


def _ticket_action(category: str, shape: Optional[str]) -> str:
    """The digest section a ticketed category and shape fall under."""
    if category == 'allocation_without_quota':
        return 'create'
    return 'split' if shape == 'subtree' else 'adjust'


@dataclass
class DriftItem:
    resource: str
    category: str
    projcode: str
    state: str
    facility: Optional[str] = None
    account_id: Optional[int] = None
    allocation_id: Optional[int] = None
    shape: Optional[str] = None
    sam_tib: Optional[float] = None
    quota_tib: Optional[float] = None
    target_tib: Optional[float] = None
    held_since: Optional[datetime] = None
    change_comment: Optional[str] = None
    end_date: Optional[datetime] = None
    lead: Optional[str] = None
    last_end_date: Optional[datetime] = None
    days_since_end: Optional[int] = None
    filesets: list = field(default_factory=list)
    usage_tib: Optional[float] = None
    files: Optional[int] = None
    #: The lane's probe: True, False, or None (not probed, or the root could not be read).
    hidden: Optional[bool] = None
    hidden_on: Optional[date] = None
    expired_dirs: Optional[list] = None

    @property
    def action(self) -> Optional[str]:
        """``create``/``adjust``/``split`` (the digest's sections), ``expire`` or ``restore``.

        ``expire`` needs the probe's no: an unprobed or unreadable fileset is never work.
        """
        if self.state == 'hidden_active':
            return 'restore'
        if self.state == 'past_grace':
            return 'expire' if self.hidden is False else None
        if self.state != 'ticket':
            return None
        return _ticket_action(self.category, self.shape)

    @property
    def key(self) -> tuple:
        """The item key: a changed target supersedes the item."""
        return (self.resource, self.account_id, self.target_tib)

    def as_dict(self) -> dict[str, Any]:
        out = {k: v for k, v in self.__dict__.items()}
        for k in ('held_since', 'end_date', 'last_end_date', 'hidden_on'):
            out[k] = out[k].isoformat() if out[k] else None
        return out


@dataclass(frozen=True)
class ReportStatus:
    """What a stored report is fit for; ``reason`` is why a filer must refuse it."""
    snapshot_date: Optional[str] = None
    generated_at: Optional[str] = None
    age_days: Optional[int] = None
    stale: bool = True
    #: The facilities and projects a ``--facility``/``--project`` report was cut to.
    filtered: Optional[dict] = None
    paths_verified: bool = False
    #: ``missing``, ``stale``, ``filtered`` or ``None`` (usable).
    reason: Optional[str] = 'missing'

    @property
    def read_at(self) -> Optional[datetime]:
        """When the quota source was read, naive Mountain; ``None`` if absent or unparseable."""
        try:
            at = datetime.fromisoformat(self.snapshot_date)
        except (TypeError, ValueError):
            return None
        return at.astimezone(_TZ).replace(tzinfo=None) if at.tzinfo else at


def report_status(body: Optional[dict], today: date) -> ReportStatus:
    """The one report gate: a filtered report omits the rest, and absent items read as fixed."""
    if body is None:
        return ReportStatus()
    snap = body.get('snapshot_date')
    age = (today - datetime.fromisoformat(snap).date()).days if snap else None
    stale = age is None or age > STALE_DAYS
    filtered = ({'facilities': body.get('facilities') or [], 'projects': body.get('projects') or []}
                if body.get('facilities') or body.get('projects') else None)
    return ReportStatus(snapshot_date=snap, generated_at=body.get('generated_at'),
                        age_days=age, stale=stale, filtered=filtered,
                        paths_verified=bool(body.get('verified_paths')),
                        reason='stale' if stale else 'filtered' if filtered else None)


def automation_facilities() -> frozenset:
    """``SAM_TASKS_STORAGE_FACILITIES``, upper-cased; empty means every facility."""
    raw = os.environ.get(FACILITIES_ENV, '')
    return frozenset(f.strip().upper() for f in raw.split(',') if f.strip())


def shape_of(projcode: str, filesets: list[dict]) -> str:
    """``subtree`` when a descendant's fileset counts toward the allocation."""
    if any(f.get('projcode') not in (None, projcode) for f in filesets):
        return 'subtree'
    return 'multi_fileset' if len(filesets) > 1 else 'single'


def _held_since(allocation, earlier) -> tuple[Optional[datetime], Optional[str]]:
    """When ``allocation``'s amount took its value, and that change's comment.

    A renewal is a new allocation row, so a NEW at the same amount as the previous
    allocation on the account is not a change: look back through it.
    """
    from sam.accounting.allocations import replay_amount
    rows = sorted(allocation.transactions,
                  key=lambda t: (t.creation_time, t.allocation_transaction_id or 0))
    amount, last = None, None
    for t in rows:
        before = amount
        if t.transaction_type == 'NEW':
            amount = float(t.transaction_amount or 0.0)
        elif t.transaction_type in ('ADJUSTMENT', 'SUPPLEMENT', 'TRANSFER'):
            amount = (amount or 0.0) + float(t.transaction_amount or 0.0)
        else:
            continue
        if before is None or abs(amount - before) > TIB_TOLERANCE:
            last = t
    if last is None:
        return allocation.start_date, None
    if last.transaction_type == 'NEW' and earlier:
        prev, rest = earlier[0], earlier[1:]
        if abs(replay_amount(prev.transactions) - float(allocation.amount)) <= TIB_TOLERANCE:
            return _held_since(prev, rest)
    when = last.creation_time
    if last.transaction_type == 'NEW' and allocation.start_date and allocation.start_date > when:
        when = allocation.start_date
    return when, last.transaction_comment


def _allocations_by_id(session: Session, ids: Iterable[int]) -> dict:
    """The report's allocations with their transactions, account, project, lead and facility."""
    from sam.accounting.accounts import Account
    from sam.accounting.allocations import Allocation, AllocationType
    from sam.projects.projects import Project
    from sam.resources.facilities import Panel
    ids = sorted({i for i in ids if i is not None})
    if not ids:
        return {}
    project = joinedload(Allocation.account).joinedload(Account.project)
    return {a.allocation_id: a for a in session.query(Allocation)
            .options(selectinload(Allocation.transactions),
                     project.joinedload(Project.lead),
                     project.joinedload(Project.allocation_type)
                     .joinedload(AllocationType.panel).joinedload(Panel.facility))
            .filter(Allocation.allocation_id.in_(ids))}


def _allocations_by_account(session: Session, account_ids: Iterable[int]) -> dict[int, list]:
    """Every live allocation on each account, newest start first, in one query."""
    from sam.accounting.allocations import Allocation
    account_ids = sorted({i for i in account_ids if i is not None})
    out: dict[int, list] = {}
    if not account_ids:
        return out
    for a in (session.query(Allocation)
              .options(selectinload(Allocation.transactions))
              .filter(Allocation.account_id.in_(account_ids),
                      Allocation.deleted == False)  # noqa: E712
              .order_by(Allocation.start_date.desc(), Allocation.allocation_id.desc())):
        out.setdefault(a.account_id, []).append(a)
    return out


def _earlier_on_account(by_account: dict, allocation) -> list:
    return [a for a in by_account.get(allocation.account_id, ())
            if a.allocation_id != allocation.allocation_id
            and a.start_date < allocation.start_date]


def derive(session: Session, report: dict, *, now: Optional[datetime] = None) -> list[DriftItem]:
    """Every drift item in ``report`` (a parsed ``quota_reconcile`` body), re-checked live."""
    now = now or datetime.now()
    resource = report['resource']
    cats = report.get('categories', {})
    candidates = [(c, i) for c in TICKETED for i in cats.get(c, ())]
    hidden_active = cats.get('hidden_while_active', ())
    allocs = _allocations_by_id(session, [i.get('allocation_id') for _, i in candidates]
                                + [i.get('allocation_id') for i in hidden_active])
    by_account = _allocations_by_account(session, (
        allocs[i['allocation_id']].account_id for _, i in candidates
        if i.get('allocation_id') in allocs))
    items: list[DriftItem] = []
    for category, raw in candidates:
        alloc = allocs.get(raw.get('allocation_id'))
        filesets = raw.get('filesets', [])
        quota_tib = raw.get('quota_tib') if category == 'quota_mismatch' else 0.0
        item = DriftItem(resource=resource, category=category, projcode=raw['projcode'],
                         state='changed', sam_tib=raw.get('sam_tib'), quota_tib=quota_tib,
                         shape=shape_of(raw['projcode'], filesets),
                         filesets=[{'path': f.get('path'), 'projcode': f.get('projcode'),
                                    'limit_tib': (f.get('limit_bytes') or 0) / BYTES_PER_TIB}
                                   for f in filesets]
                         or [{'path': d.get('path'), 'projcode': raw['projcode'],
                              'limit_tib': None} for d in raw.get('directories', ())])
        items.append(item)
        if alloc is None:
            continue
        project = alloc.account.project
        item.account_id = alloc.account_id
        item.allocation_id = alloc.allocation_id
        item.facility = project.facility_name
        item.end_date = alloc.end_date
        item.lead = project.lead.username if project.lead else None
        item.target_tib = float(alloc.amount)
        if not alloc.is_active or abs(float(alloc.amount) - (raw.get('sam_tib') or 0)) > TIB_TOLERANCE:
            continue
        item.held_since, item.change_comment = _held_since(alloc, _earlier_on_account(by_account, alloc))
        recent = item.held_since is not None and now - item.held_since <= timedelta(days=RECENT_DAYS)
        item.state = 'ticket' if recent else 'review'

    expired = cats.get('quota_after_expiry', ())
    # Re-checked live: a project renewed since the report is changed, never expire or hidden.
    # Own account only; a new ancestor allocation shows in the next hourly report.
    renewed = _renewed(session, resource, {raw['projcode'] for raw in expired})
    for raw in expired:
        ended = raw.get('last_end_date')
        ended = datetime.fromisoformat(ended) if isinstance(ended, str) else ended
        days = (now.date() - ended.date()).days if ended else None
        item = _fileset_drift(resource, 'quota_after_expiry', raw)
        item.last_end_date, item.days_since_end = ended, days
        item.state = ('changed' if item.projcode in renewed else 'hidden' if item.hidden else
                      'in_grace' if days is not None and days <= ACCESS_GRACE_PERIOD else 'past_grace')
        items.append(item)

    for raw in hidden_active:
        # Re-checked live as the ticket items are: an allocation ended since the report is changed.
        item = _fileset_drift(resource, 'hidden_while_active', raw)
        items.append(item)
        alloc = allocs.get(raw.get('allocation_id'))
        if alloc is None:
            continue
        project = alloc.account.project
        item.account_id, item.allocation_id = alloc.account_id, alloc.allocation_id
        item.end_date, item.target_tib = alloc.end_date, float(alloc.amount)
        item.lead = project.lead.username if project.lead else None
        if alloc.is_active:
            item.state = 'hidden_active'
    return items


def _renewed(session: Session, resource: str, projcodes: set) -> set:
    """The ``projcodes`` holding an active allocation on ``resource`` now; one query."""
    from sam.accounting.accounts import Account
    from sam.accounting.allocations import Allocation
    from sam.projects.projects import Project
    from sam.resources.resources import Resource
    if not projcodes:
        return set()
    return {pc for (pc,) in session.query(Project.projcode).distinct()
            .join(Account, Account.project_id == Project.project_id)
            .join(Resource, Resource.resource_id == Account.resource_id)
            .join(Allocation, Allocation.account_id == Account.account_id)
            .filter(Resource.resource_name == resource, Project.projcode.in_(sorted(projcodes)),
                    Account.is_active, Allocation.is_active)}


def _hidden_on(names) -> Optional[date]:
    """The newest date in ``.expired-<YYYY-MM-DD>`` names: the day HSG hid the data."""
    days = []
    for name in names or ():
        try:
            days.append(date.fromisoformat(name[-10:]))
        except ValueError:
            continue
    return max(days, default=None)


def _fileset_drift(resource: str, category: str, raw: dict) -> DriftItem:
    """One fileset item (expiry or hidden), with the probe's answer."""
    tib = (raw.get('limit_bytes') or 0) / BYTES_PER_TIB
    dirs = raw.get('expired_dirs')
    return DriftItem(
        resource=resource, category=category, projcode=raw['projcode'], state='changed',
        facility=raw.get('facility'), quota_tib=tib,
        usage_tib=(raw.get('usage_bytes') or 0) / BYTES_PER_TIB, files=raw.get('files'),
        filesets=[{'path': raw.get('path'), 'projcode': raw['projcode'], 'limit_tib': tib}],
        hidden=None if dirs is None else bool(dirs), hidden_on=_hidden_on(dirs),
        expired_dirs=dirs)


def summarize(items: Iterable[DriftItem]) -> dict[str, dict[str, int]]:
    """Counts by state, then by facility within each state."""
    out: dict[str, dict[str, int]] = {}
    for i in items:
        by_fac = out.setdefault(i.state, {})
        by_fac[i.facility or '-'] = by_fac.get(i.facility or '-', 0) + 1
    return out


@dataclass
class ResourcePlan:
    """What one run owes one resource; built without writing anything."""

    file: list = field(default_factory=list)          # DriftItems for the new digest
    resolve: list = field(default_factory=list)       # (row, resolution)
    keep: list = field(default_factory=list)          # rows still open
    prior: dict[int, str] = field(default_factory=dict)
    held: list = field(default_factory=list)          # kept rows whose ticket closed unseen
    #: ``{account_id: open ticket key}``, or ``pending`` for a row mid-filing.
    tickets: dict[int, str] = field(default_factory=dict)


def unseen_closes(closed: dict, read_at: Optional[datetime]) -> set:
    """The closed tickets in ``closed`` (key -> ``closed_at``) whose close ``read_at`` predates.

    HSG fixes and closes between the :05 read and the :30 run: judged on that report the
    fixes read as undone and are asked again (RC-41165 -> RC-41183, 2026-12-04). No date:
    nothing is held. The hold needs no cap: a report never refreshed is refused as stale.
    """
    if read_at is None:
        return set()
    return {k for k, at in closed.items() if at is not None and read_at <= at}


def plan_resource(items, open_rows, *, closed_tickets, matched_projcodes,
                  scope: frozenset, pending=(), prior=None, held=frozenset()) -> ResourcePlan:
    """Reconcile filed rows against this run's derivation and pick the new digest.

    ``pending`` accounts are mid-filing (a crash between create and stamp): never planned
    again; the write phase links them by handle or drops them for the next run. ``prior``
    is the stored rows' keys (``quota_reports.prior_tickets``); this run's own resolutions win.
    A row on a ``held`` ticket (:func:`unseen_closes`) stays open until a later report.
    """
    plan = ResourcePlan(prior=dict(prior or {}))
    drifting = {i.account_id: i for i in items
                if i.category in TICKETED and i.account_id is not None}
    covered = set(pending)
    for row in open_rows:
        cur = drifting.get(row.account_id)
        if cur is None:
            plan.resolve.append((row, 'matched' if row.projcode in matched_projcodes
                                 else 'cleared'))
        elif cur.state == 'changed':
            plan.keep.append(row)
            covered.add(row.account_id)
        elif abs((cur.target_tib or 0) - row.target_tib) > TIB_TOLERANCE:
            plan.resolve.append((row, 'superseded'))
            plan.prior[row.account_id] = row.ticket_key
        elif row.ticket_key in held:
            plan.keep.append(row)
            plan.held.append(row)
            covered.add(row.account_id)
        elif row.ticket_key in closed_tickets:
            plan.resolve.append((row, 'ticket_closed'))
            plan.prior[row.account_id] = row.ticket_key
        else:
            plan.keep.append(row)
            covered.add(row.account_id)
    plan.tickets = {r.account_id: r.ticket_key for r in plan.keep
                    if r.ticket_key not in closed_tickets}
    plan.tickets.update({a: 'pending' for a in pending})
    plan.file = sorted(
        (i for i in items if i.state == 'ticket' and i.account_id not in covered
         and (not scope or (i.facility or '').upper() in scope)),
        key=lambda i: (i.facility or '', i.projcode))
    return plan


@dataclass
class ResourceDrift:
    """One resource's trusted report, its gate, its items, its open rows and its plan."""
    resource: str
    source: Optional[str]
    status: ReportStatus
    body: Optional[dict] = None
    report: Any = None                                  # the ``QuotaReport`` row, when stored
    resource_id: Optional[int] = None
    items: list = field(default_factory=list)
    open_rows: list = field(default_factory=list)
    closed: dict = field(default_factory=dict)          # closed ticket key -> closed_at
    plan: ResourcePlan = field(default_factory=ResourcePlan)


def drift_from_body(session: Session, body: dict, *, now: datetime,
                    source: Optional[str] = None) -> ResourceDrift:
    """A report read without the status DB: derived items, no ticket state."""
    return ResourceDrift(resource=body.get('resource'), source=source or body.get('source_key'),
                         status=report_status(body, now.date()), body=body,
                         items=derive(session, body, now=now))


def load_resource(sam_session: Session, status_session: Session, name: str, *,
                  now: datetime, scope: frozenset = frozenset()) -> ResourceDrift:
    """The latest trusted report for ``name``, derived whenever a body exists.

    The caller checks ``status.reason`` before acting. Both sessions are explicit: a plain
    ``Session`` does not route ``QuotaReport`` to the status bind as Flask-SQLAlchemy's does.
    """
    from sam.integration.tickets.queries import tickets_for
    from sam.resources.resources import Resource
    from system_status.queries.quota_reports import (latest_report, open_drift_rows,
                                                     prior_tickets, report_body)
    source = TRUSTED_SOURCES[name]
    res = Resource.get_by_name(sam_session, name)
    row = latest_report(status_session, name, source)
    body = report_body(row) if row else None
    drift = ResourceDrift(resource=name, source=source, status=report_status(body, now.date()),
                          body=body, report=row, resource_id=res.resource_id if res else None)
    if body is not None:
        drift.items = derive(sam_session, body, now=now)
    drift.open_rows = open_drift_rows(status_session, name)
    if res is not None:
        links = tickets_for(sam_session, ENTITY_TYPE, [res.resource_id])
        drift.closed = {t.ticket_key: t.closed_at for t in links.get(res.resource_id, ())
                        if not t.is_active}
    matched = {m['projcode'] for m in (body or {}).get('categories', {}).get('matched', ())}
    drift.plan = plan_resource(drift.items, [r for r in drift.open_rows if r.status == 'filed'],
                               closed_tickets=drift.closed, matched_projcodes=matched,
                               scope=scope, pending={r.account_id for r in drift.open_rows
                                                     if r.status == 'pending'},
                               prior=prior_tickets(status_session, name),
                               held=unseen_closes(drift.closed, drift.status.read_at))
    return drift


def load_all(sam_session: Session, status_session: Session, *, now: datetime,
             scope: frozenset = frozenset(), only: Optional[str] = None) -> list[ResourceDrift]:
    """:func:`load_resource` for every trusted source, or ``only`` one."""
    return [load_resource(sam_session, status_session, name, now=now, scope=scope)
            for name in TRUSTED_SOURCES if only is None or name == only]


#: The API's vocabulary, in listing order: the digest's sections, then expiry.
ACTIONS = ('create', 'adjust', 'split', 'expire', 'restore')
_TICKETED_ACTIONS = ('create', 'adjust', 'split')


def still_open_lines(rows, items) -> list[str]:
    """One line per filed row in the digest's words, at this report's quota when it has one."""
    from sam import fmt
    # Ticket items only, as plan_resource: a hidden fileset's item shares its covering
    # allocation's account and would supply one fileset's limit as the quota.
    current = {i.account_id: i for i in items if i.category in TICKETED}
    lines = []
    for row in sorted(rows, key=lambda r: r.projcode):
        cur = current.get(row.account_id)
        src = cur if cur is not None else row
        if cur is not None and cur.state == 'changed':
            # SAM moved since the report, so the filed target may be wrong; the row stays
            # listed, or the comment reads as done. The next report supersedes or clears it.
            lines.append(f'- {row.projcode}: changed in SAM since this quota report; '
                         'an update follows')
            continue
        action = _ticket_action(src.category, src.shape)
        target = fmt.amount(row.target_tib)
        now = fmt.amount(src.quota_tib)
        lines.append(f'- {row.projcode}: ' + (
            f'create {target} TiB' if action == 'create'
            else f'set {target} TiB total (now {now})' if action == 'split'
            else f'set {target} TiB (now {now})'))
    return lines


def _tib(x) -> Optional[float]:
    return None if x is None else round(x, 2)


def _day(x) -> Optional[str]:
    return x.date().isoformat() if isinstance(x, datetime) else x.isoformat() if x else None


def _fileset_rows(i: DriftItem) -> list[dict]:
    return [{'path': f['path'], 'projcode': f['projcode'], 'limit_tib': _tib(f['limit_tib'])}
            for f in i.filesets]


def digest_context(resource: str, report, items, prior: dict[int, str], *,
                   addendum: bool = False) -> dict:
    """The ``storage_quota_ticket`` template's context; ``addendum`` for a same-day comment."""
    return {
        'resource': resource,
        'addendum': addendum,
        'report_date': report.report_date.isoformat(),
        'snapshot_date': report.snapshot_date.isoformat(sep=' ') if report.snapshot_date else None,
        'items': [{
            'projcode': i.projcode, 'facility': i.facility, 'lead': i.lead,
            'category': i.category, 'shape': i.shape, 'action': i.action,
            'sam_tib': _tib(i.target_tib), 'quota_tib': _tib(i.quota_tib),
            'changed': _day(i.held_since),
            'comment': (i.change_comment or '').strip() or None,
            'end_date': _day(i.end_date),
            'filesets': _fileset_rows(i),
            'prior_ticket': prior.get(i.account_id),
        } for i in items],
    }


def _action_row(i: DriftItem, plan: ResourcePlan) -> dict:
    ticketed = i.action in _TICKETED_ACTIONS
    key = plan.tickets.get(i.account_id) if ticketed else None
    return {
        'action': i.action, 'resource': i.resource, 'projcode': i.projcode,
        'facility': i.facility, 'lead': i.lead,
        # A restore moves data, it asks for no quota; an ancestor's amount would misread.
        'target_tib': _tib(i.target_tib) if i.action in _TICKETED_ACTIONS else None,
        'current_tib': _tib(i.quota_tib), 'usage_tib': _tib(i.usage_tib), 'files': i.files,
        'filesets': _fileset_rows(i),
        'changed': _day(i.held_since), 'comment': (i.change_comment or '').strip() or None,
        'allocation_end': _day(i.end_date or i.last_end_date),
        'days_since_end': i.days_since_end, 'hidden_on': _day(i.hidden_on),
        'expired_dirs': i.expired_dirs,
        'ticket': key if key != 'pending' else None,
        'prior_ticket': plan.prior.get(i.account_id) if ticketed else None,
    }


def _hidden_row(i: DriftItem) -> dict:
    return {'resource': i.resource, 'projcode': i.projcode, 'facility': i.facility,
            'path': i.filesets[0]['path'] if i.filesets else None,
            'hidden_on': _day(i.hidden_on), 'expired_dirs': i.expired_dirs,
            'current_tib': _tib(i.quota_tib), 'usage_tib': _tib(i.usage_tib), 'files': i.files,
            'allocation_end': _day(i.last_end_date), 'days_since_end': i.days_since_end}


def _resource_actions(d: ResourceDrift, facilities: frozenset) -> dict:
    # A refused report lists nothing: absent items would read as done, and HSG would redo work.
    usable = d.status.reason is None
    items = [i for i in d.items if not facilities or (i.facility or '').upper() in facilities]
    items = items if usable else []
    actions = sorted((i for i in items if i.action),
                     key=lambda i: (ACTIONS.index(i.action), i.facility or '', i.projcode))
    hidden = sorted((i for i in items if i.state == 'hidden'),
                    key=lambda i: (i.facility or '', i.projcode))
    counts = {a: sum(i.action == a for i in actions) for a in ACTIONS}
    counts['hidden'] = len(hidden)
    counts['unverified'] = sum(i.state == 'past_grace' and i.hidden is None for i in items)
    return {'resource': d.resource, 'source': d.source,
            'snapshot_date': d.status.snapshot_date, 'generated_at': d.status.generated_at,
            'age_days': d.status.age_days, 'usable': usable, 'reason': d.status.reason,
            'expiry_probe': (d.body or {}).get('expiry_probe'), 'counts': counts,
            'actions': [_action_row(i, d.plan) for i in actions],
            'hidden': [_hidden_row(i) for i in hidden]}


def build_actions(drifts: Iterable[ResourceDrift], facilities: frozenset, *,
                  facility_source: str, now: datetime) -> dict:
    """``GET /api/v1/storage/actions``' payload; ``facilities`` empty means every facility."""
    return {'kind': 'storage_actions', 'as_of': now.replace(microsecond=0).isoformat(),
            'facilities': sorted(facilities), 'facility_source': facility_source,
            'resources': [_resource_actions(d, facilities) for d in drifts]}
