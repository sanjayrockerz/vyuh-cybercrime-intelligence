"""evidence exports

Revision ID: d2b8f1e5a002
Revises: c1a7e0d4f001
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = 'd2b8f1e5a002'
down_revision: Union[str, None] = 'c1a7e0d4f001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'evidence_exports',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('case_id', sa.String(36), sa.ForeignKey('cases.id', ondelete='CASCADE'), nullable=False),
        sa.Column('export_format', sa.String(16), nullable=False),
        sa.Column('filename', sa.String(256), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('exported_by_id', sa.String(36), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('exported_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('evidence_exports')
