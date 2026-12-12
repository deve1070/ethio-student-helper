"""esslce_questions.figure_page: the printed page that holds a question's figure, when it is not the question's own page

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-12-12 06:00:00.000000

A map or table is often printed once on one page while the questions about it continue on the next page. A question
that needs its figure is served the photo of figure_page, or of its own printed_page when figure_page is NULL. Adds one
nullable column; nothing existing changes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c5d6e7f8a9b0'
down_revision: Union[str, None] = 'b4c5d6e7f8a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('esslce_questions', sa.Column('figure_page', sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column('esslce_questions', 'figure_page')
