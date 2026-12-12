"""merge the answer_metrics chain with the exam-kinds and password-reset chain

Revision ID: e7f8a9b0c1d2
Revises: f2a3b4c5d6e7, d6e7f8a9b0c1
Create Date: 2026-12-12 13:00:00.000000

Both chains start from a3b4c5d6e7f8: one drops exam_question_submissions and adds answer_metrics, the other adds
exam kinds, figure_page and the password-reset columns. They touch different tables, so the merge changes nothing.
"""
from typing import Sequence, Union


revision: str = 'e7f8a9b0c1d2'
down_revision: Union[str, Sequence[str], None] = ('f2a3b4c5d6e7', 'd6e7f8a9b0c1')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
