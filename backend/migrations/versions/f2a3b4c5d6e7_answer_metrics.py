"""answer_metrics: content-free quality metrics for AI answers

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-09 23:30:00.000000

One row per /v1/explain or /v1/exam/solve answer. No question text, answer text or user id.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f2a3b4c5d6e7'
down_revision: Union[str, None] = 'e1f2a3b4c5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'answer_metrics',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.Column('endpoint', sa.String(length=32), nullable=False),
        sa.Column('grade', sa.SmallInteger(), nullable=True),
        sa.Column('subject', sa.String(length=64), nullable=True),
        sa.Column('outcome', sa.String(length=32), nullable=False),
        sa.Column('verification_status', sa.String(length=16), nullable=True),
        sa.Column('research_attempts', sa.SmallInteger(), nullable=True),
        sa.Column('documents_retrieved', sa.SmallInteger(), nullable=True),
        sa.Column('citations', sa.SmallInteger(), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('answer_model', sa.String(length=64), nullable=True),
        sa.Column('verifier_model', sa.String(length=64), nullable=True),
    )
    op.create_index('ix_answer_metrics_created_at', 'answer_metrics', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_answer_metrics_created_at', table_name='answer_metrics')
    op.drop_table('answer_metrics')
