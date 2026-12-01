"""Store and read uploaded ``quota_reconcile`` reports (``quota_report``).

One row per (resource, source_key, snapshot date): a re-upload of the same
snapshot, such as a lane rerun, replaces the stored body.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from system_status.models.quota import QuotaDriftItem, QuotaReport
from system_status.timeutil import utcnow_naive


def upsert_report(session: Session, header: dict[str, Any],
                  body: dict[str, Any]) -> tuple[QuotaReport, bool]:
    """Insert or replace one report; ``header`` is the validated upload. Returns (row, created)."""
    report_date = header['snapshot_date'].date()
    row = session.query(QuotaReport).filter(
        QuotaReport.resource == header['resource'],
        QuotaReport.source_key == header['source_key'],
        QuotaReport.report_date == report_date,
    ).one_or_none()
    created = row is None
    if created:
        row = QuotaReport(resource=header['resource'], source_key=header['source_key'],
                          report_date=report_date)
        session.add(row)
    row.timestamp = utcnow_naive()
    row.snapshot_date = header['snapshot_date']
    row.generated_at = header.get('generated_at')
    row.counts = json.dumps(header['counts'], sort_keys=True)
    row.body = json.dumps(body, sort_keys=True)
    session.flush()
    return row, created


def latest_report(session: Session, resource: str, source_key: str) -> Optional[QuotaReport]:
    """The newest stored report for one resource and source, by snapshot date."""
    return (
        session.query(QuotaReport)
        .filter(QuotaReport.resource == resource, QuotaReport.source_key == source_key)
        .order_by(QuotaReport.report_date.desc(), QuotaReport.timestamp.desc())
        .first()
    )


def report_body(row: QuotaReport) -> dict[str, Any]:
    return json.loads(row.body)


def open_drift_rows(session: Session, resource: str) -> list[QuotaDriftItem]:
    """One resource's drift items still on a ticket or mid-filing (``pending``, ``filed``)."""
    return (session.query(QuotaDriftItem)
            .filter(QuotaDriftItem.resource == resource,
                    QuotaDriftItem.status.in_(('pending', 'filed')))
            .order_by(QuotaDriftItem.quota_drift_item_id).all())


#: A resolved row older than this names no prior ticket: a close that lagged the quota fix
#: is terminal, so an unbounded read would cite a completed ticket against a later ask.
PRIOR_DAYS = 7


def prior_tickets(session: Session, resource: str,
                  now: Optional[datetime] = None) -> dict[int, str]:
    """``{account_id: ticket}`` where an account's latest row resolved in the last
    :data:`PRIOR_DAYS` was superseded or its ticket closed: "asked before on" across days."""
    since = (now or utcnow_naive()) - timedelta(days=PRIOR_DAYS)
    rows = (session.query(QuotaDriftItem.account_id, QuotaDriftItem.ticket_key,
                          QuotaDriftItem.resolution)
            .filter(QuotaDriftItem.resource == resource, QuotaDriftItem.status == 'resolved',
                    QuotaDriftItem.resolved_at >= since)
            .order_by(QuotaDriftItem.resolved_at, QuotaDriftItem.quota_drift_item_id).all())
    latest = {account_id: (key, why) for account_id, key, why in rows}
    return {a: key for a, (key, why) in latest.items()
            if key and why in ('superseded', 'ticket_closed')}
