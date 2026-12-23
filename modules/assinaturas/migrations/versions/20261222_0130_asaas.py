"""Recebimento pelo Asaas: o vínculo e a trava de evento repetido.

Decisões e motivos: ``docs/adr/0030-recebimento-da-assinatura-pela-plataforma.md``.

**As duas tabelas novas não recebem RLS, e isso é deliberado** (decisão 3 do ADR). O webhook
do Asaas chega sem empresa, e ler uma tabela com FORCE ROW LEVEL SECURITY exige já saber qual
é a empresa. São tabelas da plataforma, como ``core_lead`` (ADR 0021), e guardam ponteiro \u2014
nunca valor, nome ou documento de assinante.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2a7c3d91e84"
down_revision: str | None = "c41d8a97b2e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _carimbo(nome: str) -> sa.Column:
    """Mesmo carimbo das outras tabelas do módulo.

    O padrão vem do **servidor**, e não do Python, porque o ``TimestampMixin`` declara
    ``server_default``: sem ele na migração, inserir a linha viola não-nulo.
    """
    return sa.Column(
        nome, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    # A assinatura passa a poder apontar para a do Asaas. Nulo é válido: assinatura cobrada
    # à mão continua existindo, e é o estado de todas elas hoje.
    op.add_column(
        "assinaturas_assinatura",
        sa.Column("asaas_subscription_id", sa.String(length=60), nullable=True),
    )

    op.create_table(
        "assinaturas_vinculo_asaas",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("asaas_subscription_id", sa.String(length=60), nullable=False),
        sa.Column("tenant_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("assinatura_id", sa.UUID(as_uuid=True), nullable=False),
        _carimbo("created_at"),
        _carimbo("updated_at"),
        sa.UniqueConstraint("asaas_subscription_id", name="uq_assinaturas_vinculo_asaas_sub"),
    )

    op.create_table(
        "assinaturas_evento_asaas",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("asaas_event_id", sa.String(length=60), nullable=False),
        sa.Column("evento", sa.String(length=60), nullable=False),
        sa.Column("asaas_payment_id", sa.String(length=60), nullable=True),
        sa.Column("resultado", sa.String(length=40), nullable=False),
        _carimbo("created_at"),
        _carimbo("updated_at"),
        # A trava contra evento repetido. O Asaas entrega **pelo menos uma vez** \u2014 sem esta
        # restrição, um PAYMENT_RECEIVED reenviado baixaria a cobrança de novo.
        sa.UniqueConstraint("asaas_event_id", name="uq_assinaturas_evento_asaas_id"),
    )


def downgrade() -> None:
    op.drop_table("assinaturas_evento_asaas")
    op.drop_table("assinaturas_vinculo_asaas")
    op.drop_column("assinaturas_assinatura", "asaas_subscription_id")
