"""``GET /api/v1/storage/actions``: dumps ``storage_drift.build_actions()``.

The field list is the wire contract (``docs/apis/STORAGE_ACTIONS_API.md``); a gate test
pins each level to ``build_actions()``' keys, so a new key fails until it is declared here.
One action schema serves all five actions; a field an action does not use is ``null``.
"""

from marshmallow import Schema, fields


class StorageFilesetSchema(Schema):
    path = fields.String(allow_none=True)
    projcode = fields.String(allow_none=True)
    limit_tib = fields.Float(allow_none=True)


class StorageActionSchema(Schema):
    action = fields.String()
    resource = fields.String()
    projcode = fields.String()
    facility = fields.String(allow_none=True)
    lead = fields.String(allow_none=True)
    target_tib = fields.Float(allow_none=True)
    current_tib = fields.Float(allow_none=True)
    usage_tib = fields.Float(allow_none=True)
    files = fields.Integer(allow_none=True)
    filesets = fields.List(fields.Nested(StorageFilesetSchema))
    changed = fields.String(allow_none=True)
    comment = fields.String(allow_none=True)
    allocation_end = fields.String(allow_none=True)
    days_since_end = fields.Integer(allow_none=True)
    hidden_on = fields.String(allow_none=True)
    expired_dirs = fields.List(fields.String(), allow_none=True)
    ticket = fields.String(allow_none=True)
    prior_ticket = fields.String(allow_none=True)


class StorageHiddenSchema(Schema):
    resource = fields.String()
    projcode = fields.String()
    facility = fields.String(allow_none=True)
    path = fields.String(allow_none=True)
    hidden_on = fields.String(allow_none=True)
    expired_dirs = fields.List(fields.String(), allow_none=True)
    current_tib = fields.Float(allow_none=True)
    usage_tib = fields.Float(allow_none=True)
    files = fields.Integer(allow_none=True)
    allocation_end = fields.String(allow_none=True)
    days_since_end = fields.Integer(allow_none=True)


class StorageExpiryProbeSchema(Schema):
    prefix = fields.String()
    probed = fields.Integer()
    unreadable = fields.Integer()


class StorageResourceSchema(Schema):
    resource = fields.String()
    source = fields.String(allow_none=True)
    snapshot_date = fields.String(allow_none=True)
    generated_at = fields.String(allow_none=True)
    age_days = fields.Integer(allow_none=True)
    usable = fields.Boolean()
    reason = fields.String(allow_none=True)
    expiry_probe = fields.Nested(StorageExpiryProbeSchema, allow_none=True)
    counts = fields.Dict(keys=fields.String(), values=fields.Integer())
    actions = fields.List(fields.Nested(StorageActionSchema))
    hidden = fields.List(fields.Nested(StorageHiddenSchema))


class StorageActionsSchema(Schema):
    kind = fields.String()
    as_of = fields.String()
    facilities = fields.List(fields.String())
    facility_source = fields.String()
    resources = fields.List(fields.Nested(StorageResourceSchema))
