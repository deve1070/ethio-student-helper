"""password_reset_codes.sent_via and .attempts: the channels a reset code reached, and wrong guesses against it

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-12-12 12:00:00.000000

Password-reset codes now go to the account's email as well as its linked Telegram chat. sent_via records which
channels a code actually reached, so a repeated request within a couple of minutes can say where the code already
went without sending another. attempts counts wrong guesses; a code is spent after PASSWORD_RESET_MAX_ATTEMPTS.
Adds two columns; existing rows get NULL and 0.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'd6e7f8a9b0c1'
down_revision: Union[str, None] = 'c5d6e7f8a9b0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('password_reset_codes', sa.Column('sent_via', postgresql.ARRAY(sa.String()), nullable=True))
    op.add_column('password_reset_codes', sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('password_reset_codes', 'attempts')
    op.drop_column('password_reset_codes', 'sent_via')
