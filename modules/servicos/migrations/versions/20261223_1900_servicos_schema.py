"""servicos schema

O núcleo da ordem de serviço: local, ordem, execução e evidência.

Revision ID: b8d4e2f17a39
Revises:
Create Date: 2026-12-23 19:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8d4e2f17a39"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("servicos",)
# As tabelas referenciam `tenant` e `user_account`, do núcleo, e `clientes_cliente`, do
# cadastro de clientes. Cada módulo tem ramificação própria, então sem estas declarações
# o Alembic poderia aplicar esta antes delas.
depends_on: str | Sequence[str] | None = ("0b2349b8d57a", "62a2f7722e81")

TENANT_SCOPED_TABLES = (
    "servicos_local",
    "servicos_ordem",
    "servicos_execucao",
    "servicos_evidencia",
)

# Precisa coincidir com decko.tenancy.TENANT_GUC.
TENANT_GUC = "decko.tenant_id"
_PREDICATE = f"tenant_id = NULLIF(current_setting('{TENANT_GUC}', true), '')::uuid"


def _enable_row_level_security() -> None:
    for table in TENANT_SCOPED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        # FORCE também vale para quem é dono da tabela. Sem ele, o papel que criou o
        # schema enxergaria todas as empresas, e o isolamento seria só aparência.
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            FOR ALL
            USING ({_PREDICATE})
            WITH CHECK ({_PREDICATE})
            """
        )


def upgrade() -> None:
    op.create_table(
        "servicos_local",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("cliente_id", sa.UUID(), nullable=False),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("cep", sa.String(length=8), nullable=True),
        sa.Column("logradouro", sa.String(length=200), nullable=True),
        sa.Column("numero", sa.String(length=20), nullable=True),
        sa.Column("complemento", sa.String(length=100), nullable=True),
        sa.Column("bairro", sa.String(length=100), nullable=True),
        sa.Column("cidade", sa.String(length=100), nullable=True),
        sa.Column("uf", sa.String(length=2), nullable=True),
        sa.Column("responsavel_no_local", sa.String(length=200), nullable=True),
        sa.Column("telefone_no_local", sa.String(length=20), nullable=True),
        sa.Column("instrucao_de_acesso", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["cliente_id"], ["clientes_cliente.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_servicos_local_tenant_id_cliente_id", "servicos_local", ["tenant_id", "cliente_id"]
    )
    op.create_index("ix_servicos_local_tenant_id_nome", "servicos_local", ["tenant_id", "nome"])
    op.create_index("ix_servicos_local_tenant_id", "servicos_local", ["tenant_id"])

    op.create_table(
        "servicos_ordem",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("local_id", sa.UUID(), nullable=False),
        sa.Column("tipo", sa.String(length=60), nullable=False),
        sa.Column(
            "estado",
            sa.Enum(
                "agendada",
                "em_execucao",
                "interrompida",
                "executada",
                "documento_emitido",
                "entregue",
                "cancelada",
                name="servicos_estado_ordem",
            ),
            nullable=False,
        ),
        sa.Column("agendada_para", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executor_id", sa.UUID(), nullable=True),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("motivo_interrupcao", sa.Text(), nullable=True),
        sa.Column("motivo_cancelamento", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["local_id"], ["servicos_local.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["executor_id"], ["user_account.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_servicos_ordem_tenant_id_estado", "servicos_ordem", ["tenant_id", "estado"])
    op.create_index(
        "ix_servicos_ordem_tenant_id_local_id", "servicos_ordem", ["tenant_id", "local_id"]
    )
    op.create_index(
        "ix_servicos_ordem_tenant_id_agendada_para",
        "servicos_ordem",
        ["tenant_id", "agendada_para"],
    )
    op.create_index("ix_servicos_ordem_tenant_id", "servicos_ordem", ["tenant_id"])

    op.create_table(
        "servicos_execucao",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("ordem_id", sa.UUID(), nullable=False),
        sa.Column("chave_de_idempotencia", sa.String(length=64), nullable=False),
        sa.Column("chegada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inicio_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fim_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("executado_por_id", sa.UUID(), nullable=True),
        sa.Column("executado_por_nome", sa.String(length=200), nullable=True),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["ordem_id"], ["servicos_ordem.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["executado_por_id"], ["user_account.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ordem_id", name="uq_servicos_execucao_ordem_id"),
        # É este índice que torna a sincronização offline segura. Verificação feita no
        # código antes do INSERT não segura dois aparelhos reenviando ao mesmo tempo.
        sa.UniqueConstraint(
            "tenant_id", "chave_de_idempotencia", name="uq_servicos_execucao_chave"
        ),
    )
    op.create_index("ix_servicos_execucao_tenant_id", "servicos_execucao", ["tenant_id"])

    op.create_table(
        "servicos_evidencia",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("ordem_id", sa.UUID(), nullable=False),
        sa.Column("chave_de_idempotencia", sa.String(length=64), nullable=False),
        sa.Column(
            "momento",
            sa.Enum("antes", "durante", "depois", name="servicos_momento_evidencia"),
            nullable=False,
        ),
        sa.Column("capturada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("arquivo", sa.String(length=500), nullable=False),
        sa.Column("legenda", sa.Text(), nullable=True),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=True),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["ordem_id"], ["servicos_ordem.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "chave_de_idempotencia", name="uq_servicos_evidencia_chave"
        ),
    )
    op.create_index(
        "ix_servicos_evidencia_tenant_id_ordem_id", "servicos_evidencia", ["tenant_id", "ordem_id"]
    )
    op.create_index("ix_servicos_evidencia_tenant_id", "servicos_evidencia", ["tenant_id"])

    _enable_row_level_security()


def downgrade() -> None:
    op.drop_table("servicos_evidencia")
    op.drop_table("servicos_execucao")
    op.drop_table("servicos_ordem")
    op.drop_table("servicos_local")
    # Os tipos enum não somem com a tabela: sem isto, reaplicar a migração falha com
    # "type already exists".
    op.execute("DROP TYPE IF EXISTS servicos_momento_evidencia")
    op.execute("DROP TYPE IF EXISTS servicos_estado_ordem")
