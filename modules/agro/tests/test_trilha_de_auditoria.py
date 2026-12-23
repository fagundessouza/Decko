"""A trilha de auditoria no domínio regulado.

O receituário é documento que a legislação exige, assinado por engenheiro agrônomo
inscrito no CREA, e numa fiscalização do MAPA é exatamente o papel que vai ser pedido.
Até 23/12/2026 nada registrava quem o criou, alterou ou amarrou a um planejamento: a
trilha existia e só o núcleo escrevia nela.

Estes testes cobram o que a ``docs/adr/0029-trilha-de-auditoria-fora-do-nucleo.md``
decidiu — inclusive o que **não** deve entrar, que é a parte que some primeiro quando
alguém acrescenta um campo com pressa.

Tudo passa pela API, como no resto dos testes do agro: montar pelo banco provaria que o
modelo aceita a linha, não que a operação real deixa rastro.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from decko.db import SessionFactory, bind_tenant
from decko.main import create_app
from decko_modules.core.cli import _bootstrap
from decko_modules.core.models import AuditLog

BASE = "/api/v1/agro"
PASSWORD = "senha-local-de-teste-123"


@dataclass
class Cenario:
    http: AsyncClient
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    auth: dict[str, str]
    plan_id: str
    client_id: str


@pytest_asyncio.fixture
async def cenario() -> AsyncIterator[Cenario]:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        sufixo = uuid.uuid4().hex[:8]
        slug = f"trilha-{sufixo}"
        email = f"admin-{sufixo}@teste-decko.com.br"

        async with SessionFactory() as session, session.begin():
            tenant, user, _ = await _bootstrap(
                session,
                tenant_name="Pulverizacao da Trilha",
                tenant_slug=slug,
                admin_email=email,
                admin_name="Responsavel",
                password=PASSWORD,
                modules=["agro"],
            )
            tenant_id, user_id = tenant.id, user.id

        entrada = await http.post(
            "/api/v1/core/auth/login",
            json={"tenant_slug": slug, "email": email, "password": PASSWORD},
        )
        assert entrada.status_code == 200, entrada.text
        auth = {"Authorization": f"Bearer {entrada.json()['access_token']}"}

        contratante = await http.post(
            f"{BASE}/clients",
            headers=auth,
            json={"nome": "Fazenda da Trilha", "cpf_cnpj": "12345678000195"},
        )
        assert contratante.status_code == 201, contratante.text

        propriedade = await http.post(
            f"{BASE}/properties",
            headers=auth,
            json={
                "client_id": contratante.json()["id"],
                "nome": "Talhao Unico",
                "municipio": "Jatai",
                "uf": "GO",
                "latitude": -17.8814,
                "longitude": -51.7214,
            },
        )
        assert propriedade.status_code == 201, propriedade.text

        plano = await http.post(
            f"{BASE}/plans",
            headers=auth,
            json={
                "client_id": contratante.json()["id"],
                "property_id": propriedade.json()["id"],
                "numero": f"PL-{sufixo}",
                "data": "2026-12-23",
            },
        )
        assert plano.status_code == 201, plano.text

        yield Cenario(
            http=http,
            tenant_id=tenant_id,
            user_id=user_id,
            auth=auth,
            plan_id=plano.json()["id"],
            client_id=contratante.json()["id"],
        )


async def _trilha(tenant_id: uuid.UUID, prefixo: str) -> list[AuditLog]:
    """As linhas da trilha daquela empresa, sob o mesmo isolamento da aplicação."""
    async with SessionFactory() as session:
        await bind_tenant(session, tenant_id)
        linhas = await session.execute(
            select(AuditLog)
            .where(AuditLog.action.like(f"{prefixo}%"))
            .order_by(AuditLog.created_at)
        )
        return list(linhas.scalars().all())


@pytest.mark.asyncio
async def test_criar_planejamento_deixa_rastro(cenario: Cenario) -> None:
    linhas = await _trilha(cenario.tenant_id, "agro.plan.create")
    assert len(linhas) == 1, "criar planejamento não registrou nada"

    linha = linhas[0]
    assert linha.entity == "plan"
    assert linha.entity_id == cenario.plan_id
    # Sem autor, a trilha diz que algo mudou e não diz por quem — que é metade do ponto.
    assert linha.user_id == cenario.user_id
    assert linha.tenant_id == cenario.tenant_id


@pytest.mark.asyncio
async def test_criar_receituario_deixa_rastro_com_o_numero(cenario: Cenario) -> None:
    resposta = await cenario.http.post(
        f"{BASE}/prescriptions",
        headers=cenario.auth,
        json={
            "numero": "RA-2026-0042",
            "agronomo_nome": "Responsavel Tecnica",
            "agronomo_crea": "GO-12345",
            "emitido_em": "2026-12-20",
        },
    )
    assert resposta.status_code == 201, resposta.text

    linhas = await _trilha(cenario.tenant_id, "agro.prescription.create")
    assert len(linhas) == 1, "o receituário nasceu sem deixar rastro"
    assert linhas[0].entity_id == resposta.json()["id"]
    assert linhas[0].data == {"numero": "RA-2026-0042"}


@pytest.mark.asyncio
async def test_a_trilha_do_receituario_nao_leva_o_agronomo(cenario: Cenario) -> None:
    """O nome e o CREA já estão no receituário, com a proteção dele.

    A trilha registra **o que aconteceu**, e não uma segunda cópia do dado pessoal. É a
    mesma regra que ``core/audit.py`` aplica à autenticação, e a ADR 0029 estende.
    """
    await cenario.http.post(
        f"{BASE}/prescriptions",
        headers=cenario.auth,
        json={
            "numero": "RA-2026-0099",
            "agronomo_nome": "Maria da Silva Agronoma",
            "agronomo_crea": "GO-98765",
            "emitido_em": "2026-12-20",
        },
    )

    linhas = await _trilha(cenario.tenant_id, "agro.prescription")
    inteiro = " ".join(str(linha.data) for linha in linhas)
    for vazamento in ("Maria da Silva Agronoma", "GO-98765"):
        assert vazamento not in inteiro, f"{vazamento!r} vazou para a trilha"


@pytest.mark.asyncio
async def test_alterar_planejamento_registra_os_campos_tocados(cenario: Cenario) -> None:
    resposta = await cenario.http.put(
        f"{BASE}/plans/{cenario.plan_id}",
        headers=cenario.auth,
        json={"area_ha": "42.5", "param_altura_voo_m": "3.5"},
    )
    assert resposta.status_code == 200, resposta.text

    linhas = await _trilha(cenario.tenant_id, "agro.plan.update")
    assert len(linhas) == 1
    campos = linhas[0].data["campos"]
    assert "area_ha" in campos
    assert "param_altura_voo_m" in campos
    # O valor não entra: saber que a área mudou responde à fiscalização; guardar o valor
    # antigo e o novo seria histórico de alteração, que a ADR 0029 separa de propósito.
    assert "42.5" not in str(linhas[0].data)


@pytest.mark.asyncio
async def test_amarrar_receituario_ao_planejamento_deixa_rastro(cenario: Cenario) -> None:
    receita = await cenario.http.post(
        f"{BASE}/prescriptions",
        headers=cenario.auth,
        json={
            "numero": "RA-2026-0500",
            "agronomo_nome": "Responsavel Tecnica",
            "agronomo_crea": "GO-11111",
            "emitido_em": "2026-12-20",
        },
    )
    assert receita.status_code == 201, receita.text

    ligou = await cenario.http.put(
        f"{BASE}/plans/{cenario.plan_id}/prescription",
        headers=cenario.auth,
        json={"prescription_id": receita.json()["id"]},
    )
    assert ligou.status_code == 200, ligou.text

    linhas = await _trilha(cenario.tenant_id, "agro.plan.prescription")
    assert len(linhas) == 1, "amarrar o receituário ao planejamento não deixou rastro"
    assert linhas[0].entity_id == cenario.plan_id
    assert linhas[0].data["prescription_id"] == receita.json()["id"]


@pytest.mark.asyncio
async def test_a_trilha_de_uma_empresa_nao_aparece_na_outra(cenario: Cenario) -> None:
    """A trilha é tabela com RLS como as outras, e isto cobra que continue sendo."""
    outro = uuid.uuid4()
    linhas = await _trilha(outro, "agro.")
    assert linhas == [], "a trilha de outra empresa vazou"
