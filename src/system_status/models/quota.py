"""Storage quota reconcile reports and the drift items filed from them.

``quota_report`` keeps one ``quota_reconcile`` report (the Casper lane's JSON) per
resource, source and snapshot date; a re-upload of the same snapshot replaces it.
``quota_drift_item`` tracks one ticketed drift (resource, SAM account, target TiB)
until the quota matches. ``account_id`` is SAM's id, held as a plain integer: no
status-side id ever goes into a SAM key. Clocks: ``timestamp`` and the drift-item
stamps are naive UTC (this bind's); ``snapshot_date``, ``report_date`` and
``generated_at`` are the lane's naive Mountain wall clock, as the report carries them.
Plan: ``docs/plans/STORAGE_QUOTA_DRIFT.md``.
"""

from sqlalchemy import Column, Date, DateTime, Double, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects import mysql

from ..base import SessionMixin, StatusBase

#: A Campaign_Store report is about 420 KB; plain ``Text`` is 64 KB on MySQL.
LongText = Text().with_variant(mysql.MEDIUMTEXT(), 'mysql')

#: ``pending`` is written before the filing call, ``filed`` once the key is stamped.
DRIFT_ITEM_STATUSES = ('pending', 'filed', 'resolved')


class QuotaReport(StatusBase, SessionMixin):
    """One uploaded ``quota_reconcile`` report."""
    __bind_key__ = "system_status"
    __tablename__ = "quota_report"

    __table_args__ = (
        UniqueConstraint("resource", "source_key", "report_date",
                         name="uq_quota_report_resource_source_key_report_date"),
        Index("ix_quota_report_timestamp", "timestamp"),
    )

    quota_report_id = Column(Integer, primary_key=True, autoincrement=True)
    resource = Column(String(64), nullable=False)
    #: The lane's source key, e.g. ``glade-json``: one resource can have several sources.
    source_key = Column(String(32), nullable=False)
    #: When SAMuel received it, naive UTC; retention prunes on this column.
    timestamp = Column(DateTime, nullable=False)
    #: When the quota source was produced, and its date (the upsert key); Mountain.
    snapshot_date = Column(DateTime)
    report_date = Column(Date, nullable=False)
    #: When the reconcile ran, from the report when it carries one.
    generated_at = Column(DateTime)
    #: JSON objects: the report's ``counts`` and the whole report as uploaded.
    counts = Column(Text, nullable=False)
    body = Column(LongText, nullable=False)

    def __str__(self):
        return f'{self.resource}/{self.source_key}@{self.report_date}'

    def __repr__(self):
        return (f'<QuotaReport(id={self.quota_report_id}, resource={self.resource!r}, '
                f'source={self.source_key!r}, date={self.report_date})>')


class QuotaDriftItem(StatusBase, SessionMixin):
    """One drift item on a ticket, from first sight to resolution."""
    __bind_key__ = "system_status"
    __tablename__ = "quota_drift_item"

    __table_args__ = (
        Index("ix_quota_drift_item_resource_account_id", "resource", "account_id"),
        Index("ix_quota_drift_item_ticket_key", "ticket_key"),
        Index("ix_quota_drift_item_status", "status"),
    )

    quota_drift_item_id = Column(Integer, primary_key=True, autoincrement=True)
    resource = Column(String(64), nullable=False)
    account_id = Column(Integer, nullable=False)
    projcode = Column(String(32), nullable=False)
    facility = Column(String(32))
    #: ``quota_mismatch`` or ``allocation_without_quota``.
    category = Column(String(32), nullable=False)
    #: ``single``, ``multi_fileset`` or ``subtree``.
    shape = Column(String(16))
    #: Double, not Float: MySQL's 4-byte FLOAT cannot hold 30.40 exactly, and target_tib keys the item.
    sam_tib = Column(Double)
    quota_tib = Column(Double)
    target_tib = Column(Double, nullable=False)
    #: One of :data:`DRIFT_ITEM_STATUSES`.
    status = Column(String(16), nullable=False)
    ticket_key = Column(String(32))
    #: The ticket an earlier row for this item was on, when that ticket closed unresolved.
    prior_ticket_key = Column(String(32))
    first_seen = Column(DateTime, nullable=False)
    filed_at = Column(DateTime)
    last_seen = Column(DateTime, nullable=False)
    resolved_at = Column(DateTime)
    #: ``matched``, ``cleared``, ``superseded`` or ``ticket_closed``.
    resolution = Column(String(16))

    def __str__(self):
        return f'{self.resource}/{self.projcode} -> {self.target_tib} TiB ({self.status})'

    def __repr__(self):
        return (f'<QuotaDriftItem(id={self.quota_drift_item_id}, {self.resource}/'
                f'{self.projcode} -> {self.target_tib} TiB, {self.status})>')
