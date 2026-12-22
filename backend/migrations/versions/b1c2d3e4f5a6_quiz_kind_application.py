"""quiz question kind: allow application

Revision ID: b1c2d3e4f5a6
Revises: a9b8c7d6e5f4
Create Date: 2026-12-22 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, None] = 'a9b8c7d6e5f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Widens the allowed values; no row changes.
    op.drop_constraint('ck_quiz_kind', 'quiz_questions', type_='check')
    op.create_check_constraint('ck_quiz_kind', 'quiz_questions', "kind IN ('concept','problem','application')")


def downgrade() -> None:
    op.drop_constraint('ck_quiz_kind', 'quiz_questions', type_='check')
    op.create_check_constraint('ck_quiz_kind', 'quiz_questions', "kind IN ('concept','problem')")
