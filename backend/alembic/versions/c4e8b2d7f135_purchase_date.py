"""transactions.purchase_date: compra no crédito

Revision ID: c4e8b2d7f135
Revises: a8d3f5c1b9e7
Create Date: 2026-12-22

CR-1 em `docs/credito.md`. Só schema, aditivo: uma coluna nula. Nenhuma linha
existente muda (nula = débito) e o código anterior a ignora, então pode ser
aplicada antes do deploy. Não pede `-x owner_email`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e8b2d7f135"
down_revision: Union[str, Sequence[str], None] = "a8d3f5c1b9e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.add_column(sa.Column("purchase_date", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.drop_column("purchase_date")
