"""engagements

Revision ID: c1a7e0d4f001
Revises: b0863b1d4e87
"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = 'c1a7e0d4f001'
down_revision: Union[str, None] = 'b0863b1d4e87'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'engagements',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('case_id', sa.String(36), sa.ForeignKey('cases.id', ondelete='CASCADE'), nullable=False),
        sa.Column('conversation_id', sa.String(36), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('objective', sa.Text(), nullable=False),
        sa.Column('persona', sa.Text(), nullable=False),
        sa.Column('allowed_topics', sa.JSON(), nullable=False),
        sa.Column('max_autonomous_replies', sa.Integer(), nullable=False),
        sa.Column('replies_sent', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('status_reason', sa.Text(), nullable=True),
        sa.Column('created_by_id', sa.String(36), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('approved_by_id', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('takeover_by_id', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('engagements')
