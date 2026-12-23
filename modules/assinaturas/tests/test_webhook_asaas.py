"""O webhook do Asaas: a porta pela qual o dinheiro avisa que entrou.

Esta é a única rota do módulo que responde a quem não fez login, e por isso é a que mais
precisa de teste. O que cada caso aqui protege:

- **Token.** Sem ele, ou errado, a resposta é 401 — e é a mesma nos dois casos, para não
  contar a quem sondou se o token existe.
- **Evento repetido não cobra duas vezes.** A documentação do Asaas afirma entrega *pelo
  menos uma vez*; sem a trava, um ``PAYMENT_RECEIVED`` reenviado baixaria de novo.
- **``CONFIRMED`` não é ``RECEIVED``.** O primeiro é pagamento feito com saldo ainda
  indisponível, e no cartão vem 32 dias antes do segundo. Baixar nele seria dizer que o
  dinheiro chegou quando ele ainda pode não chegar.
- **Cobrança que não casa não é adivinhada.** Fica registrada como ``nao_casado``, e nada é
  pago — num módulo que decide quem perde acesso por inadimplência, errar a cobrança é errar
  o bloqueio de quem pagou.

Decisões: `docs/adr/0030-recebimento-da-assinatura-pela-plataforma.md`.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from decko.db import SessionFactory, bind_tenant
from decko.main import create_app
from decko_modules.assinaturas.models import (
    Cobranca,
    EventoAsaas,
    StatusCobranca,
    VinculoAsaas,
)
from decko_modules.core.cli import _bootstrap
from decko_modules.core.models import Tenant

PASSWORD = "senha-local-de-teste-123"
CORE = "/api/v1/core"
CLIENTES = "/api/v1/clientes"
ASSINATURAS = "/api/v1/assinaturas"
WEBHOOK = f"{ASSINATURAS}/webhook/asaas"

TOKEN = "token-de-teste-do-webhook-nao-e-segredo-real"
VENCIMENTO = date(2026, 3, 10)


@dataclass
class Cenario:
    client: AsyncClient
    tenant_id: uuid.UUID
    token: str
    assinatura_id: uuid.UUID
    sub_asaas: str

    @property
    def auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest_asyncio.fixture
async def cenario(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Cenario]:
    """Uma empresa com assinatura, cobrança de março em aberto e vínculo com o Asaas.

    As três variáveis entram **antes** de montar a aplicação, e o cache de ``get_settings``
    é limpo nas duas pontas: sem isso o ajuste de um teste vazaria para o seguinte.
    """
    from decko import config

    monkeypatch.setenv("DECKO_ASAAS_API_URL", "https://api-sandbox.asaas.com")
    monkeypatch.setenv("DECKO_ASAAS_API_KEY", "chave-de-teste")
    monkeypatch.setenv("DECKO_ASAAS_WEBHOOK_TOKEN", TOKEN)
    config.get_settings.cache_clear()

    sufixo = uuid.uuid4().hex[:8]
    slug = f"asaas-{sufixo}"
    email = f"dono-{sufixo}@teste-decko.com.br"

    async with SessionFactory() as session, session.begin():
        tenant, user, _ = await _bootstrap(
            session,
            tenant_name="Decko de Teste",
            tenant_slug=slug,
            admin_email=email,
            admin_name="Dono",
            password=PASSWORD,
            modules=["clientes", "assinaturas"],
        )
        tenant_id = tenant.id
        user.is_platform_admin = True

    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as http:
        login = await http.post(
            f"{CORE}/auth/login",
            json={"tenant_slug": slug, "email": email, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

        cliente = await http.post(
            f"{CLIENTES}/clientes", headers=auth, json={"nome": "Mercado do Zé", "tipo": "juridica"}
        )
        plano = await http.post(
            f"{ASSINATURAS}/planos",
            headers=auth,
            json={"nome": f"Mensal {sufixo[:4]}", "preco_mensal": "149.90"},
        )
        assinatura = await http.post(
            f"{ASSINATURAS}/assinaturas",
            headers=auth,
            json={
                "cliente_id": cliente.json()["id"],
                "plano_id": plano.json()["id"],
                "inicio": "2026-01-01",
                "dia_vencimento": 10,
            },
        )
        assert assinatura.status_code == 201, assinatura.text
        assinatura_id = uuid.UUID(assinatura.json()["id"])

        gerada = await http.post(
            f"{ASSINATURAS}/cobrancas/gerar", headers=auth, json={"ano": 2026, "mes": 3}
        )
        assert gerada.status_code in (200, 201), gerada.text

        sub_asaas = f"sub_{sufixo}"
        async with SessionFactory() as session, session.begin():
            session.add(
                VinculoAsaas(
                    asaas_subscription_id=sub_asaas,
                    tenant_id=tenant_id,
                    assinatura_id=assinatura_id,
                )
            )

        try:
            yield Cenario(
                client=http,
                tenant_id=tenant_id,
                token=login.json()["access_token"],
                assinatura_id=assinatura_id,
                sub_asaas=sub_asaas,
            )
        finally:
            async with SessionFactory() as session, session.begin():
                await session.execute(
                    delete(VinculoAsaas).where(VinculoAsaas.tenant_id == tenant_id)
                )
                await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
            config.get_settings.cache_clear()


def _evento(
    cenario: Cenario,
    *,
    evento: str = "PAYMENT_RECEIVED",
    vencimento: date = VENCIMENTO,
    evento_id: str | None = None,
    sub: str | None = None,
) -> dict[str, object]:
    """O corpo como o Asaas manda, com os campos que a integração lê.

    Vai de propósito com campos a mais (``netValue``, ``invoiceUrl``): a doc deles pede
    explicitamente que a integração não quebre quando aparecer atributo novo.
    """
    return {
        "id": evento_id or f"evt_{uuid.uuid4().hex[:12]}",
        "event": evento,
        "dateCreated": "2026-03-10 09:12:00",
        "account": {"id": "acc_1", "ownerId": "own_1"},
        "payment": {
            "object": "payment",
            "id": f"pay_{uuid.uuid4().hex[:10]}",
            "subscription": sub if sub is not None else cenario.sub_asaas,
            "dueDate": vencimento.isoformat(),
            "paymentDate": vencimento.isoformat(),
            "value": 149.90,
            "netValue": 147.91,
            "billingType": "PIX",
            "status": "RECEIVED",
            "invoiceUrl": "https://exemplo.invalido/i/1",
        },
    }


async def _cobranca_de_marco(cenario: Cenario) -> Cobranca | None:
    async with SessionFactory() as session:
        await bind_tenant(session, cenario.tenant_id)
        return await session.scalar(
            select(Cobranca)
            .where(Cobranca.assinatura_id == cenario.assinatura_id)
            .where(Cobranca.vencimento == VENCIMENTO)
        )


async def _eventos(evento_id: str) -> list[EventoAsaas]:
    async with SessionFactory() as session:
        linhas = await session.scalars(
            select(EventoAsaas).where(EventoAsaas.asaas_event_id == evento_id)
        )
        return list(linhas)


# ---------------------------------------------------------------- a porta


async def test_sem_token_recusa(cenario: Cenario) -> None:
    resposta = await cenario.client.post(WEBHOOK, json=_evento(cenario))
    assert resposta.status_code == 401


async def test_token_errado_recusa(cenario: Cenario) -> None:
    resposta = await cenario.client.post(
        WEBHOOK, json=_evento(cenario), headers={"asaas-access-token": "token-errado"}
    )
    assert resposta.status_code == 401


async def test_token_errado_nao_baixa_nada(cenario: Cenario) -> None:
    """A recusa é antes de qualquer efeito, não depois."""
    await cenario.client.post(
        WEBHOOK, json=_evento(cenario), headers={"asaas-access-token": "token-errado"}
    )
    cobranca = await _cobranca_de_marco(cenario)
    assert cobranca is not None
    assert cobranca.status is StatusCobranca.ABERTA


async def test_sem_configuracao_responde_503(
    cenario: Cenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Instalação sem Asaas não diz "recebi" a quem não foi atendido."""
    from decko import config

    monkeypatch.setenv("DECKO_ASAAS_API_KEY", "")
    config.get_settings.cache_clear()
    resposta = await cenario.client.post(
        WEBHOOK, json=_evento(cenario), headers={"asaas-access-token": TOKEN}
    )
    assert resposta.status_code == 503


