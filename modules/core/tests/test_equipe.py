"""A equipe da loja: o dono cria quem opera e escolhe o que a pessoa alcança.

Até 10/11/2026 as permissões `core.user.*` e `core.role.*` existiam no manifesto e não
tinham rota nenhuma por trás — só a linha de comando do servidor criava gente. O que estes
testes guardam é o que a `docs/adr/0020-operador-supervisor-e-papeis.md` decidiu:

- o papel semeado é **ponto de partida**, e a subida seguinte da aplicação não o desfaz;
- quem o dono cria **tem de trocar a senha**, senão a trilha não diz quem fez;
- ninguém se tranca do lado de fora mexendo nos próprios papéis.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from decko.db import SessionFactory, bind_tenant
from decko.main import create_app
from decko_modules.core.activation import garantir_papeis_sugeridos
from decko_modules.core.cli import _bootstrap
from decko_modules.core.models import AuditLog, Role, RolePermission, Tenant

SENHA = "senha-local-de-teste-123"
NOVA_SENHA = "outra-senha-local-de-teste-456"
BASE = "/api/v1/core"

OPERADOR = "Operador de caixa"
SUPERVISOR = "Supervisor de caixa"


@dataclass
class Loja:
    tenant_id: uuid.UUID
    slug: str
    email: str
    token: str


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as http:
        yield http


@pytest_asyncio.fixture
async def loja(client: AsyncClient) -> AsyncIterator[Loja]:
    sufixo = uuid.uuid4().hex[:8]
    slug = f"equipe-{sufixo}"
    email = f"dono-{sufixo}@teste-decko.com.br"

    async with SessionFactory() as session, session.begin():
        tenant, _user, _ = await _bootstrap(
            session,
            tenant_name="Loja da Equipe",
            tenant_slug=slug,
            admin_email=email,
            admin_name="Dono da Loja",
            password=SENHA,
            modules=["comercial", "pdv"],
        )
        tenant_id = tenant.id

    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": slug, "email": email, "password": SENHA},
    )
    assert entrada.status_code == 200, entrada.text

    try:
        yield Loja(
            tenant_id=tenant_id,
            slug=slug,
            email=email,
            token=entrada.json()["access_token"],
        )
    finally:
        async with SessionFactory() as session, session.begin():
            await session.execute(delete(Tenant).where(Tenant.id == tenant_id))


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _papel(client: AsyncClient, loja: Loja, nome: str) -> dict:
    papeis = await client.get(f"{BASE}/papeis", headers=_auth(loja.token))
    assert papeis.status_code == 200, papeis.text
    return next(p for p in papeis.json() if p["name"] == nome)


async def _criar(
    client: AsyncClient, loja: Loja, *, papel: str | None = OPERADOR, email: str | None = None
):
    papeis = [] if papel is None else [(await _papel(client, loja, papel))["id"]]
    return await client.post(
        f"{BASE}/users",
        headers=_auth(loja.token),
        json={
            "email": email or f"caixa-{uuid.uuid4().hex[:8]}@teste-decko.com.br",
            "full_name": "Operador de Teste",
            "senha_inicial": SENHA,
            "papeis": papeis,
        },
    )


async def test_quem_cadastra_a_empresa_tambem_troca_a_senha(
    client: AsyncClient, loja: Loja
) -> None:
    """A regra valia para o operador e não valia para o dono, que é quem recebe a senha.

    Quem cadastra a empresa escolhe a senha de entrada e por isso a conhece. Sem a troca,
    "quem fez" na empresa inteira fica contestável desde o primeiro dia.
    """
    sessao = (await client.get(f"{BASE}/auth/me", headers=_auth(loja.token))).json()
    assert sessao["user"]["must_change_password"] is True


async def test_contratar_o_pdv_semeia_os_papeis(client: AsyncClient, loja: Loja) -> None:
    """Sem papel semeado o dono não tem o que dar a quem contrata."""
    papeis = (await client.get(f"{BASE}/papeis", headers=_auth(loja.token))).json()
    nomes = {p["name"] for p in papeis}
    assert {OPERADOR, SUPERVISOR} <= nomes


async def test_operador_vende_mas_nao_devolve_nem_fecha(client: AsyncClient, loja: Loja) -> None:
    """O papel diz o que a pessoa pode **tentar**; a configuração diz o que precisa de dois.

    Cancelar item e cancelar venda são trabalho do balcão, então o operador os tem — e é a
    exigência de supervisor que os segura (ADR 0020, decisão 4). Devolver dinheiro e
    fechar o caixa não são dele de jeito nenhum, e aí quem recusa é o papel.
    """
    operador = await _papel(client, loja, OPERADOR)
    concede = set(operador["permissoes"])

    assert "pdv.venda.finalizar" in concede
    assert "pdv.caixa.abrir" in concede
    # Ler produto vem junto: sem isso ele não bipa nada.
    assert "comercial.produto.read" in concede
    # Pode tentar cancelar; sozinho não conclui, porque a loja exige liberação.
    assert "pdv.venda.cancelar" in concede
    # E não pode liberar nada, nem para si mesmo.
    assert "pdv.autorizar" not in concede

    assert "pdv.venda.devolver" not in concede
    assert "pdv.caixa.fechar" not in concede
    # Nem o relatório do dia: ele soma todos os operadores e mostra o esperado em
    # espécie, que é justamente o número que quem conta não pode ver antes.
    assert "pdv.caixa.conferir" not in concede
    # E nada de administração.
    assert not any(p.startswith("core.user.") for p in concede)

    supervisor = set((await _papel(client, loja, SUPERVISOR))["permissoes"])
    assert {
        "pdv.venda.cancelar",
        "pdv.venda.devolver",
        "pdv.caixa.fechar",
        "pdv.caixa.conferir",
        "pdv.autorizar",
    } <= supervisor


async def test_cada_modulo_traz_os_papeis_dele(client: AsyncClient, loja: Loja) -> None:
    """O mecanismo é do núcleo; os papéis são de cada módulo, no manifesto dele.

    O agro é o segundo a usá-lo, e serve de prova de que não há nada de PDV no caminho:
    lá os papéis são piloto e responsável técnico, e quem **assina** é o responsável — é o
    que o formulário do MAPA nomeia na linha de assinatura, com CREA.
    """
    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        criados = await garantir_papeis_sugeridos(
            session, tenant_id=loja.tenant_id, ativos=["comercial", "pdv", "agro"]
        )

    assert set(criados) == {"Piloto", "Responsável técnico"}

    papeis = (await client.get(f"{BASE}/papeis", headers=_auth(loja.token))).json()
    piloto = {p["name"]: set(p["permissoes"]) for p in papeis}["Piloto"]
    responsavel = {p["name"]: set(p["permissoes"]) for p in papeis}["Responsável técnico"]

    assert "agro.plan.write" in piloto
    assert "agro.plan.sign" not in piloto
    assert "agro.plan.sign" in responsavel


async def test_papel_semeado_nao_e_refeito_na_subida_seguinte(
    client: AsyncClient, loja: Loja
) -> None:
    """Semente é ponto de partida, não configuração imposta para sempre — ADR 0010.

    Sem isto, a primeira vez que a loja ajustasse o papel do operador, a subida seguinte
    desfaria o ajuste e ninguém entenderia por quê.
    """
    operador = await _papel(client, loja, OPERADOR)

    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        # A loja decide tirar a abertura de caixa do operador.
        await session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == uuid.UUID(operador["id"]),
                RolePermission.permission == "pdv.caixa.abrir",
            )
        )

    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        criados = await garantir_papeis_sugeridos(
            session, tenant_id=loja.tenant_id, ativos=["comercial", "pdv"]
        )

    assert criados == []
    depois = await _papel(client, loja, OPERADOR)
    assert "pdv.caixa.abrir" not in depois["permissoes"]


async def test_papel_que_falta_e_criado_em_empresa_que_ja_existia(
    client: AsyncClient, loja: Loja
) -> None:
    """É o caso de quem já usava o PDV antes de ele passar a sugerir papéis."""
    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        await session.execute(
            delete(Role).where(Role.tenant_id == loja.tenant_id, Role.name == OPERADOR)
        )

    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        criados = await garantir_papeis_sugeridos(
            session, tenant_id=loja.tenant_id, ativos=["comercial", "pdv"]
        )

    assert criados == [OPERADOR]


async def test_dono_cria_operador_e_ele_entra_com_o_que_o_papel_da(
    client: AsyncClient, loja: Loja
) -> None:
    criado = await _criar(client, loja)
    assert criado.status_code == 201, criado.text
    corpo = criado.json()
    assert corpo["must_change_password"] is True
    assert [p["name"] for p in corpo["papeis"]] == [OPERADOR]

    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    assert entrada.status_code == 200, entrada.text

    sessao = (
        await client.get(f"{BASE}/auth/me", headers=_auth(entrada.json()["access_token"]))
    ).json()
    assert "pdv.venda.finalizar" in sessao["permissions"]
    assert "pdv.caixa.fechar" not in sessao["permissions"]
    # A tela precisa saber na entrada que a senha ainda é a que o dono escolheu.
    assert sessao["user"]["must_change_password"] is True


async def test_operador_nao_administra_a_equipe(client: AsyncClient, loja: Loja) -> None:
    corpo = (await _criar(client, loja)).json()
    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    token = entrada.json()["access_token"]

    recusado = await client.post(
        f"{BASE}/users",
        headers=_auth(token),
        json={
            "email": f"outro-{uuid.uuid4().hex[:6]}@teste-decko.com.br",
            "full_name": "Outro",
            "senha_inicial": SENHA,
            "papeis": [],
        },
    )
    assert recusado.status_code == 403, recusado.text


async def test_operador_nao_alcanca_o_relatorio_do_dia(client: AsyncClient, loja: Loja) -> None:
    """O papel some do menu, mas quem recusa de verdade é o servidor.

    O relatório soma o dia inteiro entre operadores e mostra o esperado em espécie. Deixar
    o operador alcançá-lo entregaria o número antes da contagem, que é o mesmo vazamento
    que a conferência cega da ADR 0008 existe para impedir.
    """
    corpo = (await _criar(client, loja)).json()
    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    token = entrada.json()["access_token"]
    periodo = {"de": "2026-11-10T00:00:00-03:00", "ate": "2026-11-10T23:59:59-03:00"}

    recusado = await client.get("/api/v1/pdv/conferencia", headers=_auth(token), params=periodo)
    assert recusado.status_code == 403, recusado.text

    # E o dono alcança, para o teste não passar por o endpoint estar quebrado para todos.
    permitido = await client.get(
        "/api/v1/pdv/conferencia", headers=_auth(loja.token), params=periodo
    )
    assert permitido.status_code == 200, permitido.text


async def test_troca_de_senha_tira_a_senha_que_o_dono_escolheu(
    client: AsyncClient, loja: Loja
) -> None:
    """Enquanto o dono souber a senha do operador, "quem fez" é sempre contestável."""
    corpo = (await _criar(client, loja)).json()
    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    token = entrada.json()["access_token"]

    trocada = await client.post(
        f"{BASE}/auth/senha",
        headers=_auth(token),
        json={"senha_atual": SENHA, "nova_senha": NOVA_SENHA},
    )
    assert trocada.status_code == 204, trocada.text

    # A senha antiga, que o dono conhece, deixa de servir.
    velha = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    assert velha.status_code == 401

    nova = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": NOVA_SENHA},
    )
    assert nova.status_code == 200, nova.text
    sessao = (
        await client.get(f"{BASE}/auth/me", headers=_auth(nova.json()["access_token"]))
    ).json()
    assert sessao["user"]["must_change_password"] is False


async def test_troca_de_senha_confere_a_atual(client: AsyncClient, loja: Loja) -> None:
    """Terminal deixado aberto no balcão não pode virar tomada de conta."""
    corpo = (await _criar(client, loja)).json()
    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )

    recusada = await client.post(
        f"{BASE}/auth/senha",
        headers=_auth(entrada.json()["access_token"]),
        json={"senha_atual": "chute", "nova_senha": NOVA_SENHA},
    )
    assert recusada.status_code == 422, recusada.text


async def test_email_repetido_na_mesma_empresa_e_recusado(client: AsyncClient, loja: Loja) -> None:
    email = f"repetido-{uuid.uuid4().hex[:6]}@teste-decko.com.br"
    assert (await _criar(client, loja, email=email)).status_code == 201

    segunda = await _criar(client, loja, email=email)
    assert segunda.status_code == 422
    assert "Já existe" in segunda.json()["detail"]


async def test_ninguem_troca_os_proprios_papeis(client: AsyncClient, loja: Loja) -> None:
    """Quem tirasse de si a administração ficaria trancado fora da própria empresa."""
    usuarios = (await client.get(f"{BASE}/users", headers=_auth(loja.token))).json()
    dono = next(u for u in usuarios if u["email"] == loja.email)

    recusado = await client.put(
        f"{BASE}/users/{dono['id']}/papeis", headers=_auth(loja.token), json={"papeis": []}
    )
    assert recusado.status_code == 422

    desligar = await client.post(
        f"{BASE}/users/{dono['id']}/situacao", headers=_auth(loja.token), params={"ativo": False}
    )
    assert desligar.status_code == 422


async def test_desligar_o_acesso_impede_a_entrada(client: AsyncClient, loja: Loja) -> None:
    corpo = (await _criar(client, loja)).json()

    desligado = await client.post(
        f"{BASE}/users/{corpo['id']}/situacao",
        headers=_auth(loja.token),
        params={"ativo": False},
    )
    assert desligado.status_code == 200, desligado.text
    assert desligado.json()["is_active"] is False

    recusado = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    assert recusado.status_code == 401


async def test_trocar_o_papel_muda_o_que_a_pessoa_alcanca(client: AsyncClient, loja: Loja) -> None:
    corpo = (await _criar(client, loja)).json()
    supervisor = await _papel(client, loja, SUPERVISOR)

    trocado = await client.put(
        f"{BASE}/users/{corpo['id']}/papeis",
        headers=_auth(loja.token),
        json={"papeis": [supervisor["id"]]},
    )
    assert trocado.status_code == 200, trocado.text
    # Substitui, não acrescenta: quem desmarca na tela espera que saia.
    assert [p["name"] for p in trocado.json()["papeis"]] == [SUPERVISOR]

    entrada = await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": corpo["email"], "password": SENHA},
    )
    sessao = (
        await client.get(f"{BASE}/auth/me", headers=_auth(entrada.json()["access_token"]))
    ).json()
    assert "pdv.caixa.fechar" in sessao["permissions"]


async def test_a_trilha_registra_quem_criou_e_nunca_a_senha(
    client: AsyncClient, loja: Loja
) -> None:
    corpo = (await _criar(client, loja)).json()

    async with SessionFactory() as session:
        await bind_tenant(session, loja.tenant_id)
        linha = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == loja.tenant_id,
                    AuditLog.action == "user.create",
                    AuditLog.entity_id == corpo["id"],
                )
            )
        ).scalar_one()

    assert linha.data is not None
    assert linha.data["email"] == corpo["email"]
    # Senha não entra na trilha em forma nenhuma — ver o cabeçalho de `audit.py`.
    assert SENHA not in str(linha.data)


# --------------------------------------------------------- devolver o acesso de quem esqueceu
#
# Até 22/12/2026 esquecer a senha era definitivo: `PATCH /users/{id}` só renomeava, e a
# troca exige a senha atual — justamente a que a pessoa não tem. A única saída era criar
# uma segunda conta, o que parte a trilha de auditoria em duas identidades.
# ADR 0027.


async def _entrar(client: AsyncClient, loja: Loja, email: str, senha: str):
    return await client.post(
        f"{BASE}/auth/login",
        json={"tenant_slug": loja.slug, "email": email, "password": senha},
    )


async def test_dono_devolve_o_acesso_a_quem_esqueceu_a_senha(
    client: AsyncClient, loja: Loja
) -> None:
    """O caso que acontece na primeira semana de uso: operador esquece a senha."""
    corpo = (await _criar(client, loja)).json()

    redefinida = await client.post(
        f"{BASE}/users/{corpo['id']}/senha",
        headers=_auth(loja.token),
        json={"nova_senha": NOVA_SENHA},
    )
    assert redefinida.status_code == 200, redefinida.text

    velha = await _entrar(client, loja, corpo["email"], SENHA)
    assert velha.status_code == 401

    nova = await _entrar(client, loja, corpo["email"], NOVA_SENHA)
    assert nova.status_code == 200, nova.text


async def test_quem_teve_a_senha_redefinida_troca_ao_entrar(
    client: AsyncClient, loja: Loja
) -> None:
    """Senão o dono passa a saber a senha de quem opera o caixa, e a trilha vira suposição.

    O operador já tinha trocado a senha antes de esquecê-la — `must_change_password` estava
    desligado. A redefinição precisa ligá-lo de novo.
    """
    corpo = (await _criar(client, loja)).json()
    primeira = await _entrar(client, loja, corpo["email"], SENHA)
    await client.post(
        f"{BASE}/auth/senha",
        headers=_auth(primeira.json()["access_token"]),
        json={"senha_atual": SENHA, "nova_senha": NOVA_SENHA},
    )

    outra = "terceira-senha-local-de-teste-789"
    await client.post(
        f"{BASE}/users/{corpo['id']}/senha",
        headers=_auth(loja.token),
        json={"nova_senha": outra},
    )

    entrada = await _entrar(client, loja, corpo["email"], outra)
    sessao = (
        await client.get(f"{BASE}/auth/me", headers=_auth(entrada.json()["access_token"]))
    ).json()
    assert sessao["user"]["must_change_password"] is True


async def test_redefinir_derruba_a_sessao_que_estava_aberta(
    client: AsyncClient, loja: Loja
) -> None:
    """Se a redefinição foi porque alguém tomou a conta, quem tomou tem de cair junto.

    O refresh token é o que sobrevive à troca do access token: deixá-lo vivo faria da
    redefinição uma falsa sensação de segurança.
    """
    corpo = (await _criar(client, loja)).json()
    entrada = (await _entrar(client, loja, corpo["email"], SENHA)).json()

    # A sessão funciona antes.
    antes = await client.post(
        f"{BASE}/auth/refresh", json={"refresh_token": entrada["refresh_token"]}
    )
    assert antes.status_code == 200, antes.text

    redefinida = await client.post(
        f"{BASE}/users/{corpo['id']}/senha",
        headers=_auth(loja.token),
        json={"nova_senha": NOVA_SENHA},
    )
    assert redefinida.json()["sessoes_encerradas"] >= 1

    depois = await client.post(
        f"{BASE}/auth/refresh", json={"refresh_token": antes.json()["refresh_token"]}
    )
    assert depois.status_code == 401


async def test_operador_nao_redefine_a_senha_de_ninguem(client: AsyncClient, loja: Loja) -> None:
    """Redefinir a senha de alguém é poder entrar na conta dessa pessoa."""
    alvo = (await _criar(client, loja)).json()
    outro = (await _criar(client, loja)).json()
    entrada = await _entrar(client, loja, outro["email"], SENHA)

    recusada = await client.post(
        f"{BASE}/users/{alvo['id']}/senha",
        headers=_auth(entrada.json()["access_token"]),
        json={"nova_senha": NOVA_SENHA},
    )
    assert recusada.status_code == 403, recusada.text


async def test_ver_e_renomear_a_equipe_nao_da_direito_a_redefinir_senha(
    client: AsyncClient, loja: Loja
) -> None:
    """Administrar a equipe e poder entrar na conta de alguém são poderes diferentes.

    O teste acima não bastava: o operador também não tem `core.user.read`, então trocar a
    exigência da rota por uma permissão mais fraca continuaria recusando aquele operador —
    e a troca passaria despercebida. Aqui a pessoa tem `read` e `update` **e não tem**
    `core.user.senha`; se a rota exigir menos do que exige, ela entra. ADR 0027, decisão 4.
    """
    alvo = (await _criar(client, loja)).json()
    gerente = (await _criar(client, loja)).json()
    papel = await _papel(client, loja, OPERADOR)

    async with SessionFactory() as session, session.begin():
        await bind_tenant(session, loja.tenant_id)
        for permissao in ("core.user.read", "core.user.update", "core.user.create"):
            session.add(
                RolePermission(
                    tenant_id=loja.tenant_id,
                    role_id=uuid.UUID(papel["id"]),
                    permission=permissao,
                )
            )

    entrada = await _entrar(client, loja, gerente["email"], SENHA)
    token = entrada.json()["access_token"]

    # Ela realmente administra a equipe: renomear passa.
    renomeou = await client.patch(
        f"{BASE}/users/{alvo['id']}",
        headers=_auth(token),
        json={"full_name": "Nome Trocado"},
    )
    assert renomeou.status_code == 200, renomeou.text

    # E mesmo assim não redefine a senha de ninguém.
    recusada = await client.post(
        f"{BASE}/users/{alvo['id']}/senha",
        headers=_auth(token),
        json={"nova_senha": NOVA_SENHA},
    )
    assert recusada.status_code == 403, recusada.text


async def test_a_propria_senha_nao_se_redefine_por_aqui(client: AsyncClient, loja: Loja) -> None:
    """Quem está autenticado sabe a senha atual: o caminho dele é a troca, que a confere."""
    eu = (await client.get(f"{BASE}/auth/me", headers=_auth(loja.token))).json()["user"]

    recusada = await client.post(
        f"{BASE}/users/{eu['id']}/senha",
        headers=_auth(loja.token),
        json={"nova_senha": NOVA_SENHA},
    )
    assert recusada.status_code == 422, recusada.text


async def test_a_trilha_registra_a_redefinicao_e_nunca_a_senha(
    client: AsyncClient, loja: Loja
) -> None:
    corpo = (await _criar(client, loja)).json()
    await _entrar(client, loja, corpo["email"], SENHA)
    await client.post(
        f"{BASE}/users/{corpo['id']}/senha",
        headers=_auth(loja.token),
        json={"nova_senha": NOVA_SENHA},
    )

    async with SessionFactory() as session:
        await bind_tenant(session, loja.tenant_id)
        linha = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == loja.tenant_id,
                    AuditLog.action == "user.password.reset",
                    AuditLog.entity_id == corpo["id"],
                )
            )
        ).scalar_one()

    assert linha.data is not None
    assert linha.data["sessoes_encerradas"] >= 1
    assert NOVA_SENHA not in str(linha.data)
