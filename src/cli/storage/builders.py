"""Dict shapes for the storage commands. No Rich, no I/O."""

from datetime import date, datetime


def build_drift(resources: list[dict], *, facilities, states) -> dict:
    return {'kind': 'storage_drift', 'facilities': sorted(facilities), 'states': sorted(states),
            'resources': resources}


def resource_entry(name: str, source: str, report: dict, items, tickets: dict, *,
                   today: date) -> dict:
    """``filtered`` and ``stale`` say what the ticket task would refuse this report for."""
    from sam.queries.storage_drift import summarize
    from scheduling.tasks.storage_quota_tickets import STALE_DAYS
    rows = []
    for i in items:
        row = i.as_dict()
        row['ticket'] = tickets.get(i.account_id)
        rows.append(row)
    snap = report.get('snapshot_date')
    age = (today - datetime.fromisoformat(snap).date()).days if snap else None
    return {'resource': name, 'source': source, 'snapshot_date': snap,
            'generated_at': report.get('generated_at'),
            'filtered': {'facilities': report.get('facilities') or [],
                         'projects': report.get('projects') or []}
            if report.get('facilities') or report.get('projects') else None,
            'age_days': age, 'stale': age is None or age > STALE_DAYS,
            'counts': summarize(items), 'items': rows}
