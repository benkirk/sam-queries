"""Dict shapes for the storage commands. No Rich, no I/O."""


def build_drift(resources: list[dict], *, facilities, states) -> dict:
    return {'kind': 'storage_drift', 'facilities': sorted(facilities), 'states': sorted(states),
            'resources': resources}


def resource_entry(name: str, source: str, status, items, tickets: dict) -> dict:
    """``filtered`` and ``stale`` say what the ticket task would refuse this report for."""
    from sam.queries.storage_drift import TICKETED, summarize
    rows = []
    for i in items:
        row = i.as_dict()
        # A restore row carries the covering account, whose digest ticket never asks for it.
        row['ticket'] = tickets.get(i.account_id) if i.category in TICKETED else None
        rows.append(row)
    return {'resource': name, 'source': source, 'snapshot_date': status.snapshot_date,
            'generated_at': status.generated_at, 'filtered': status.filtered,
            'age_days': status.age_days, 'stale': status.stale,
            'counts': summarize(items), 'items': rows}
