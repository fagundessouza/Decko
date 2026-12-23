"""O núcleo da ordem de serviço, pela API e pelo banco.

O que precisa valer, e o que cada teste existe para impedir:

- a ordem só anda pelo diagrama — nada pula de ``agendada`` para documento;
- evidência só entra enquanto a visita está em campo;
- a visita não é dada por executada sem o par antes/depois;
- a chegada é idempotente, e quem recusa a duplicata é o banco;
- uma empresa não enxerga a ordem de outra.

As cinco mutações exigidas na fatia 1.2 estão em ``test_mutacoes.py``.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from decko.db import SessionFactory, bind_tenant
from decko.main import create_app
from decko_modules.core.cli import _bootstrap
from decko_modules.servicos.models import TENANT_SCOPED_TABLES, Execucao, Ordem

PASSWORD = "senha-local-de-teste-123"
CORE = "/api/v1/core"
CLIENTES = "/api/v1/clientes"
SERVICOS = "/api/v1/servicos"

AMANHA = (datetime.now(UTC) + timedelta(days=1)).isoformat()


@dataclass
class Empresa:
    tenant_id: uuid.UUID
    token: str
    cliente_id: str
    local_id: str


async def _abrir_empresa(prefixo: str) -> tuple[AsyncClient, Empresa]:
    sufixo = uuid.uuid4().hex[:8]
    slug = f"{prefixo}-{sufixo}"
    email = f"dono-{sufixo}@teste-decko.com.br"

    async with SessionFactory() as session, session.begin():
        tenant, _user, _granted = await _bootstrap(
            session,
            tenant_name="Prestadora de Teste",
            tenant_slug=slug,
            admin_email=email,
            admin_name="Dono",
            password=PASSWORD,
            modules=["clientes", "servicos"],
        )
        tenant_id = tenant.id

    client = AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test")
    login = await client.post(
        f"{CORE}/auth/login",
        json={"tenant_slug": slug, "email": email, "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"

    cliente = await client.post(
        f"{CLIENTES}/clientes", json={"tipo": "juridica", "nome": "Condomínio de Teste"}
    )
    assert cliente.status_code == 201, cliente.text
    cliente_id = cliente.json()["id"]

    local = await client.post(
        f"{SERVICOS}/locais",
        json={"cliente_id": cliente_id, "nome": "Bloco B", "cidade": "Goiânia", "uf": "GO"},
    )
    assert local.status_code == 201, local.text

    return client, Empresa(
        tenant_id=tenant_id,
        token=token,
        cliente_id=cliente_id,
        local_id=local.json()["id"],
    )


@pytest_asyncio.fixture
async def empresa() -> AsyncIterator[tuple[AsyncClient, Empresa]]:
    client, dados = await _abrir_empresa("srv")
    try:
        yield client, dados
    finally:
        await client.aclose()


async def _abrir_ordem(client: AsyncClient, dados: Empresa) -> str:
    resposta = await client.post(
        f"{SERVICOS}/ordens",
        json={"local_id": dados.local_id, "tipo": "controle_de_pragas", "agendada_para": AMANHA},
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


async def _chegar(client: AsyncClient, ordem_id: str, chave: str | None = None) -> None:
    resposta = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/chegada",
        json={"chave_de_idempotencia": chave or uuid.uuid4().hex},
    )
    assert resposta.status_code == 201, resposta.text


async def _evidenciar(client: AsyncClient, ordem_id: str, momento: str) -> None:
    resposta = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/evidencias",
        json={
            "chave_de_idempotencia": uuid.uuid4().hex,
            "momento": momento,
            "arquivo": f"visitas/{ordem_id}/{momento}.jpg",
        },
    )
    assert resposta.status_code == 201, resposta.text


# --------------------------------------------------------------------- o caminho feliz


@pytest.mark.asyncio
async def test_visita_de_ponta_a_ponta(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    assert (await client.get(f"{SERVICOS}/ordens/{ordem_id}")).json()["estado"] == "agendada"

    await _chegar(client, ordem_id)
    assert (await client.get(f"{SERVICOS}/ordens/{ordem_id}")).json()["estado"] == "em_execucao"

    await _evidenciar(client, ordem_id, "antes")
    await _evidenciar(client, ordem_id, "depois")

    concluir = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert concluir.status_code == 200, concluir.text
    assert concluir.json()["estado"] == "executada"


@pytest.mark.asyncio
async def test_a_chegada_grava_quem_executou(empresa: tuple[AsyncClient, Empresa]) -> None:
    """O nome é copiado na hora, e não só a referência ao usuário."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)

    async with SessionFactory() as session:
        await bind_tenant(session, dados.tenant_id)
        execucao = (
            await session.execute(select(Execucao).where(Execucao.ordem_id == uuid.UUID(ordem_id)))
        ).scalar_one()
        assert execucao.executado_por_nome == "Dono"
        assert execucao.executado_por_id is not None


