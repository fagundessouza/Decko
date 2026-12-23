"""O CPF do cliente, cifrado no banco e mascarado na tela.

Decisões: `docs/adr/0031-documento-de-pessoa-criptografado.md`.

O que cada caso protege:

- **O banco guarda cifrado.** Este é o teste que importa: ele olha a coluna crua, por fora do
  ORM, porque o tipo cifrado devolve em claro — e um teste que lesse pelo ORM passaria mesmo
  se a cifra tivesse sido removida.
- **A unicidade continua valendo**, agora pelo índice cego, inclusive com o mesmo documento
  digitado com máscara e sem.
- **A busca pelo documento inteiro continua achando.**
- **Mascarado por padrão, inteiro só com permissão**, e a leitura do inteiro deixa rastro.
- **CNPJ sai inteiro mesmo mascarando**, porque é registro público de empresa.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text

from decko.db import SessionFactory, bind_tenant
from decko.main import create_app
from decko_modules.core.cli import _bootstrap
from decko_modules.core.models import AuditLog, Role, RolePermission, Tenant

PASSWORD = "senha-local-de-teste-123"
CORE = "/api/v1/core"
CLIENTES = "/api/v1/clientes"

# Válidos no dígito verificador.
CPF = "52998224725"
CPF_COM_MASCARA = "529.982.247-25"
CPF_MASCARADO = "***.982.247-**"
CNPJ = "11222333000181"

PERMISSAO = "clientes.cliente.documento"


@dataclass
class Loja:
    tenant_id: uuid.UUID
    slug: str
    email: str
    token: str

    @property
    def auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest_asyncio.fixture
async def loja() -> AsyncIterator[tuple[AsyncClient, Loja]]:
    sufixo = uuid.uuid4().hex[:8]
    slug = f"doc-{sufixo}"
    email = f"dono-{sufixo}@teste-decko.com.br"

    async with SessionFactory() as session, session.begin():
        tenant, _user, _granted = await _bootstrap(
            session,
            tenant_name="Loja de Teste",
            tenant_slug=slug,
            admin_email=email,
            admin_name="Dono",
            password=PASSWORD,
            modules=["clientes"],
        )
        tenant_id = tenant.id

    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        login = await client.post(
            f"{CORE}/auth/login",
            json={"tenant_slug": slug, "email": email, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        try:
            yield (
                client,
                Loja(
                    tenant_id=tenant_id,
                    slug=slug,
                    email=email,
                    token=login.json()["access_token"],
                ),
            )
        finally:
            async with SessionFactory() as session, session.begin():
                await session.execute(delete(Tenant).where(Tenant.id == tenant_id))


async def _tirar_permissao(dados: Loja) -> None:
    """Tira do dono a permissão de ver o documento inteiro.

    O bootstrap concede tudo ao administrador, então para provar a máscara é preciso tirar.
    Tirar em vez de criar um papel novo é de propósito: assim o teste exercita exatamente o
    caminho de quem tem ``read`` e não tem ``documento``.
    """
    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, dados.tenant_id)
        papeis = (await session.scalars(select(Role.id))).all()
        await session.execute(
            delete(RolePermission)
            .where(RolePermission.role_id.in_(papeis))
            .where(RolePermission.permission == PERMISSAO)
        )


async def _reentrar(client: AsyncClient, dados: Loja) -> None:
    """Entra de novo, porque a permissão viaja no token emitido no login."""
    login = await client.post(
        f"{CORE}/auth/login",
        json={"tenant_slug": dados.slug, "email": dados.email, "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    dados.token = login.json()["access_token"]


async def _coluna_crua(dados: Loja, coluna: str) -> list[str | None]:
    """Lê a coluna **por fora do ORM**, com SQL puro.

    É o ponto do arquivo. O tipo ``DocumentoCifrado`` decifra na leitura, então consultar pelo
    ORM mostraria o documento em claro e passaria mesmo se a cifra tivesse sido removida. Só
    o SQL cru prova o que está gravado.
    """
    async with SessionFactory() as session:
        await bind_tenant(session, dados.tenant_id)
        linhas = await session.execute(text(f"SELECT {coluna} FROM clientes_cliente"))  # noqa: S608
        return [linha[0] for linha in linhas]


async def _criar(client: AsyncClient, dados: Loja, nome: str, documento: str | None):
    corpo: dict[str, object] = {"nome": nome}
    if documento is not None:
        corpo["cpf_cnpj"] = documento
    return await client.post(f"{CLIENTES}/clientes", headers=dados.auth, json=corpo)


# ---------------------------------------------------------------- o banco


async def test_o_banco_guarda_cifrado(loja: tuple[AsyncClient, Loja]) -> None:
    """O teste que importa: a coluna crua não contém o CPF."""
    client, dados = loja
    assert (await _criar(client, dados, "Maria Souza", CPF_COM_MASCARA)).status_code == 201

    guardado = await _coluna_crua(dados, "cpf_cnpj")
    assert len(guardado) == 1
    assert guardado[0] is not None
    assert CPF not in guardado[0], "o CPF está em texto puro no banco"
    assert guardado[0].startswith("v1:"), "falta o rótulo da versão da chave"


async def test_o_indice_cego_e_preenchido_sozinho(loja: tuple[AsyncClient, Loja]) -> None:
    """Ninguém no módulo chama ``indice_cego``: quem preenche é o validador do modelo.

    Índice vazio passaria em silêncio pela unicidade, deixando entrar o mesmo CPF duas vezes.
    """
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)

    indices = await _coluna_crua(dados, "cpf_cnpj_indice")
    assert indices[0], "o índice cego ficou vazio"
    assert CPF not in indices[0]
    assert len(indices[0]) == 64, "HMAC-SHA256 em hexadecimal tem 64 caracteres"


async def test_cliente_sem_documento_nao_guarda_nada(loja: tuple[AsyncClient, Loja]) -> None:
    """Cliente de balcão continua podendo não ter documento."""
    client, dados = loja
    assert (await _criar(client, dados, "Freguês do Balcão", None)).status_code == 201
    assert await _coluna_crua(dados, "cpf_cnpj") == [None]
    assert await _coluna_crua(dados, "cpf_cnpj_indice") == [None]


# ---------------------------------------------------------------- unicidade e busca


async def test_o_mesmo_documento_duas_vezes_continua_recusado(
    loja: tuple[AsyncClient, Loja],
) -> None:
    """A unicidade mudou de coluna e não pode ter afrouxado."""
    client, dados = loja
    assert (await _criar(client, dados, "Maria Souza", CPF)).status_code == 201
    repetido = await _criar(client, dados, "Maria S.", CPF)
    assert repetido.status_code == 422, repetido.text


async def test_mesmo_documento_com_mascara_e_sem_tambem_e_recusado(
    loja: tuple[AsyncClient, Loja],
) -> None:
    """``529.982.247-25`` e ``52998224725`` são o mesmo CPF, e o índice normaliza."""
    client, dados = loja
    assert (await _criar(client, dados, "Maria Souza", CPF)).status_code == 201
    repetido = await _criar(client, dados, "Maria S.", CPF_COM_MASCARA)
    assert repetido.status_code == 422, repetido.text


async def test_busca_pelo_documento_inteiro_continua_achando(
    loja: tuple[AsyncClient, Loja],
) -> None:
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await _criar(client, dados, "João Lima", None)

    achados = await client.get(f"{CLIENTES}/clientes?busca={CPF_COM_MASCARA}", headers=dados.auth)
    assert [c["nome"] for c in achados.json()] == ["Maria Souza"]


async def test_busca_por_pedaco_do_documento_nao_acha_mais(
    loja: tuple[AsyncClient, Loja],
) -> None:
    """Consequência aceita da cifra, e está registrada na ADR 0031.

    HMAC de pedaço não tem relação nenhuma com HMAC do todo. O caso do balcão — ler o
    documento no cartão e digitar inteiro — continua funcionando; metade não.
    """
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)

    achados = await client.get(f"{CLIENTES}/clientes?busca=52998", headers=dados.auth)
    assert achados.json() == []


# ---------------------------------------------------------------- máscara e permissão


async def test_com_permissao_sai_inteiro(loja: tuple[AsyncClient, Loja]) -> None:
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)

    visto = await client.get(f"{CLIENTES}/clientes", headers=dados.auth)
    assert visto.json()[0]["cpf_cnpj"] == CPF


async def test_sem_permissao_sai_mascarado(loja: tuple[AsyncClient, Loja]) -> None:
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await _tirar_permissao(dados)
    await _reentrar(client, dados)

    visto = await client.get(f"{CLIENTES}/clientes", headers=dados.auth)
    assert visto.status_code == 200, visto.text
    assert visto.json()[0]["cpf_cnpj"] == CPF_MASCARADO


async def test_sem_permissao_o_cliente_avulso_tambem_sai_mascarado(
    loja: tuple[AsyncClient, Loja],
) -> None:
    """A rota de um cliente só passa pelo mesmo caminho da lista."""
    client, dados = loja
    criado = await _criar(client, dados, "Maria Souza", CPF)
    cliente_id = criado.json()["id"]
    await _tirar_permissao(dados)
    await _reentrar(client, dados)

    visto = await client.get(f"{CLIENTES}/clientes/{cliente_id}", headers=dados.auth)
    assert visto.json()["cpf_cnpj"] == CPF_MASCARADO


async def test_o_cnpj_sai_inteiro_mesmo_sem_permissao(loja: tuple[AsyncClient, Loja]) -> None:
    """CNPJ é público na Receita e sai em toda nota: esconder não protege ninguém."""
    client, dados = loja
    await _criar(client, dados, "Mercado Ltda", CNPJ)
    await _tirar_permissao(dados)
    await _reentrar(client, dados)

    visto = await client.get(f"{CLIENTES}/clientes", headers=dados.auth)
    assert visto.json()[0]["cpf_cnpj"] == "11.222.333/0001-81"


# ---------------------------------------------------------------- a trilha


async def _trilha(dados: Loja) -> list[AuditLog]:
    async with SessionFactory() as session:
        await bind_tenant(session, dados.tenant_id)
        linhas = await session.scalars(
            select(AuditLog).where(AuditLog.action == "clientes.cliente.documento.read")
        )
        return list(linhas)


async def test_ver_o_documento_inteiro_deixa_rastro(loja: tuple[AsyncClient, Loja]) -> None:
    """Exceção declarada à ADR 0029, que tirou leitura da trilha.

    Quando o vazamento é de dado pessoal, a pergunta da autoridade não é quem alterou, é quem
    teve acesso — e aí a leitura é o fato a registrar.
    """
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await client.get(f"{CLIENTES}/clientes", headers=dados.auth)

    linhas = await _trilha(dados)
    assert len(linhas) == 1
    assert linhas[0].data["documentos"] == 1


async def test_a_trilha_nao_leva_o_documento_dentro(loja: tuple[AsyncClient, Loja]) -> None:
    """Registrar o CPF na trilha para proteger o CPF seria piada."""
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await client.get(f"{CLIENTES}/clientes", headers=dados.auth)

    linhas = await _trilha(dados)
    assert CPF not in str(linhas[0].data)


async def test_uma_linha_por_requisicao_e_nao_por_cliente(
    loja: tuple[AsyncClient, Loja],
) -> None:
    """Numa lista de muitos, uma linha por cliente afogaria a trilha."""
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await _criar(client, dados, "Mercado Ltda", CNPJ)
    await client.get(f"{CLIENTES}/clientes", headers=dados.auth)

    linhas = await _trilha(dados)
    assert len(linhas) == 1
    assert linhas[0].data["documentos"] == 2


async def test_sem_permissao_nao_ha_o_que_registrar(loja: tuple[AsyncClient, Loja]) -> None:
    """Quem viu mascarado não teve acesso ao dado, então não há acesso a registrar."""
    client, dados = loja
    await _criar(client, dados, "Maria Souza", CPF)
    await _tirar_permissao(dados)
    await _reentrar(client, dados)
    await client.get(f"{CLIENTES}/clientes", headers=dados.auth)

    assert await _trilha(dados) == []


async def test_lista_sem_documento_nenhum_nao_registra(loja: tuple[AsyncClient, Loja]) -> None:
    """Trilha só para dizer que ninguém tinha CPF seria ruído."""
    client, dados = loja
    await _criar(client, dados, "Freguês do Balcão", None)
    await client.get(f"{CLIENTES}/clientes", headers=dados.auth)

    assert await _trilha(dados) == []
