"""permissao de redefinir senha

Concede `core.user.senha` a todo papel que ja tinha `core.user.update`, para que ninguem
perca o que ja podia fazer. A permissao nova existe porque redefinir a senha de alguem e
poder entrar na conta dessa pessoa — poder diferente de renomea-la. ADR 0027, decisao 4.

Revision ID: a7d3f9c21e85
Revises: f7b21c604ae9
Create Date: 2026-12-22 15:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a7d3f9c21e85"
down_revision: str | None = "f7b21c604ae9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# `role_permission` tem FORCE ROW LEVEL SECURITY, e o predicado nega tudo quando a GUC
# `decko.tenant_id` nao esta definida (ADR 0001). A migracao roda fora de requisicao, sem
# tenant corrente — sem suspender o FORCE, o SELECT abaixo enxergaria zero linhas e a
# migracao passaria **em silencio**, sem conceder nada a ninguem.
#
# Suspender e devolver dentro da mesma transacao: o ALTER TABLE toma lock exclusivo, entao
# nao existe instante em que a aplicacao leia a tabela sem a politica valendo para o dono.
# Vale para a migracao, que precisa alcancar todas as empresas de uma vez; **nao** e um
# padrao para codigo de aplicacao, onde o isolamento por empresa e inegociavel.


def upgrade() -> None:
    op.execute("ALTER TABLE role_permission NO FORCE ROW LEVEL SECURITY")
    try:
        op.execute(
            """
            INSERT INTO role_permission (id, tenant_id, role_id, permission)
            SELECT gen_random_uuid(), rp.tenant_id, rp.role_id, 'core.user.senha'
            FROM role_permission rp
            WHERE rp.permission = 'core.user.update'
              AND NOT EXISTS (
                  SELECT 1 FROM role_permission ja
                  WHERE ja.role_id = rp.role_id AND ja.permission = 'core.user.senha'
              )
            """
        )
    finally:
        op.execute("ALTER TABLE role_permission FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE role_permission NO FORCE ROW LEVEL SECURITY")
    try:
        op.execute("DELETE FROM role_permission WHERE permission = 'core.user.senha'")
    finally:
        op.execute("ALTER TABLE role_permission FORCE ROW LEVEL SECURITY")
