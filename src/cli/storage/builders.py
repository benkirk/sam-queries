"""Dict shapes for the storage commands. No Rich, no I/O."""


def build_drift(resources: list[dict], *, facilities, states) -> dict:
    return {'kind': 'storage_drift', 'facilities': sorted(facilities), 'states': sorted(states),
            'resources': resources}


def resource_entry(name: str, source: str, report: dict, items, tickets: dict) -> dict:
    from sam.queries.storage_drift import summarize
    rows = []
    for i in items:
        row = i.as_dict()
        row['ticket'] = tickets.get(i.account_id)
        rows.append(row)
    return {'resource': name, 'source': source, 'snapshot_date': report.get('snapshot_date'),
            'generated_at': report.get('generated_at'), 'counts': summarize(items), 'items': rows}
