"""O pedido de contato vindo da página pública.

É a porta mais aberta do sistema: formulário sem login, na internet. Quem preenche ainda
não tem conta — é o começo da conversa, não o uso do sistema.

O que está sob teste é o que essa abertura exige em troca: a armadilha que pega robô sem
castigar gente, o teto por IP, o consentimento que autoriza o contato depois, e o silêncio
da resposta — uma rota pública que contasse o que já existe aqui dentro viraria um jeito
de descobrir quem é cliente do Decko perguntando de fora.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from decko.db import SessionFactory
from decko.main import create_app
from decko_modules.core import service
from decko_modules.core.cli import _bootstrap
from decko_modules.core.models import Lead, Tenant, User

CORE = "/api/v1/core"
SENHA = "senha-local-de-teste-123"


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as http:
        yield http


@pytest_asyncio.fixture(autouse=True)
async def sem_leads() -> AsyncIterator[None]:
    """A tabela vive fora da fronteira de empresa: a limpeza é explícita."""
    async with SessionFactory() as session, session.begin():
        await session.execute(delete(Lead))
    yield
    async with SessionFactory() as session, session.begin():
        await session.execute(delete(Lead))


@pytest_asyncio.fixture
async def dono(client: AsyncClient) -> AsyncIterator[dict[str, str]]:
    """Quem vende o Decko: é só ele que enxerga os pedidos de contato."""
    sufixo = uuid.uuid4().hex[:8]
    slug = f"plataforma-{sufixo}"
    email = f"dono-{sufixo}@teste-decko.com.br"

    async with SessionFactory() as session, session.begin():
        tenant, user, _ = await _bootstrap(
            session,
            tenant_name="Dona da plataforma",
            tenant_slug=slug,
            admin_email=email,
            admin_name="Dono",
            password=SENHA,
            modules=[],
        )
        tenant_id = tenant.id
        usuario = await session.get(User, user.id)
        assert usuario is not None
        usuario.is_platform_admin = True

    entrada = await client.post(
        f"{CORE}/auth/login",
        json={"tenant_slug": slug, "email": email, "password": SENHA},
    )
    assert entrada.status_code == 200, entrada.text
    try:
        yield {"Authorization": f"Bearer {entrada.json()['access_token']}"}
    finally:
        async with SessionFactory() as session, session.begin():
            await session.execute(delete(Tenant).where(Tenant.id == tenant_id))


def _pedido(**sobre: object) -> dict[str, object]:
    return {
        "nome": "Maria da Lavoura",
        "email": "maria@fazendadoteste.com.br",
        "empresa": "Fazenda do Teste",
        "telefone": "64999990000",
        "segmento": "agro",
        "mensagem": "Quero conhecer o sistema.",
        "origem": "busca-google",
        "consentimento": True,
        **sobre,
    }


# ----------------------------------------------------------------- receber


async def test_o_pedido_de_contato_entra_sem_login(client: AsyncClient) -> None:
    """Quem preenche ainda não tem conta: exigir login aqui seria exigir que o cliente
    já fosse cliente para poder virar cliente."""
    resposta = await client.post(f"{CORE}/leads", json=_pedido())

    assert resposta.status_code == 201, resposta.text
    assert resposta.json() == {"recebido": True}

    async with SessionFactory() as session:
        lead = (await session.execute(select(Lead))).scalars().one()
    assert lead.nome == "Maria da Lavoura"
    assert lead.origem == "busca-google"
    # A hora do consentimento é o que autoriza o contato depois.
    assert lead.consentimento_em is not None


async def test_sem_consentimento_nao_entra(client: AsyncClient) -> None:
    """Sem aceite não há base legal para ligar de volta, então não há o que guardar."""
    resposta = await client.post(f"{CORE}/leads", json=_pedido(consentimento=False))

    assert resposta.status_code == 422, resposta.text
    async with SessionFactory() as session:
        assert (await session.execute(select(Lead))).scalars().all() == []


async def test_e_mail_que_nao_e_e_mail_e_recusado(client: AsyncClient) -> None:
    resposta = await client.post(f"{CORE}/leads", json=_pedido(email="isto nao e email"))

    assert resposta.status_code == 422, resposta.text


# ----------------------------------------------------------------- conter robô


async def test_o_campo_armadilha_engole_o_robo(client: AsyncClient) -> None:
    """Resposta de sucesso, e nada gravado.

    Devolver erro ensinaria o robô a contornar; devolver "obrigado" o manda embora achando
    que conseguiu. É o oposto do CAPTCHA, que empurra o custo do nosso spam para a
    paciência de quem quer falar com a gente.
    """
    resposta = await client.post(f"{CORE}/leads", json=_pedido(site="http://spam.exemplo"))

    assert resposta.status_code == 201, resposta.text
    assert resposta.json() == {"recebido": True}
    async with SessionFactory() as session:
        assert (await session.execute(select(Lead))).scalars().all() == []


async def test_enxurrada_do_mesmo_lugar_e_contida(client: AsyncClient) -> None:
    """Gente não manda dez pedidos numa hora; robô manda mil."""
    cabecalho = {"CF-Connecting-IP": "203.0.113.7"}
    for _ in range(service.LEADS_POR_HORA):
        aceito = await client.post(f"{CORE}/leads", json=_pedido(), headers=cabecalho)
        assert aceito.status_code == 201, aceito.text

    recusado = await client.post(f"{CORE}/leads", json=_pedido(), headers=cabecalho)

    assert recusado.status_code == 422, recusado.text
    assert "vários pedidos" in recusado.json()["detail"]


async def test_o_teto_e_por_lugar_e_nao_global(client: AsyncClient) -> None:
    """Um robô não pode calar a página para o resto do mundo."""
    for _ in range(service.LEADS_POR_HORA):
        await client.post(
            f"{CORE}/leads", json=_pedido(), headers={"CF-Connecting-IP": "203.0.113.7"}
        )

    de_outro = await client.post(
        f"{CORE}/leads", json=_pedido(), headers={"CF-Connecting-IP": "198.51.100.9"}
    )

    assert de_outro.status_code == 201, de_outro.text


# ----------------------------------------------------------------- ver e exportar


async def test_so_quem_vende_o_decko_enxerga_os_pedidos(
    client: AsyncClient, dono: dict[str, str]
) -> None:
    await client.post(f"{CORE}/leads", json=_pedido())

    sem_credencial = await client.get(f"{CORE}/plataforma/leads")
    assert sem_credencial.status_code == 401, sem_credencial.text

    com_credencial = await client.get(f"{CORE}/plataforma/leads", headers=dono)
    assert com_credencial.status_code == 200, com_credencial.text
    assert com_credencial.json()[0]["email"] == "maria@fazendadoteste.com.br"


async def test_a_lista_de_pendentes_e_a_pergunta_da_manha(
    client: AsyncClient, dono: dict[str, str]
) -> None:
    await client.post(f"{CORE}/leads", json=_pedido())
    await client.post(f"{CORE}/leads", json=_pedido(email="outro@fazendadoteste.com.br"))

    primeiro = (await client.get(f"{CORE}/plataforma/leads", headers=dono)).json()[0]
    atendido = await client.put(
        f"{CORE}/plataforma/leads/{primeiro['id']}",
        headers=dono,
        json={"atendido": True, "observacao": "Falei por WhatsApp; quer demonstração."},
    )
    assert atendido.status_code == 200, atendido.text
    assert atendido.json()["atendido_em"] is not None

    pendentes = await client.get(f"{CORE}/plataforma/leads?pendentes=true", headers=dono)
    assert [lead["id"] for lead in pendentes.json()] == [
        lead["id"]
        for lead in (await client.get(f"{CORE}/plataforma/leads", headers=dono)).json()
        if lead["atendido_em"] is None
    ]
    assert len(pendentes.json()) == 1


async def test_a_planilha_abre_no_excel_em_portugues(
    client: AsyncClient, dono: dict[str, str]
) -> None:
    """Ponto e vírgula e BOM: é o que faz o Excel abrir sem o passo de importação."""
    await client.post(f"{CORE}/leads", json=_pedido())

    planilha = await client.get(f"{CORE}/plataforma/leads.csv", headers=dono)

    assert planilha.status_code == 200, planilha.text
    assert planilha.headers["content-disposition"].endswith('filename="leads-decko.csv"')
    assert planilha.content.startswith("﻿".encode())
    texto = planilha.content.decode("utf-8-sig")
    assert "Nome;Empresa;E-mail" in texto.replace("Recebido em;", "")
    assert "Maria da Lavoura" in texto


async def test_a_resposta_publica_nao_conta_nada_de_dentro(client: AsyncClient) -> None:
    """Dois pedidos com o mesmo e-mail recebem a mesma resposta.

    Dizer "já existe um cadastro com este e-mail" transformaria a página numa forma de
    descobrir quem fala com o Decko, perguntando de fora.
    """
    primeiro = await client.post(f"{CORE}/leads", json=_pedido())
    segundo = await client.post(f"{CORE}/leads", json=_pedido())

    assert primeiro.json() == segundo.json() == {"recebido": True}


# ----------------------------------------------------------------- esquecer o IP


async def test_o_ip_velho_e_esquecido_e_o_pedido_fica(client: AsyncClient) -> None:
    """O IP serve para conter robô na hora; depois é rastro de gente guardado sem motivo."""
    await client.post(f"{CORE}/leads", json=_pedido(), headers={"CF-Connecting-IP": "203.0.113.7"})

    async with SessionFactory() as session, session.begin():
        lead = (await session.execute(select(Lead))).scalars().one()
        lead.created_at = datetime.now(UTC) - timedelta(days=service.DIAS_DE_IP + 1)

    async with SessionFactory() as session, session.begin():
        quantos = await service.esquecer_ip_antigo(session)

    assert quantos == 1
    async with SessionFactory() as session:
        lead = (await session.execute(select(Lead))).scalars().one()
    assert lead.ip is None
    assert lead.nome == "Maria da Lavoura"


# --------------------------------------------------- avisar que chegou pedido


async def test_o_aviso_sai_com_contagem_ramo_e_origem(client: AsyncClient) -> None:
    """E e o que o dono precisa para decidir se abre o painel agora."""
    await client.post(f"{CORE}/leads", json=_pedido())
    await client.post(
        f"{CORE}/leads", json=_pedido(email="outro@fazendadoteste.com.br", segmento="pdv")
    )

    enviados: list[str] = []

    async def enviar(texto: str) -> None:
        enviados.append(texto)

    async with SessionFactory() as session, session.begin():
        aviso = await service.avisar_leads_novos(session, enviar)

    assert aviso is not None
    assert aviso.quantos == 2
    assert len(enviados) == 1
    assert "2 pedidos de contato novos no Decko" in enviados[0]
    assert "agro (1)" in enviados[0]
    assert "pdv (1)" in enviados[0]
    assert "busca-google (2)" in enviados[0]


async def test_o_aviso_nao_leva_dado_de_quem_pediu(client: AsyncClient) -> None:
    """A politica publicada promete que o que a pessoa digita nao sai daqui.

    O aviso vai para servico de notificacao de terceiro. Se este teste quebrar, alguem
    passou a mandar dado pessoal para fora e a promessa virou mentira.
    """
    await client.post(f"{CORE}/leads", json=_pedido(), headers={"CF-Connecting-IP": "203.0.113.9"})

    enviados: list[str] = []

    async def enviar(texto: str) -> None:
        enviados.append(texto)

    async with SessionFactory() as session, session.begin():
        await service.avisar_leads_novos(session, enviar)

    texto = enviados[0]
    for vazamento in (
        "Maria da Lavoura",
        "maria@fazendadoteste.com.br",
        "Fazenda do Teste",
        "64999990000",
        "Quero conhecer o sistema.",
        "203.0.113.9",
    ):
        assert vazamento not in texto, f"dado pessoal vazou no aviso: {vazamento}"


async def test_o_mesmo_pedido_nao_e_avisado_duas_vezes(client: AsyncClient) -> None:
    """O timer roda de cinco em cinco minutos; sem a marca, reavisaria para sempre."""
    await client.post(f"{CORE}/leads", json=_pedido())

    chamadas: list[str] = []

    async def enviar(texto: str) -> None:
        chamadas.append(texto)

    async with SessionFactory() as session, session.begin():
        primeiro = await service.avisar_leads_novos(session, enviar)
    async with SessionFactory() as session, session.begin():
        segundo = await service.avisar_leads_novos(session, enviar)

    assert primeiro is not None
    assert segundo is None
    assert len(chamadas) == 1

    async with SessionFactory() as session:
        lead = (await session.execute(select(Lead))).scalars().one()
    assert lead.avisado_em is not None
    # Avisar nao e atender: quem recebeu o aviso ainda nao falou com a pessoa.
    assert lead.atendido_em is None


async def test_envio_que_falha_nao_marca_e_o_ciclo_seguinte_tenta_de_novo(
    client: AsyncClient,
) -> None:
    """A transacao e que garante isto: envio e marca caem juntos ou passam juntos.

    Prova o que importa de verdade — depois de uma falha de rede o lead continua por
    avisar, entao o proximo ciclo do timer avisa. Nao prova a ordem das linhas dentro da
    funcao, que um teste de mutacao mostrou ser indiferente aqui.
    """
    await client.post(f"{CORE}/leads", json=_pedido())

    async def enviar_quebrado(_: str) -> None:
        raise RuntimeError("rede caiu no meio do aviso")

    with pytest.raises(RuntimeError):
        async with SessionFactory() as session, session.begin():
            await service.avisar_leads_novos(session, enviar_quebrado)

    async with SessionFactory() as session:
        lead = (await session.execute(select(Lead))).scalars().one()
    assert lead.avisado_em is None, "o lead foi marcado mesmo com o envio falhando"

    entregues: list[str] = []

    async def enviar(texto: str) -> None:
        entregues.append(texto)

    async with SessionFactory() as session, session.begin():
        aviso = await service.avisar_leads_novos(session, enviar)

    assert aviso is not None
    assert len(entregues) == 1


async def test_sem_pedido_novo_o_aviso_nao_manda_nada() -> None:
    """Que e o caso quase sempre: o timer roda muito e avisa pouco."""
    chamadas: list[str] = []

    async def enviar(texto: str) -> None:
        chamadas.append(texto)

    async with SessionFactory() as session, session.begin():
        aviso = await service.avisar_leads_novos(session, enviar)

    assert aviso is None
    assert chamadas == []


async def test_duas_execucoes_ao_mesmo_tempo_nao_avisam_o_mesmo_lead(
    client: AsyncClient,
) -> None:
    """Timer atrasado somado a uma execucao manual leriam a mesma lista sem o SKIP LOCKED.

    Nao e simulacao: sao duas conexoes de verdade com o banco, em transacoes separadas,
    sobrepostas no tempo. A primeira segura a transacao aberta enquanto a segunda tenta.
    """
    await client.post(f"{CORE}/leads", json=_pedido())

    primeiro_travou = asyncio.Event()
    segundo_terminou = asyncio.Event()
    enviados_do_primeiro: list[str] = []
    enviados_do_segundo: list[str] = []

    async def primeiro() -> service.AvisoDeLead | None:
        async def enviar(texto: str) -> None:
            enviados_do_primeiro.append(texto)
            # Chegar aqui significa que o SELECT ... FOR UPDATE ja passou, entao as linhas
            # estao trancadas: e a deixa para o segundo corredor tentar.
            primeiro_travou.set()
            # Segura a transacao aberta — e com ela a trava nas linhas — ate o segundo
            # corredor ter tentado. Sem isto os dois nao se sobrepoem de fato.
            await asyncio.wait_for(segundo_terminou.wait(), timeout=15)

        async with SessionFactory() as session, session.begin():
            return await service.avisar_leads_novos(session, enviar)

    async def segundo() -> service.AvisoDeLead | None:
        # So entra depois que o primeiro ja travou as linhas.
        await asyncio.wait_for(primeiro_travou.wait(), timeout=15)

        async def enviar(texto: str) -> None:
            enviados_do_segundo.append(texto)

        try:
            async with SessionFactory() as session, session.begin():
                return await service.avisar_leads_novos(session, enviar)
        finally:
            segundo_terminou.set()

    resultado_primeiro, resultado_segundo = await asyncio.gather(primeiro(), segundo())

    assert resultado_primeiro is not None
    assert resultado_primeiro.quantos == 1
    assert resultado_segundo is None, "o segundo corredor avisou o mesmo lead de novo"
    assert len(enviados_do_primeiro) == 1
    assert enviados_do_segundo == [], "saiu aviso em duplicata"

    async with SessionFactory() as session:
        lead = (await session.execute(select(Lead))).scalars().one()
    assert lead.avisado_em is not None
