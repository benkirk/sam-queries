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
        now = datetime.now()
        try:
            if report_path:
                with open(report_path) as fh:
                    body = json.load(fh)
                if resource and body.get('resource') != resource:
                    raise ValueError(f"the report is for {body.get('resource')}, not {resource}")
                drifts = [sd.drift_from_body(self.session, body, now=now,
                                             source=body.get('source_key') or report_path)]
            else:
                drifts = self._stored(now, resource)
            out = []
            for d in drifts:
                if d.body is None:
                    out.append({'resource': d.resource, 'source': d.source, 'missing': True})
                    continue
                items = [i for i in d.items
                         if (not facilities or (i.facility or '').upper() in facilities)
                         and (not states or i.state in states)]
                out.append(builders.resource_entry(d.resource, d.source, d.status, items,
                                                   d.plan.tickets))
        except (OSError, ValueError) as exc:
            self.ctx.stderr_console.print(f'Error: {exc}', style='bold red')
            return EXIT_ERROR
        except Exception as e:  # noqa: BLE001
            return self.handle_exception(e)
        return self.emit(builders.build_drift(out, facilities=facilities, states=states),
                         display.display_drift)

    def _stored(self, now: datetime, only: Optional[str]):
        """One :class:`~sam.queries.storage_drift.ResourceDrift` per trusted source."""
        from sqlalchemy.orm import Session

        from sam.queries.storage_drift import load_all
        from system_status.session import create_status_engine
        engine, _ = create_status_engine()
        with Session(engine) as s:
            return load_all(self.session, s, now=now, only=only)