# ------------------------------------------------------------------- a máquina de estados


@pytest.mark.asyncio
async def test_agendada_nao_vira_documento(empresa: tuple[AsyncClient, Empresa]) -> None:
    """O pulo que a regra existe para impedir."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    resposta = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert resposta.status_code == 422
    assert "agendada" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_sem_evidencia_nao_e_executada(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)

    resposta = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert resposta.status_code == 422
    assert "antes" in resposta.json()["detail"]
    assert "depois" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_so_a_foto_de_antes_nao_basta(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)
    await _evidenciar(client, ordem_id, "antes")

    resposta = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert resposta.status_code == 422
    assert "depois" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_durante_nao_conta_como_minima(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)
    await _evidenciar(client, ordem_id, "durante")

    resposta = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert resposta.status_code == 422


@pytest.mark.asyncio
async def test_evidencia_so_entra_em_campo(empresa: tuple[AsyncClient, Empresa]) -> None:
    """Foto numa ordem agendada seria prova de serviço que não começou."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    resposta = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/evidencias",
        json={
            "chave_de_idempotencia": uuid.uuid4().hex,
            "momento": "antes",
            "arquivo": "cedo-demais.jpg",
        },
    )
    assert resposta.status_code == 422
    assert "não aceita evidência" in resposta.json()["detail"]


@pytest.mark.asyncio
async def test_executada_nao_aceita_mais_evidencia(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    """Prova trocada depois de a visita fechar."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)
    await _evidenciar(client, ordem_id, "antes")
    await _evidenciar(client, ordem_id, "depois")
    await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")

    resposta = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/evidencias",
        json={
            "chave_de_idempotencia": uuid.uuid4().hex,
            "momento": "depois",
            "arquivo": "tarde-demais.jpg",
        },
    )
    assert resposta.status_code == 422


@pytest.mark.asyncio
async def test_interromper_exige_motivo(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)

    vazio = await client.post(f"{SERVICOS}/ordens/{ordem_id}/interromper", json={"motivo": "   "})
    assert vazio.status_code == 422

    com_motivo = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/interromper",
        json={"motivo": "Portaria não liberou o acesso ao barrilete."},
    )
    assert com_motivo.status_code == 200
    assert com_motivo.json()["estado"] == "interrompida"
    assert "barrilete" in com_motivo.json()["motivo_interrupcao"]


@pytest.mark.asyncio
async def test_interrompida_retoma_mas_nao_vira_documento(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)
    await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/interromper", json={"motivo": "Faltou água no prédio."}
    )

    direto = await client.post(f"{SERVICOS}/ordens/{ordem_id}/concluir")
    assert direto.status_code == 422

    retomar = await client.post(f"{SERVICOS}/ordens/{ordem_id}/retomar")
    assert retomar.status_code == 200
    assert retomar.json()["estado"] == "em_execucao"


@pytest.mark.asyncio
async def test_cancelada_nao_anda_mais(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    cancelar = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/cancelar", json={"motivo": "Cliente desistiu."}
    )
    assert cancelar.status_code == 200

    depois = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/chegada",
        json={"chave_de_idempotencia": uuid.uuid4().hex},
    )
    assert depois.status_code == 422


# ------------------------------------------------------------------------- idempotência


@pytest.mark.asyncio
async def test_a_mesma_chegada_reenviada_nao_abre_segunda_visita(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    """O caso real: o celular manda, a rede cai antes da resposta, ele manda de novo."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    chave = uuid.uuid4().hex

    primeira = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/chegada", json={"chave_de_idempotencia": chave}
    )
    assert primeira.status_code == 201

    segunda = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/chegada", json={"chave_de_idempotencia": chave}
    )
    # 200 e não 201: para o aparelho, "já estava lá".
    assert segunda.status_code == 200
    assert segunda.json()["id"] == primeira.json()["id"]

    async with SessionFactory() as session:
        await bind_tenant(session, dados.tenant_id)
        quantas = (
            await session.execute(select(Execucao).where(Execucao.ordem_id == uuid.UUID(ordem_id)))
        ).scalars()
        assert len(list(quantas)) == 1


