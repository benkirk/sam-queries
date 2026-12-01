"""``storage_quota_tickets``: one digest ticket per resource asking HSG to fix recent quota drift.

Hourly at :30, 08:30-17:30 weekdays Mountain. From the latest report of each trusted lane
source it files one digest a day of the ``ticket`` items (amount changed within 90 days) not
on an open ticket, within ``SAM_TASKS_STORAGE_FACILITIES``, a later run that day commenting
new ones onto it; comments as filed items come to match and
once a ticket may close; and resolves an item whose target changed or whose ticket closed,
so it rejoins the next digest. ``STORAGE_QUOTA_TICKETS_ENABLED`` off, or ``--dry-run``:
report only. Armed, a missing, filtered or over-three-day-old report fails that resource. Item rows
(``quota_drift_item``) commit on their own session. Plan: docs/plans/STORAGE_QUOTA_DRIFT.md.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from scheduling.registry import TaskResult, task
from scheduling.schedules import BusinessHourly, to_local_naive
from scheduling.tasks._notice_common import new_sam_session, positive_int_env

_TZ = ZoneInfo('America/Denver')
#: Hourly in business hours: the lane uploads at about :20, after HSG's hourly :05 quota file.
SCHEDULE = BusinessHourly(minute=30, tz='America/Denver')

OPERATOR = 'task:storage_quota_tickets'
ENABLED_ENV = 'STORAGE_QUOTA_TICKETS_ENABLED'
FACILITIES_ENV = 'SAM_TASKS_STORAGE_FACILITIES'
MAX_ENV = 'SAM_TASKS_STORAGE_TICKET_MAX_ITEMS'
DEFAULT_MAX = 60
#: Armed without it the RC desk's default type ("Add a user") would take the digest.
REQUEST_TYPE_ENV = 'JIRA_STORAGE_QUOTA_REQUEST_TYPE_ID'
ENTITY_TYPE = 'storage_quota_digest'
LEDGER_KIND = 'storage_quota_ticket'
_TIB_TOLERANCE = 0.01


class TicketWritesUnavailable(RuntimeError):
    """Armed, but the provider cannot write or the request type is unset."""


class DigestTooLarge(RuntimeError):
    """A digest past ``SAM_TASKS_STORAGE_TICKET_MAX_ITEMS``. Nothing was filed."""

    def __init__(self, message: str, *, items: int, cap: int) -> None:
        super().__init__(message)
        self.task_detail = {'items': items, 'cap': cap, 'aborted_before_filing': True}


def armed() -> bool:
    from sam.integration._config import config_bool
    return config_bool(ENABLED_ENV, False)


def facilities() -> frozenset:
    raw = os.environ.get(FACILITIES_ENV, '')
    return frozenset(f.strip().upper() for f in raw.split(',') if f.strip())


def ticket_handle(resource_id: int, day: date) -> str:
    """``SAM-SQ-<resource_id>-<YYYYMMDD>``; ends in digits, as Jira's find needs."""
    return f'SAM-SQ-{resource_id}-{day:%Y%m%d}'


def open_key(resource_id: int, day: date) -> str:
    return f'storage_quota:{resource_id}:{day:%Y%m%d}:open'


def _tag(pairs) -> str:
    """The sorted ``account@target`` pairs, hashed: a new target is a new key, and the key
    stays inside notification_log.dedup_key's 128 characters however many items it names."""
    joined = ','.join(sorted(f'{a}@{t:g}' for a, t in pairs))
    return hashlib.sha1(joined.encode()).hexdigest()[:16]


def added_key(resource_id: int, ticket: str, pairs) -> str:
    return f'storage_quota:{resource_id}:{ticket}:added:{_tag(pairs)}'


def day_ticket(session, resource_id: int, day: date) -> Optional[str]:
    """The key of the day's digest, from the ledger row its filing resolved (``detail`` is ``error``)."""
    from sam.notify.models import NotificationLog
    row = (session.query(NotificationLog.error)
           .filter(NotificationLog.dedup_key == open_key(resource_id, day),
                   NotificationLog.status == 'sent')
           .order_by(NotificationLog.notification_log_id.desc()).first())
    return row.error.removeprefix('found ').strip() if row and row.error else None


def matched_key(resource_id: int, ticket: str, pairs) -> str:
    return f'storage_quota:{resource_id}:{ticket}:matched:{_tag(pairs)}'


