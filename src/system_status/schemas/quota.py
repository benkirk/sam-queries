"""Validation for an uploaded ``quota_reconcile`` report (``POST /api/v1/status/quota-reconcile``)."""

from marshmallow import INCLUDE, Schema, fields, validate


class QuotaReportUploadSchema(Schema):
    """The report's header fields; the categories and any other keys pass through untouched."""

    class Meta:
        unknown = INCLUDE

    kind = fields.String(required=True, validate=validate.Equal('quota_reconcile'))
    resource = fields.String(required=True, validate=validate.Length(min=1, max=64))
    source_key = fields.String(required=True, validate=validate.Length(min=1, max=32))
    snapshot_date = fields.NaiveDateTime(required=True)
    generated_at = fields.NaiveDateTime(load_default=None)
    counts = fields.Dict(keys=fields.String(), values=fields.Integer(), required=True)
    categories = fields.Dict(keys=fields.String(), values=fields.List(fields.Raw()),
                             required=True)
