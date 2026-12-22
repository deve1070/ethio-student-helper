"""quiz question kind and verification code

Revision ID: a9b8c7d6e5f4
Revises: e7f8a9b0c1d2
Create Date: 2026-12-22 12:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9b8c7d6e5f4'
down_revision: Union[str, None] = 'e7f8a9b0c1d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Additive: every existing question becomes a concept question through the server default.
    op.add_column('quiz_questions', sa.Column('kind', sa.String(), nullable=False, server_default='concept'))
    op.add_column('quiz_questions', sa.Column('verification_code', sa.Text(), nullable=True))
    op.create_check_constraint('ck_quiz_kind', 'quiz_questions', "kind IN ('concept','problem')")


def downgrade() -> None:
    op.drop_constraint('ck_quiz_kind', 'quiz_questions', type_='check')
    op.drop_column('quiz_questions', 'verification_code')
    op.drop_column('quiz_questions', 'kind')
