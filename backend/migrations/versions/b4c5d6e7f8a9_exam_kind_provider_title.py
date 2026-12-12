"""esslce_papers: exam_kind, provider, form, title and sibling_booklets, for EAES pilot exams and model exams

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-12-11 22:00:00.000000

Every existing paper is a national paper: exam_kind defaults to 'national', provider and form to ''. title is filled from
exams.identity.paper_title for every existing row before it becomes NOT NULL. The unique key gains exam_kind,
provider and form (a pilot booklet code: pilot booklets trial different items), so a model exam can share subject and year with the national paper. Nothing is dropped except the old
unique constraint, which is replaced.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b4c5d6e7f8a9'
down_revision: Union[str, None] = 'a3b4c5d6e7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_KEY = ['subject', 'stream', 'year_ec', 'round', 'region', 'delivery_mode']
NEW_KEY = ['subject', 'stream', 'year_ec', 'exam_kind', 'provider', 'form', 'round', 'region', 'delivery_mode']


def upgrade() -> None:
    from exams.identity import paper_title

    op.add_column('esslce_papers', sa.Column('exam_kind', sa.String(16), nullable=False, server_default='national'))
    op.add_column('esslce_papers', sa.Column('provider', sa.String(32), nullable=False, server_default=''))
    op.add_column('esslce_papers', sa.Column('form', sa.String(16), nullable=False, server_default=''))
    op.add_column('esslce_papers', sa.Column('title', sa.String(200), nullable=True))
    op.add_column('esslce_papers', sa.Column('sibling_booklets', sa.JSON(), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text(
        'SELECT id, subject, stream, year_ec, exam_kind, provider, form, round, region, delivery_mode FROM esslce_papers'
    )).mappings().all()
    for r in rows:
        conn.execute(sa.text('UPDATE esslce_papers SET title = :t WHERE id = :id'),
                     {'t': paper_title(dict(r)), 'id': r['id']})
    op.alter_column('esslce_papers', 'title', nullable=False)

    op.drop_constraint('uq_exam_paper', 'esslce_papers', type_='unique')
    op.create_unique_constraint('uq_exam_paper', 'esslce_papers', NEW_KEY)


def downgrade() -> None:
    op.drop_constraint('uq_exam_paper', 'esslce_papers', type_='unique')
    op.create_unique_constraint('uq_exam_paper', 'esslce_papers', OLD_KEY)
    op.drop_column('esslce_papers', 'sibling_booklets')
    op.drop_column('esslce_papers', 'title')
    op.drop_column('esslce_papers', 'form')
    op.drop_column('esslce_papers', 'provider')
    op.drop_column('esslce_papers', 'exam_kind')
