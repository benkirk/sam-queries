"""`sam-admin storage drift`: every drift item from the latest quota report, by state."""

import json
from datetime import datetime
from typing import Optional

from cli.core.base import BaseCommand
from cli.core.utils import EXIT_ERROR
from cli.storage import builders, display


class StorageDriftCommand(BaseCommand):
    """Read-only. Reports from the status DB by default, or one report file (``--report``)."""

    def execute(self, *, resource: Optional[str] = None, facilities=(), states=(),
                report_path: Optional[str] = None) -> int:
        from sam.queries import storage_drift as sd
        facilities = {f.upper() for f in facilities}
        states = set(states)
        try:
            if report_path:
                with open(report_path) as fh:
                    body = json.load(fh)
                sources = [(body.get('resource'), body.get('source_key') or report_path, body, {})]
            else:
                sources = self._stored(sd.TRUSTED_SOURCES, resource)
            out = []
            for name, source, body, tickets in sources:
                if resource and name != resource:
                    continue
                if body is None:
                    out.append({'resource': name, 'source': source, 'missing': True})
                    continue
                items = [i for i in sd.derive(self.session, body, now=datetime.now())
                         if (not facilities or (i.facility or '').upper() in facilities)
                         and (not states or i.state in states)]
                out.append(builders.resource_entry(name, source, body, items, tickets,
                                                   today=datetime.now().date()))
        except (OSError, ValueError) as exc:
            self.ctx.stderr_console.print(f'Error: {exc}', style='bold red')
            return EXIT_ERROR
        except Exception as e:  # noqa: BLE001
            return self.handle_exception(e)
        return self.emit(builders.build_drift(out, facilities=facilities, states=states),
                         display.display_drift)

    def _stored(self, trusted: dict, only: Optional[str]):
        """(resource, source, body or None, {account_id: open ticket key}) per trusted source."""
        from sqlalchemy.orm import Session

        from system_status.models.quota import QuotaDriftItem
        from system_status.queries.quota_reports import latest_report, report_body
        from system_status.session import create_status_engine
        engine, _ = create_status_engine()
        with Session(engine) as s:
            out = []
            for name, source in trusted.items():
                if only and name != only:
                    continue
                row = latest_report(s, name, source)
                tickets = {r.account_id: r.ticket_key for r in s.query(QuotaDriftItem).filter(
                    QuotaDriftItem.resource == name, QuotaDriftItem.status == 'filed')}
                out.append((name, source, report_body(row) if row else None, tickets))
            return out
