"""quota_report and quota_drift_item: storage quota reconcile reports and drift items.

Two new tables, nothing existing touched, so the downgrade is a clean DROP.
``quota_report.body`` is MEDIUMTEXT on MySQL because a report is about 420 KB.
``quota_report.timestamp`` and the drift-item stamps are naive UTC; ``snapshot_date``,
``report_date`` and ``generated_at`` are the lane's naive Mountain wall clock.

Revision ID: 0008_quota_report
Revises: 0007_user_last_seen
Create Date: 2026-11-30

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = '0008_quota_report'
down_revision: Union[str, Sequence[str], None] = '0007_user_last_seen'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('quota_drift_item',
    sa.Column('quota_drift_item_id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('resource', sa.String(length=64), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('projcode', sa.String(length=32), nullable=False),
    sa.Column('facility', sa.String(length=32), nullable=True),
    sa.Column('category', sa.String(length=32), nullable=False),
    sa.Column('shape', sa.String(length=16), nullable=True),
    sa.Column('sam_tib', sa.Double(), nullable=True),
    sa.Column('quota_tib', sa.Double(), nullable=True),
    sa.Column('target_tib', sa.Double(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('ticket_key', sa.String(length=32), nullable=True),
    sa.Column('prior_ticket_key', sa.String(length=32), nullable=True),
    sa.Column('first_seen', sa.DateTime(), nullable=False),
    sa.Column('filed_at', sa.DateTime(), nullable=True),
    sa.Column('last_seen', sa.DateTime(), nullable=False),
    sa.Column('resolved_at', sa.DateTime(), nullable=True),
    sa.Column('resolution', sa.String(length=16), nullable=True),
    sa.PrimaryKeyConstraint('quota_drift_item_id', name=op.f('pk_quota_drift_item'))
    )
    with op.batch_alter_table('quota_drift_item', schema=None) as batch_op:
        batch_op.create_index('ix_quota_drift_item_resource_account_id', ['resource', 'account_id'], unique=False)
        batch_op.create_index('ix_quota_drift_item_status', ['status'], unique=False)
        batch_op.create_index('ix_quota_drift_item_ticket_key', ['ticket_key'], unique=False)

    op.create_table('quota_report',
    sa.Column('quota_report_id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('resource', sa.String(length=64), nullable=False),
    sa.Column('source_key', sa.String(length=32), nullable=False),
    sa.Column('timestamp', sa.DateTime(), nullable=False),
    sa.Column('snapshot_date', sa.DateTime(), nullable=True),
    sa.Column('report_date', sa.Date(), nullable=False),
    sa.Column('generated_at', sa.DateTime(), nullable=True),
    sa.Column('counts', sa.Text(), nullable=False),
    sa.Column('body', sa.Text().with_variant(mysql.MEDIUMTEXT(), 'mysql'), nullable=False),
    sa.PrimaryKeyConstraint('quota_report_id', name=op.f('pk_quota_report')),
    sa.UniqueConstraint('resource', 'source_key', 'report_date', name='uq_quota_report_resource_source_key_report_date')
    )
    with op.batch_alter_table('quota_report', schema=None) as batch_op:
        batch_op.create_index('ix_quota_report_timestamp', ['timestamp'], unique=False)


def downgrade() -> None:
    # DROP TABLE takes its indexes with it (see 0003's downgrade).
    op.drop_table("quota_report")
    op.drop_table("quota_drift_item")
