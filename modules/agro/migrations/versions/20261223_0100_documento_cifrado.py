"""Agro: documento do contratante e CPF do piloto passam a ser cifrados.

Decisoes e o que foi recusado: ``docs/adr/0031-documento-de-pessoa-criptografado.md``.

A coluna do documento deixa de ser ``VARCHAR(14)`` e vira ``TEXT``: cifra autenticada leva
nonce e selo, e nao cabe no tamanho do documento.

**O aterro nao e enfeite.** Em 23/12/2026 producao e o banco local tinham zero linhas com
documento, entao na pratica esta migracao e so estrutural. O aterro existe para quem tiver
dado: linha antiga ficaria sem indice cego, e linha sem indice passa **em silencio** pela
unicidade, deixando entrar o mesmo CPF duas vezes. Falhar alto e melhor.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d71e49b53f8a"
down_revision: str | None = "e81c4b50f2a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _aterrar(tabela: str, coluna: str, indice: str | None) -> None:
    """Cifra o que ja estava gravado e calcula o indice, empresa por empresa.

    **Percorre as empresas de proposito, e isto nao e zelo: sem isso o aterro nao enxerga
    nada.** As tabelas tem RLS com FORCE (ADR 0001), e o papel que roda a migracao nao
    bypassa RLS nem pode desligar. Um ``SELECT`` sem a empresa amarrada devolve zero linhas
    **mesmo havendo linhas** — e o aterro passaria batido, deixando documento em texto puro e
    linha sem indice cego. Linha sem indice passa em silencio pela unicidade.

    Isto foi encontrado na pratica: um banco de desenvolvimento aqui relatava zero linhas e
    tinha 67.

    A tabela ``tenant`` nao tem RLS, entao a lista de empresas e legivel direto.

    Banco vazio migra sem chave nenhuma: ``decko.crypto`` so le a variavel de ambiente na
    hora de cifrar, nao ao ser importado.
    """
    colunas = [sa.column("id"), sa.column(coluna)]
    if indice:
        colunas.append(sa.column(indice))
    alvo = sa.table(tabela, *colunas)
    empresas = sa.table("tenant", sa.column("id"))

    # Importar nao exige chave: ``decko.crypto`` so le a variavel de ambiente na hora de
    # cifrar. Por isso banco vazio migra sem chave nenhuma.
    from decko.crypto import cifrar, indice_cego

    conexao = op.get_bind()

    for (empresa_id,) in conexao.execute(sa.select(empresas.c.id)).fetchall():
        conexao.execute(
            sa.text("SELECT set_config('decko.tenant_id', :empresa, true)"),
            {"empresa": str(empresa_id)},
        )
        pendentes = conexao.execute(
            sa.select(alvo.c.id, alvo.c[coluna]).where(alvo.c[coluna].isnot(None))
        ).fetchall()
        if not pendentes:
            continue

        for linha_id, valor in pendentes:
            # Linha ja cifrada e pulada: a migracao pode ser retomada depois de falhar no
            # meio sem cifrar duas vezes, o que tornaria o documento ilegivel.
            if valor.startswith("v1:"):
                continue
            valores: dict[str, object] = {coluna: cifrar(valor)}
            if indice:
                valores[indice] = indice_cego(valor)
            conexao.execute(sa.update(alvo).where(alvo.c.id == linha_id).values(**valores))

    # Devolve a conexao ao estado em que veio: migracao que deixa empresa amarrada afeta o
    # que roda depois dela na mesma transacao.
    conexao.execute(sa.text("SELECT set_config('decko.tenant_id', '', true)"))


def upgrade() -> None:
    op.alter_column("agro_client", "cpf_cnpj", type_=sa.Text(), existing_nullable=False)
    op.add_column("agro_client", sa.Column("cpf_cnpj_indice", sa.String(length=64), nullable=True))
    _aterrar("agro_client", "cpf_cnpj", "cpf_cnpj_indice")
    # Obrigatorio so depois do aterro: antes dele, linha antiga nao teria indice.
    op.alter_column("agro_client", "cpf_cnpj_indice", nullable=False)

    op.drop_constraint("uq_agro_client_tenant_id_cpf_cnpj", "agro_client", type_="unique")
    op.create_unique_constraint(
        "uq_agro_client_tenant_id_cpf_cnpj", "agro_client", ["tenant_id", "cpf_cnpj_indice"]
    )

    # O piloto e sempre pessoa fisica: aqui e sempre CPF. Sem indice cego, porque ninguem
    # consulta nem exige unicidade neste campo.
    op.alter_column("agro_pilot", "cpf", type_=sa.Text(), existing_nullable=True)
    _aterrar("agro_pilot", "cpf", None)


def downgrade() -> None:
    op.alter_column("agro_pilot", "cpf", type_=sa.String(length=14), existing_nullable=True)
    op.drop_constraint("uq_agro_client_tenant_id_cpf_cnpj", "agro_client", type_="unique")
    op.drop_column("agro_client", "cpf_cnpj_indice")
    op.create_unique_constraint(
        "uq_agro_client_tenant_id_cpf_cnpj", "agro_client", ["tenant_id", "cpf_cnpj"]
    )
    op.alter_column("agro_client", "cpf_cnpj", type_=sa.String(length=14), existing_nullable=False)
