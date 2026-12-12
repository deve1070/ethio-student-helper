"""drop exam_question_submissions: student question text is no longer stored

Revision ID: e1f2a3b4c5d6
Revises: a3b4c5d6e7f8
Create Date: 2026-12-09 23:00:00.000000

The table kept every /v1/exam/solve question with the student's id. The product decision is to store
no student questions, so the route stopped writing it and the table is dropped. Downgrade recreates
it empty; rows dropped by upgrade are not restored.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'e1f2a3b4c5d6'
down_revision: Union[str, None] = 'a3b4c5d6e7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table('exam_question_submissions')


def downgrade() -> None:
    op.create_table(
        'exam_question_submissions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('submitted_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('grade', sa.SmallInteger(), nullable=True),
        sa.Column('subject', sa.String(), nullable=True),
        sa.Column('exam_year', sa.SmallInteger(), nullable=True),
        sa.Column('raw_text', sa.Text(), nullable=True),
        sa.Column('image_path', sa.String(), nullable=True),
        sa.Column('matched_question_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