def complete_key(resource_id: int, ticket: str, held: int) -> str:
    """Keyed on how many items the ticket has held, so an addendum re-arms it."""
    return f'storage_quota:{resource_id}:{ticket}:complete:{held}'


@dataclass
class ResourcePlan:
    """What one run owes one resource; built without writing anything."""

    file: list = field(default_factory=list)          # DriftItems for the new digest
    resolve: list = field(default_factory=list)       # (row, resolution)
    keep: list = field(default_factory=list)          # rows still open
    prior: Dict[int, str] = field(default_factory=dict)


def plan_resource(items, open_rows, *, closed_tickets, matched_projcodes,
                  scope: frozenset, pending=()) -> ResourcePlan:
    """Reconcile filed rows against this run's derivation and pick the new digest.

    ``pending`` accounts are mid-filing (a crash between create and stamp): never planned
    again; the write phase links them by handle or drops them for the next run.
    """
    from sam.queries.storage_drift import TICKETED
    plan = ResourcePlan()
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
        elif abs((cur.target_tib or 0) - row.target_tib) > _TIB_TOLERANCE:
            plan.resolve.append((row, 'superseded'))
            plan.prior[row.account_id] = row.ticket_key
        elif row.ticket_key in closed_tickets:
            plan.resolve.append((row, 'ticket_closed'))
            plan.prior[row.account_id] = row.ticket_key
        else:
            plan.keep.append(row)
            covered.add(row.account_id)
    plan.file = sorted(
        (i for i in items if i.state == 'ticket' and i.account_id not in covered
         and (not scope or (i.facility or '').upper() in scope)),
        key=lambda i: (i.facility or '', i.projcode))
    return plan


def digest_context(resource: str, report, items, prior: Dict[int, str], *,
                   addendum: bool = False) -> dict:
    """The ``storage_quota_ticket`` template's context; ``addendum`` for a same-day comment."""
    def tib(x):
        return None if x is None else round(x, 2)
    return {
        'resource': resource,
        'addendum': addendum,
        'report_date': report.report_date.isoformat(),
        'snapshot_date': report.snapshot_date.isoformat(sep=' ') if report.snapshot_date else None,
        'items': [{
            'projcode': i.projcode, 'facility': i.facility, 'lead': i.lead,
            'category': i.category, 'shape': i.shape, 'action': i.action,
            'sam_tib': tib(i.target_tib), 'quota_tib': tib(i.quota_tib),
            'changed': i.held_since.date().isoformat() if i.held_since else None,
            'comment': (i.change_comment or '').strip() or None,
            'end_date': i.end_date.date().isoformat() if i.end_date else None,
            'filesets': [{'path': f['path'], 'projcode': f['projcode'],
                          'limit_tib': tib(f['limit_tib'])} for f in i.filesets],
            'prior_ticket': prior.get(i.account_id),
        } for i in items],
    }


def _skipped(rd: dict) -> Optional[str]:
    return 'stale report' if rd.get('stale') else 'filtered report' if rd.get('partial') else None


def _summary(resource: str, n: int, handle: str) -> str:
    return f'Storage quota changes for {resource}: {n} project{"s" if n != 1 else ""} [{handle}]'


@task(name='storage_quota_tickets', schedule=SCHEDULE, needs=('sam', 'status'),
      expected_runtime=timedelta(minutes=2),     # lease knob: the 900 s floor
      description='File one digest ticket per resource for recent storage quota drift')
