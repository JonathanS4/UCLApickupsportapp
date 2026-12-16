"""add host token to games

Revision ID: c41d9a7e2b10
Revises: b86f662e4862
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c41d9a7e2b10'
down_revision: Union[str, Sequence[str], None] = 'b86f662e4862'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('games', schema=None) as batch_op:
        batch_op.add_column(sa.Column('hosttokenhash', sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('games', schema=None) as batch_op:
        batch_op.drop_column('hosttokenhash')
