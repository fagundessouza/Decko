"""marca de quando o dono foi avisado do pedido de contato

O lead cai no banco e ninguem fica sabendo: a pagina promete "a gente entra em contato" e
isso dependia de alguem lembrar de abrir a tela. O aviso automatico precisa de uma marca
no proprio lead, porque sem ela um timer de cinco em cinco minutos reavisa o mesmo pedido
para sempre.

`avisado_em` e nulo para todo lead que ja existe. O primeiro aviso vai falar deles, o que
e o comportamento certo: sao exatamente os pedidos que ninguem viu.

Revision ID: 5e1a8c37d9b4
Revises: a7d3f9c21e85
Create Date: 2026-12-22 20:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5e1a8c37d9b4"
down_revision: str | None = "a7d3f9c21e85"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# `core_lead` nao herda `TenantMixin` e nao tem RLS — um lead ainda nao e empresa nenhuma
# (ADR 0021). Por isso esta migracao nao precisa suspender FORCE ROW LEVEL SECURITY, ao
# contrario da anterior.


def upgrade() -> None:
    op.add_column(
        "core_lead",
        sa.Column("avisado_em", sa.DateTime(timezone=True), nullable=True),
    )
    # O timer busca por `avisado_em IS NULL`, e so isso. O indice parcial pesa o tamanho
    # das linhas nao avisadas, que e perto de zero quase sempre, em vez do da tabela
    # inteira, que so cresce.
    op.create_index(
        "ix_core_lead_a_avisar",
        "core_lead",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("avisado_em IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_core_lead_a_avisar", table_name="core_lead")
    op.drop_column("core_lead", "avisado_em")
