"""Rich output for the storage commands; dict input only."""

from datetime import datetime

from rich import box
from rich.table import Table

from cli.core.context import Context
from cli.core.output import print_table
from sam import fmt
from sam.queries.storage_drift import STALE_DAYS

_ORDER = ('ticket', 'hidden_active', 'changed', 'review', 'in_grace', 'past_grace', 'hidden')


def _day(iso) -> str:
    return fmt.date_str(datetime.fromisoformat(iso) if iso else None)


def display_drift(ctx: Context, data: dict) -> None:
    """Per resource: counts by state and facility, then the items."""
    for r in data['resources']:
        if r.get('missing'):
            ctx.console.print(f"\n[bold]{r['resource']}[/]: no stored {r['source']} report")
            continue
        ctx.console.print(f"\n[bold]{r['resource']}[/] ({r['source']}, quotas read "
                          f"{_day(r['snapshot_date'])})")
        if r['filtered']:
            scope = ', '.join(r['filtered']['facilities'] + r['filtered']['projects'])
            ctx.console.print(f'[bold yellow]Filtered report ({scope}): projects outside it are '
                              'absent, and the ticket task refuses it.[/]')
        if r['stale']:
            age = 'of unknown age' if r['age_days'] is None else f"{r['age_days']} days old"
            ctx.console.print(f'[bold yellow]Report {age}: the ticket task refuses one older than '
                              f'{STALE_DAYS} days.[/]')
        counts = Table(box=box.SIMPLE, title='Items by state and facility', title_justify='left')
        counts.add_column('State', style='cyan')
        counts.add_column('Facilities')
        counts.add_column('Total', justify='right')
        for state in sorted(r['counts'], key=lambda s: _ORDER.index(s) if s in _ORDER else 99):
            by_fac = r['counts'][state]
            counts.add_row(state, ', '.join(f'{f} {n}' for f, n in sorted(by_fac.items())),
                           fmt.number(sum(by_fac.values())))
        print_table(ctx.console, counts)
        items = [i for i in r['items'] if i['category'] != 'quota_after_expiry' or ctx.verbose]
        if not items:
            continue
        table = Table(box=box.SIMPLE)
        for col, kw in (('Project', {}), ('Facility', {}), ('State', {'style': 'cyan'}),
                        ('Category', {}), ('Shape', {}), ('SAM TiB', {'justify': 'right'}),
                        ('Quota TiB', {'justify': 'right'}), ('Since', {}), ('Ticket', {})):
            table.add_column(col, **kw)
        for i in sorted(items, key=lambda i: (_ORDER.index(i['state']) if i['state'] in _ORDER
                                              else 99, i['facility'] or '', i['projcode'])):
            since = (_day(i['held_since']) if i['held_since'] else
                     f"ended {_day(i['last_end_date'])}" if i['last_end_date'] else '—')
            if i.get('hidden_on'):
                hid = f"hidden {_day(i['hidden_on'])}"
                since = hid if since == '—' else f'{since}, {hid}'
            table.add_row(i['projcode'], i['facility'] or '—', i['state'], i['category'],
                          i['shape'] or '—', fmt.amount(i['target_tib']), fmt.amount(i['quota_tib']),
                          since,
                          i['ticket'] or '—')
        print_table(ctx.console, table)
    if not ctx.verbose:
        ctx.console.print('[dim]Quotas past allocation end are counted above; --verbose lists them.[/]')
