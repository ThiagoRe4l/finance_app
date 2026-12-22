"""notifications: notification_preferences e push_subscriptions

Revision ID: d9f3a6b1c842
Revises: c4e8b2d7f135
Create Date: 2026-12-22

N-2 em `docs/pwa-notificacoes.md`. Só schema, aditivo: duas tabelas novas. Nenhuma
tabela existente muda e o código anterior as ignora, então pode ser aplicada antes
do deploy. Não pede `-x owner_email`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9f3a6b1c842"
down_revision: Union[str, Sequence[str], None] = "c4e8b2d7f135"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("month_end", sa.Boolean(), nullable=False),
        sa.Column("closing_day", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "closing_day BETWEEN 1 AND 31", name="ck_notification_preferences_closing_day"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"],
            name="fk_notification_preferences_owner_id_users", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", name="uq_notification_preferences_owner_id"),
    )
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(length=2048), nullable=False),
        sa.Column("p256dh", sa.String(length=100), nullable=False),
        sa.Column("auth", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sent_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"],
            name="fk_push_subscriptions_owner_id_users", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint", name="uq_push_subscriptions_endpoint"),
    )
    op.create_index("ix_push_subscriptions_owner_id", "push_subscriptions", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_push_subscriptions_owner_id", table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
    op.drop_table("notification_preferences")