def storage_quota_tickets(ctx) -> TaskResult:
    from sqlalchemy.orm import Session

    from sam.integration.tickets import STORAGE_QUOTA_KIND, TicketDraft
    from sam.integration.tickets.filing import LinkTarget, file_once
    from sam.integration.tickets.queries import tickets_for
    from sam.notify import Notifier
    from sam.notify.base import Channel, Message, Recipient
    from sam.notify.ledger import NotificationLedger
    from sam.queries import storage_drift as sd
    from sam.resources.resources import Resource
    from system_status.models.quota import QuotaDriftItem
    from system_status.queries.quota_reports import latest_report, report_body

    now_local = to_local_naive(ctx.occurrence, _TZ)
    today = now_local.date()
    scope = facilities()
    is_armed = armed()
    writing = is_armed and not ctx.dry_run

    def sam_factory():
        return new_sam_session(ctx.sam_session)

    def status_factory():
        # The mapper routes Flask-SQLAlchemy's session to the status bind; a plain one ignores it.
        return Session(ctx.status_session.get_bind(QuotaDriftItem))

    ledger = NotificationLedger(sam_factory)
    notifier = Notifier(ledger=ledger)
    detail: Dict[str, Any] = {'armed': is_armed, 'writing': writing, 'facilities': sorted(scope),
                              'provider': None, 'resources': {}}
    failures = 0
    work = []
    for name, source in sd.TRUSTED_SOURCES.items():
        res = Resource.get_by_name(ctx.sam_session, name)
        report = latest_report(ctx.status_session, name, source)
        rd: Dict[str, Any] = {'source': source,
                              'report_date': report.report_date.isoformat() if report else None}
        detail['resources'][name] = rd
        if res is None or report is None or (today - report.report_date).days > sd.STALE_DAYS:
            rd['stale'] = True
            failures += is_armed     # in shadow, before the lane's first upload, detail only
            ctx.logger.warning('%s: no %s report within %d days', name, source, sd.STALE_DAYS)
            continue
        body = report_body(report)
        if body.get('facilities') or body.get('projects'):
            # A --facility/--project report omits the rest: absent items would read as fixed.
            rd['partial'] = True
            failures += is_armed
            ctx.logger.warning('%s: the stored report is filtered; not used', name)
            continue
        items = sd.derive(ctx.sam_session, body, now=now_local)
        open_rows = (ctx.status_session.query(QuotaDriftItem)
                     .filter(QuotaDriftItem.resource == name,
                             QuotaDriftItem.status.in_(('pending', 'filed'))).all())
        links = tickets_for(ctx.sam_session, ENTITY_TYPE, [res.resource_id])
        closed = {t.ticket_key for t in links.get(res.resource_id, ()) if not t.is_active}
        matched = {m['projcode'] for m in body.get('categories', {}).get('matched', ())}
        plan = plan_resource(items, [r for r in open_rows if r.status == 'filed'],
                             closed_tickets=closed, matched_projcodes=matched, scope=scope,
                             pending={r.account_id for r in open_rows if r.status == 'pending'})
        # Later runs add to the day's digest; once HSG closes it, new items wait for tomorrow's.
        day_key = day_ticket(ctx.sam_session, res.resource_id, today)
        rd['day_ticket'] = day_key
        if day_key in closed and plan.file:
            rd['deferred'] = len(plan.file)
            plan.file = []
        rd.update({
            'stale': False, 'states': sd.summarize(items), 'file': len(plan.file),
            'kept': len(plan.keep), 'pending': sum(r.status == 'pending' for r in open_rows),
            'resolve': [{'projcode': r.projcode, 'ticket': r.ticket_key, 'resolution': why}
                        for r, why in plan.resolve],
            'items': [{'projcode': i.projcode, 'facility': i.facility, 'shape': i.shape,
                       'sam_tib': i.target_tib, 'quota_tib': i.quota_tib,
                       'changed': i.held_since.isoformat() if i.held_since else None,
                       'prior_ticket': plan.prior.get(i.account_id)} for i in plan.file],
        })
        if plan.file:
            context = digest_context(name, report, plan.file, plan.prior,
                                     addendum=day_key is not None)
            subject = _summary(name, len(plan.file), ticket_handle(res.resource_id, today))
            rd['digest'] = notifier.preview(Message(
                kind=LEDGER_KIND, recipient=Recipient('preview', name='HSG', role='operator',
                                                      channel=Channel.TICKET),
                subject=subject, context=context, dedup_key=None)).text
        work.append((res, report, plan, [r for r in open_rows if r.status == 'pending'], day_key,
                     closed))

    if not writing:
        verb = 'dry run' if ctx.dry_run else 'shadow'
        return TaskResult(detail=detail, partial_failures=failures, message=(
            f'{verb}: ' + '; '.join(
                f'{n}: {_skipped(r)}' if _skipped(r) else
                f"{n}: would {'add' if r['day_ticket'] else 'file'} {r['file']}, "
                f"resolve {len(r['resolve'])}"
                for n, r in detail['resources'].items())))

    # Guards, before any write.
    from sam.integration.tickets.registry import provider_from_environment
    provider = provider_from_environment(interactive=False)
    if provider is None or not provider.write_configured:
        raise TicketWritesUnavailable(
            f'{ENABLED_ENV} is on but TICKET_PROVIDER cannot write '
            f'({provider.name if provider else "mail"}); nothing was filed')
    if provider.name != 'dry-run' and not os.environ.get(REQUEST_TYPE_ENV, '').strip():
        raise TicketWritesUnavailable(f'{ENABLED_ENV} is on but {REQUEST_TYPE_ENV} is unset; '
                                      'nothing was filed')
    detail['provider'] = provider.name
    cap = positive_int_env(MAX_ENV, DEFAULT_MAX)
    biggest = max((len(w[2].file) for w in work), default=0)
    if biggest > cap:
        raise DigestTooLarge(f'a digest of {biggest} items exceeds {MAX_ENV}={cap}; '
                             'nothing was filed', items=biggest, cap=cap)

    def message(res, key: str, subject: str, context=None) -> Message:
        return Message(kind=LEDGER_KIND,
                       recipient=Recipient(provider.destination, name='HSG', role='operator',
                                           channel=Channel.TICKET),
                       subject=subject, context=context or {},
                       entity=(ENTITY_TYPE, res.resource_id), dedup_key=key,
                       requested_by=OPERATOR)

    def comment(res, ticket: str, key: str, text: str) -> bool:
        if ledger.already_sent(key):
            return True
        msg = message(res, key, f'comment on {ticket}')
        try:
            provider.comment(ticket, text, internal=True)
        except Exception as exc:                        # noqa: BLE001
            ledger.record(msg, status='failed', transport=provider.name,
                          detail=f'{type(exc).__name__}: {exc}')
            ctx.logger.warning('%s: comment on %s failed: %s', res.resource_name, ticket, exc)
            return False
        ledger.record(msg, status='sent', transport=provider.name, detail=ticket)
        return True

    for res, report, plan, pending, day_key, closed in work:
        rd = detail['resources'][res.resource_name]
        rd.update(filed=None, comments=0, recovered=0)
        with status_factory() as s:
            # A pending row holds its digest's handle: a crash after the create links it, else drops it.
            for row in pending:
                found = provider.find(row.ticket_key)
                live = s.get(QuotaDriftItem, row.quota_drift_item_id)
                if found is not None:
                    live.ticket_key, live.status, live.filed_at = found.key, 'filed', ctx.now
                    rd['recovered'] += 1
                else:
                    s.delete(live)
            for row in plan.keep:
                s.get(QuotaDriftItem, row.quota_drift_item_id).last_seen = ctx.now
            s.commit()

        # Rows resolve only once their comment is posted; a failed comment leaves them open
        # (and their items unfiled), so the next run retries under the same key.
        by_ticket: Dict[str, List] = {}
        for row, why in plan.resolve:
            by_ticket.setdefault(row.ticket_key, []).append((row, why))
        done, blocked = [], set()
        for ticket, rows in by_ticket.items():
            if ticket in closed:
                # HSG often fixes and closes before the next report shows it; the desk may
                # refuse a comment there, which would hold the rows open for ever.
                done.extend(rows)
                continue
            lines = [f'- {r.projcode}: ' + ('quota now matches SAM' if why == 'matched'
                     else 'no longer drifting (allocation ended or changed)' if why == 'cleared'
                     else f'SAM target changed from {r.target_tib:g} TiB; it is asked again'
                     if why == 'superseded' else 'this ticket closed; it is asked again')
                     for r, why in rows]
            if comment(res, ticket, matched_key(res.resource_id, ticket,
                                                [(r.account_id, r.target_tib) for r, _ in rows]),
                       'Storage quota update from SAM:\n' + '\n'.join(lines)):
                rd['comments'] += 1
                done.extend(rows)
            else:
                failures += 1
                blocked |= {r.account_id for r, _ in rows}
        if done:
            with status_factory() as s:
                for row, why in done:
                    live = s.get(QuotaDriftItem, row.quota_drift_item_id)
                    live.status, live.resolution, live.resolved_at = 'resolved', why, ctx.now
                s.commit()
        plan.file = [i for i in plan.file if i.account_id not in blocked]

        if not plan.file:
            continue
        if day_key:
            context = digest_context(res.resource_name, report, plan.file, plan.prior,
                                     addendum=True)
            text = notifier.preview(message(res, None, f'addendum to {day_key}', context)).text
            pairs = [(i.account_id, i.target_tib) for i in plan.file]
            if not comment(res, day_key, added_key(res.resource_id, day_key, pairs), text):
                failures += 1
                continue
            with status_factory() as s:
                s.add_all(QuotaDriftItem(
                    resource=res.resource_name, account_id=i.account_id, projcode=i.projcode,
                    facility=i.facility, category=i.category, shape=i.shape, sam_tib=i.sam_tib,
                    quota_tib=i.quota_tib, target_tib=i.target_tib, status='filed',
                    ticket_key=day_key, prior_ticket_key=plan.prior.get(i.account_id),
                    first_seen=ctx.now, last_seen=ctx.now, filed_at=ctx.now) for i in plan.file)
                s.commit()
            rd['added_to'] = day_key
            continue
        handle = ticket_handle(res.resource_id, today)
        with status_factory() as s:
            rows = [QuotaDriftItem(
                resource=res.resource_name, account_id=i.account_id, projcode=i.projcode,
                facility=i.facility, category=i.category, shape=i.shape, sam_tib=i.sam_tib,
                quota_tib=i.quota_tib, target_tib=i.target_tib, status='pending',
                ticket_key=handle, prior_ticket_key=plan.prior.get(i.account_id),
                first_seen=ctx.now, last_seen=ctx.now) for i in plan.file]
            s.add_all(rows)
            s.commit()
            ids = [r.quota_drift_item_id for r in rows]
        subject = _summary(res.resource_name, len(plan.file), handle)
        filed = message(res, open_key(res.resource_id, today), subject,
                        digest_context(res.resource_name, report, plan.file, plan.prior))
        filing = file_once(
            provider, ledger, filed, handle=handle, render=lambda m=filed: notifier.preview(m),
            draft=lambda rendered, m=filed: TicketDraft(
                handle=handle, summary=m.subject, body=rendered.text, kind=STORAGE_QUOTA_KIND),
            target=LinkTarget(ENTITY_TYPE, res.resource_id, OPERATOR),
            session_factory=sam_factory, label=f'{res.resource_name} digest')
        with status_factory() as s:
            live = s.query(QuotaDriftItem).filter(
                QuotaDriftItem.quota_drift_item_id.in_(ids)).all()
            if filing.ok and filing.ref is not None:
                for row in live:
                    row.ticket_key, row.status, row.filed_at = filing.ref.key, 'filed', ctx.now
                rd['filed'] = filing.ref.key
            else:
                for row in live:
                    s.delete(row)
                rd['filed'] = None
                rd['filing'] = filing.status
                if not filing.ok:
                    failures += 1
                    rd['error'] = str(filing.error)
            s.commit()

    # A ticket whose every item is resolved may close; keyed on how many it has held, so
    # an addendum re-arms it. After filing, so a ticket gaining items this run stays open.
    for res, closed in [(w[0], w[5]) for w in work]:
        with status_factory() as s:
            rows = s.query(QuotaDriftItem.ticket_key, QuotaDriftItem.status).filter(
                QuotaDriftItem.resource == res.resource_name,
                QuotaDriftItem.ticket_key.isnot(None)).all()
        held: Dict[str, int] = {}
        live = set()
        for key, status in rows:
            held[key] = held.get(key, 0) + 1
            if status != 'resolved':
                live.add(key)
        due = {complete_key(res.resource_id, t, n): t for t, n in held.items()
               if t not in live and t not in closed}
        for key in sorted(set(due) - set(ledger.already_sent_many(due))):
            if comment(res, due[key], key,
                       'All items on this ticket are complete in SAM; it may close.'):
                detail['resources'][res.resource_name]['comments'] += 1
            else:
                failures += 1

    return TaskResult(detail=detail, partial_failures=failures, message='; '.join(
        f'{n}: {_skipped(r)}' if _skipped(r) else
        (f"{n}: added {r['file']} items to {r['added_to']}, " if r.get('added_to') else
         f"{n}: filed {r.get('filed') or 'nothing'} ({r['file']} items), ") +
        f"{len(r['resolve'])} resolved, {r.get('comments', 0)} comments"
        for n, r in detail['resources'].items()) + f' through {provider.name}')