# ---------------------------------------------------------------- o que o evento faz


async def test_pagamento_recebido_baixa_a_cobranca(cenario: Cenario) -> None:
    resposta = await cenario.client.post(
        WEBHOOK, json=_evento(cenario), headers={"asaas-access-token": TOKEN}
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["resultado"] == "baixada"

    cobranca = await _cobranca_de_marco(cenario)
    assert cobranca is not None
    assert cobranca.status is StatusCobranca.PAGA
    assert cobranca.pago_em == VENCIMENTO
    assert cobranca.forma_pagamento == "pix"


async def test_o_mesmo_evento_duas_vezes_nao_cobra_duas_vezes(cenario: Cenario) -> None:
    """A trava que a entrega *pelo menos uma vez* do Asaas exige."""
    corpo = _evento(cenario)
    cabecalho = {"asaas-access-token": TOKEN}

    primeira = await cenario.client.post(WEBHOOK, json=corpo, headers=cabecalho)
    segunda = await cenario.client.post(WEBHOOK, json=corpo, headers=cabecalho)

    assert primeira.json()["resultado"] == "baixada"
    assert segunda.json()["resultado"] == "repetido"
    # 200 na repetição, não erro: a doc avisa que o Asaas pausa a fila após 15 falhas
    # seguidas, e fila parada é pior que evento sem efeito.
    assert segunda.status_code == 200

    assert len(await _eventos(str(corpo["id"]))) == 1


async def test_confirmado_nao_baixa(cenario: Cenario) -> None:
    """``CONFIRMED`` é pagamento feito com saldo ainda indisponível."""
    resposta = await cenario.client.post(
        WEBHOOK,
        json=_evento(cenario, evento="PAYMENT_CONFIRMED"),
        headers={"asaas-access-token": TOKEN},
    )
    assert resposta.json()["resultado"] == "ignorado"

    cobranca = await _cobranca_de_marco(cenario)
    assert cobranca is not None
    assert cobranca.status is StatusCobranca.ABERTA


async def test_vencimento_que_nao_casa_nao_e_adivinhado(cenario: Cenario) -> None:
    """Nenhuma cobrança tem este vencimento, e nenhuma é baixada no lugar dela."""
    resposta = await cenario.client.post(
        WEBHOOK,
        json=_evento(cenario, vencimento=date(2026, 7, 10)),
        headers={"asaas-access-token": TOKEN},
    )
    assert resposta.json()["resultado"] == "nao_casado"

    cobranca = await _cobranca_de_marco(cenario)
    assert cobranca is not None
    assert cobranca.status is StatusCobranca.ABERTA


async def test_assinatura_que_nao_conhecemos_fica_registrada(cenario: Cenario) -> None:
    """Assinatura criada no painel deles, não por aqui: registra e não credita a ninguém."""
    resposta = await cenario.client.post(
        WEBHOOK,
        json=_evento(cenario, sub="sub_que_nao_existe_aqui"),
        headers={"asaas-access-token": TOKEN},
    )
    assert resposta.json()["resultado"] == "sem_vinculo"

    cobranca = await _cobranca_de_marco(cenario)
    assert cobranca is not None
    assert cobranca.status is StatusCobranca.ABERTA


async def test_cobranca_ja_paga_nao_quebra(cenario: Cenario) -> None:
    """Dois eventos diferentes para a mesma cobrança: o segundo não estoura."""
    cabecalho = {"asaas-access-token": TOKEN}
    await cenario.client.post(WEBHOOK, json=_evento(cenario), headers=cabecalho)
    segunda = await cenario.client.post(WEBHOOK, json=_evento(cenario), headers=cabecalho)

    assert segunda.status_code == 200
    assert segunda.json()["resultado"] == "ja_paga"