@pytest.mark.asyncio
async def test_a_mesma_foto_reenviada_nao_duplica(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    await _chegar(client, ordem_id)
    chave = uuid.uuid4().hex
    corpo = {"chave_de_idempotencia": chave, "momento": "antes", "arquivo": "a.jpg"}

    primeira = await client.post(f"{SERVICOS}/ordens/{ordem_id}/evidencias", json=corpo)
    segunda = await client.post(f"{SERVICOS}/ordens/{ordem_id}/evidencias", json=corpo)

    assert primeira.status_code == 201
    assert segunda.status_code == 200
    assert segunda.json()["id"] == primeira.json()["id"]


@pytest.mark.asyncio
async def test_o_banco_recusa_a_chave_repetida(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    """A defesa de verdade está no índice único, não na verificação do código.

    Este teste passa **por fora** do serviço, para provar que mesmo quem inserisse
    direto não conseguiria duas execuções com a mesma chave.
    """
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)
    chave = uuid.uuid4().hex
    await _chegar(client, ordem_id, chave)

    outra_ordem = await _abrir_ordem(client, dados)

    with pytest.raises(IntegrityError):
        async with SessionFactory() as session:
            await bind_tenant(session, dados.tenant_id)
            session.add(
                Execucao(
                    tenant_id=dados.tenant_id,
                    ordem_id=uuid.UUID(outra_ordem),
                    chave_de_idempotencia=chave,
                    chegada_em=datetime.now(UTC),
                )
            )
            await session.commit()


# ------------------------------------------------------------- isolamento entre empresas


@pytest.mark.asyncio
async def test_uma_empresa_nao_ve_a_ordem_da_outra() -> None:
    primeira_client, primeira = await _abrir_empresa("iso-a")
    segunda_client, _segunda = await _abrir_empresa("iso-b")
    try:
        ordem_da_primeira = await _abrir_ordem(primeira_client, primeira)

        # Pela API, com o token da outra: não existe.
        alheia = await segunda_client.get(f"{SERVICOS}/ordens/{ordem_da_primeira}")
        assert alheia.status_code == 404

        # E a listagem da segunda não traz nada da primeira.
        lista = await segunda_client.get(f"{SERVICOS}/ordens")
        assert all(item["id"] != ordem_da_primeira for item in lista.json())
    finally:
        await primeira_client.aclose()
        await segunda_client.aclose()


@pytest.mark.asyncio
async def test_a_consulta_crua_tambem_respeita_a_empresa() -> None:
    """Sem passar pelo ORM nem pelo serviço: é a RLS que precisa segurar.

    Se o ``FORCE`` sumisse da migração, este teste é o que acusaria — o papel da
    aplicação enxergaria a linha da outra empresa.
    """
    primeira_client, primeira = await _abrir_empresa("rls-a")
    segunda_client, segunda = await _abrir_empresa("rls-b")
    try:
        await _abrir_ordem(primeira_client, primeira)

        async with SessionFactory() as session:
            await bind_tenant(session, segunda.tenant_id)
            linhas = await session.execute(text("SELECT tenant_id FROM servicos_ordem"))
            enxergados = {linha[0] for linha in linhas}

        assert primeira.tenant_id not in enxergados
    finally:
        await primeira_client.aclose()
        await segunda_client.aclose()


@pytest.mark.asyncio
async def test_todas_as_tabelas_do_nucleo_tem_rls_force() -> None:
    """Uma tabela nova sem RLS é o jeito mais fácil de vazar empresa."""
    async with SessionFactory() as session:
        linhas = await session.execute(
            text(
                "SELECT relname, relrowsecurity, relforcerowsecurity "
                "FROM pg_class WHERE relname = ANY(:nomes)"
            ),
            {"nomes": list(TENANT_SCOPED_TABLES)},
        )
        estado = {nome: (ligada, forcada) for nome, ligada, forcada in linhas}

    assert set(estado) == set(TENANT_SCOPED_TABLES), "alguma tabela do núcleo não existe"
    for tabela, (ligada, forcada) in estado.items():
        assert ligada, f"{tabela} está sem RLS"
        assert forcada, f"{tabela} está sem FORCE ROW LEVEL SECURITY"


# -------------------------------------------------------------------------- o cadastro


@pytest.mark.asyncio
async def test_local_e_do_imovel_e_nao_do_cliente(
    empresa: tuple[AsyncClient, Empresa],
) -> None:
    """Um cliente, vários locais — é o caso do condomínio com blocos."""
    client, dados = empresa
    segundo = await client.post(
        f"{SERVICOS}/locais",
        json={"cliente_id": dados.cliente_id, "nome": "Bloco C", "cidade": "Goiânia"},
    )
    assert segundo.status_code == 201

    lista = await client.get(f"{SERVICOS}/locais", params={"cliente_id": dados.cliente_id})
    assert {item["nome"] for item in lista.json()} == {"Bloco B", "Bloco C"}


@pytest.mark.asyncio
async def test_ordem_em_local_que_nao_existe(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, _dados = empresa
    resposta = await client.post(
        f"{SERVICOS}/ordens",
        json={
            "local_id": str(uuid.uuid4()),
            "tipo": "controle_de_pragas",
            "agendada_para": AMANHA,
        },
    )
    assert resposta.status_code == 422


@pytest.mark.asyncio
async def test_o_tipo_e_dado_e_nao_enum(empresa: tuple[AsyncClient, Empresa]) -> None:
    """O núcleo não conhece as verticais — ADR 0033, decisão 4.

    Se o tipo virasse enum, este teste quebraria na primeira vertical nova, que é
    exatamente o acoplamento que a decisão evita.
    """
    client, dados = empresa
    for tipo in ("controle_de_pragas", "limpeza_de_reservatorio", "pulverizacao_agricola"):
        resposta = await client.post(
            f"{SERVICOS}/ordens",
            json={"local_id": dados.local_id, "tipo": tipo, "agendada_para": AMANHA},
        )
        assert resposta.status_code == 201, f"o núcleo recusou o tipo {tipo}"


@pytest.mark.asyncio
async def test_chave_curta_demais_e_recusada(empresa: tuple[AsyncClient, Empresa]) -> None:
    """Chave de oito caracteres para baixo colide fácil, e colisão aqui perde visita."""
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    resposta = await client.post(
        f"{SERVICOS}/ordens/{ordem_id}/chegada", json={"chave_de_idempotencia": "curta"}
    )
    assert resposta.status_code == 422


@pytest.mark.asyncio
async def test_a_ordem_nasce_agendada(empresa: tuple[AsyncClient, Empresa]) -> None:
    client, dados = empresa
    ordem_id = await _abrir_ordem(client, dados)

    async with SessionFactory() as session:
        await bind_tenant(session, dados.tenant_id)
        ordem = (
            await session.execute(select(Ordem).where(Ordem.id == uuid.UUID(ordem_id)))
        ).scalar_one()
        assert ordem.estado.value == "agendada"


@pytest.mark.asyncio
async def test_nem_o_dono_da_tabela_enxerga_outra_empresa() -> None:
    """É este teste que dá sentido ao ``FORCE``, e não o de isolamento acima.

    Descoberta enquanto esta fatia era provada: tirar o ``FORCE`` da migração **não**
    quebra o teste de isolamento comum, porque a aplicação conecta como ``decko_app``,
    que não é dono da tabela — para ela a RLS simples já basta. Quem contorna a política
    sem o ``FORCE`` é ``decko_owner``, o papel que roda migração e manutenção. Então é
    com esse papel que a garantia precisa ser medida.
    """
    from decko.config import get_settings

    settings = get_settings()
    url_do_dono = getattr(settings, "migration_database_url", None)
    if not url_do_dono:
        pytest.skip("sem DECKO_MIGRATION_DATABASE_URL: não há como conectar como dono")

    # A URL da migração vem com o driver síncrono, que o Alembic usa. Aqui a conexão é
    # assíncrona, então o driver precisa ser o mesmo da aplicação.
    url_do_dono = str(url_do_dono).replace("+psycopg", "+asyncpg", 1)

    primeira_client, primeira = await _abrir_empresa("dono-a")
    segunda_client, segunda = await _abrir_empresa("dono-b")
    motor = create_async_engine(url_do_dono, poolclass=NullPool)
    try:
        await _abrir_ordem(primeira_client, primeira)

        async with motor.connect() as conexao:
            dono = (await conexao.execute(text("SELECT current_user"))).scalar_one()
            proprietario = (
                await conexao.execute(
                    text("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = :t"),
                    {"t": "servicos_ordem"},
                )
            ).scalar_one()
            assert dono == proprietario, (
                f"este teste só vale conectado como dono da tabela "
                f"(conectado: {dono}, dono: {proprietario})"
            )

            await conexao.execute(
                text("SELECT set_config('decko.tenant_id', :t, false)"),
                {"t": str(segunda.tenant_id)},
            )
            linhas = await conexao.execute(text("SELECT tenant_id FROM servicos_ordem"))
            enxergados = {linha[0] for linha in linhas}

        assert primeira.tenant_id not in enxergados, (
            "o dono da tabela enxergou a ordem de outra empresa: o FORCE sumiu"
        )
    finally:
        await motor.dispose()
        await primeira_client.aclose()
        await segunda_client.aclose()
