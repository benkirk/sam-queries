"""``GET /api/v1/storage/actions``: the storage quota work SAM wants HSG to do.

The read the ``storage_quota_tickets`` task and ``sam-admin storage drift`` share
(``storage_drift.load_resource``), shaped by ``build_actions``. No response cache: a cached
copy would serve stale ticket keys. Contract: ``docs/apis/STORAGE_ACTIONS_API.md``.
"""
from datetime import datetime

from flask import Blueprint, jsonify, request

from sam.schemas.storage_actions import StorageActionsSchema
from webapp.api.helpers import register_error_handlers
from webapp.extensions import db
from webapp.utils.api_auth import login_or_token_required
from webapp.utils.rbac import Permission

bp = Blueprint('api_storage', __name__)
register_error_handlers(bp)

_schema = StorageActionsSchema()
# `facilities` is an alias: the response key is plural, so callers guess it.
PARAMETERS = ('resource', 'facility', 'facilities')


@bp.route('/actions', methods=['GET'])
@login_or_token_required(Permission.VIEW_STORAGE_ACTIONS)
def get_actions():
    """Per trusted resource: report age, usable, counts, actions and the hidden list."""
    from sam.queries import storage_drift as sd
    unknown = sorted(set(request.args) - set(PARAMETERS))
    if unknown:
        return jsonify({'error': f'Unknown query parameter(s): {", ".join(unknown)}',
                        'parameters': list(PARAMETERS)}), 400
    resource = request.args.get('resource')
    if resource is not None and resource not in sd.TRUSTED_SOURCES:
        return jsonify({'error': f'Unknown resource {resource!r}',
                        'resources': sorted(sd.TRUSTED_SOURCES)}), 400
    asked = {f.strip().upper()
             for v in request.args.getlist('facility') + request.args.getlist('facilities')
             for f in v.split(',') if f.strip()}
    if 'ALL' in asked:
        facilities, source = frozenset(), 'all'
    elif asked:
        facilities, source = frozenset(asked), 'request'
    else:
        facilities, source = sd.automation_facilities(), 'default'
    now = datetime.now()
    # One Flask-SQLAlchemy session serves both: it routes the quota models to the status bind.
    drifts = sd.load_all(db.session, db.session, now=now, only=resource)
    return jsonify(_schema.dump(sd.build_actions(drifts, facilities, facility_source=source,
                                                 now=now)))
