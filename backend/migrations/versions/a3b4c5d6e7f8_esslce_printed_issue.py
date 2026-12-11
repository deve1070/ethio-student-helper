"""esslce_questions.printed_issue: key for printed questions with no correct option or several

Revision ID: a3b4c5d6e7f8
Revises: d0e1f2a3b4c5
Create Date: 2026-12-11 10:00:00.000000

Nullable JSON, NULL for every existing row; see exams/answer_key.py.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3b4c5d6e7f8'
down_revision: Union[str, None] = 'd0e1f2a3b4c5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('esslce_questions', sa.Column('printed_issue', sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column('esslce_questions', 'printed_issue')
