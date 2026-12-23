"""As regras da assinatura: o ciclo, o aviso, o bloqueio e o prazo de confiança.

O que estas funções mais fazem é **recusar**. Cobrar duas vezes a mesma competência, dar
baixa numa cobrança já paga, conceder prazo com data que já passou — cada uma dessas é um
erro que ninguém descobre a tempo, e por isso nenhuma passa daqui.

Decisões: ``docs/adr/0013-assinatura-recorrente.md``.
Requisitos: ``docs/discovery/assinaturas-dois-modulos.md``, seções 3 e 5.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decko.db import SessionFactory, bind_tenant
from decko_modules.assinaturas.models import (
    DIAS_DE_AVISO,
    Acesso,
    Assinatura,
    Cobranca,
    EventoAsaas,
    Plano,
    StatusAssinatura,
    StatusCobranca,
    VinculoAsaas,
)
from decko_modules.clientes.models import Cliente


class AssinaturasError(Exception):
    """Erro de regra. Vira 422 na borda."""


# ---------------------------------------------------------------- acesso


def limite_de(cobranca: Cobranca) -> date:
    """O último dia em que esta cobrança ainda não bloqueia.

    São os cinco dias de aviso contados do **vencimento** — não do aviso, porque aviso que
    não chega não pode adiar o relógio para sempre. O prazo de confiança empurra essa data,
    e só para frente: conceder prazo mais curto que o aviso não encurta o aviso.
    """
    padrao = cobranca.vencimento + timedelta(days=DIAS_DE_AVISO)
    if cobranca.prazo_ate is not None and cobranca.prazo_ate > padrao:
        return cobranca.prazo_ate
    return padrao


def acesso_de(cobrancas: list[Cobranca], hoje: date) -> Acesso:
    """O que a assinatura permite hoje, a partir do que está em aberto.

    Derivado, nunca guardado: coluna de estado precisaria de alguém passando para
    atualizá-la, e entre duas passadas estaria errada — ver ADR 0013, decisão 3.

    Manda a cobrança **mais grave**: uma em aberto há dois meses bloqueia, ainda que a
    deste mês nem tenha vencido.
    """
    pior = Acesso.EM_DIA
    for cobranca in cobrancas:
        if cobranca.status is not StatusCobranca.ABERTA:
            continue
        if cobranca.vencimento >= hoje:
            continue
        pior = Acesso.BLOQUEADA if hoje > limite_de(cobranca) else Acesso.EM_AVISO
        if pior is Acesso.BLOQUEADA:
            return pior
    return pior


async def cobrancas_de(session: AsyncSession, assinatura: Assinatura) -> list[Cobranca]:
    resultado = await session.execute(
        select(Cobranca)
        .where(Cobranca.assinatura_id == assinatura.id)
        .order_by(Cobranca.competencia)
    )
    return list(resultado.scalars().all())


# ---------------------------------------------------------------- plano


async def criar_plano(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    nome: str,
    preco_mensal: Decimal,
    descricao: str | None = None,
) -> Plano:
    if preco_mensal < 0:
        raise AssinaturasError("O preço do plano não pode ser negativo.")

    plano = Plano(
        tenant_id=tenant_id,
        nome=nome.strip(),
        preco_mensal=preco_mensal,
        descricao=descricao,
    )
    session.add(plano)
    await session.flush()
    return plano


# ---------------------------------------------------------------- assinatura


async def assinar(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    plano_id: uuid.UUID,
    inicio: date,
    dia_vencimento: int = 10,
) -> Assinatura:
    if not 1 <= dia_vencimento <= 28:
        # Até 28 para existir em fevereiro. Quem vende no dia 31 descobre em março.
        raise AssinaturasError("O dia de vencimento precisa estar entre 1 e 28.")

    cliente = await session.get(Cliente, cliente_id)
    if cliente is None:
        raise AssinaturasError("Cliente não encontrado.")
    if not cliente.ativo:
        raise AssinaturasError(f"'{cliente.nome}' está desativado e não pode assinar.")

    plano = await session.get(Plano, plano_id)
    if plano is None:
        raise AssinaturasError("Plano não encontrado.")
    if not plano.ativo:
        raise AssinaturasError(f"O plano '{plano.nome}' está inativo.")

    repetida = await session.scalar(
        select(Assinatura.id).where(
            Assinatura.cliente_id == cliente_id,
            Assinatura.plano_id == plano_id,
            Assinatura.status == StatusAssinatura.ATIVA,
        )
    )
    if repetida is not None:
        # Quase sempre é engano, e cobrar duas vezes o mesmo plano da mesma pessoa é o tipo
        # de erro que chega como reclamação, não como aviso.
        raise AssinaturasError(f"'{cliente.nome}' já assina o plano '{plano.nome}'.")

    assinatura = Assinatura(
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        plano_id=plano_id,
        inicio=inicio,
        dia_vencimento=dia_vencimento,
    )
    session.add(assinatura)
    await session.flush()
    return assinatura


async def cancelar(session: AsyncSession, *, assinatura: Assinatura) -> Assinatura:
    """Encerra a assinatura. As cobranças dela continuam — cancelar não perdoa dívida."""
    if assinatura.status is StatusAssinatura.CANCELADA:
        raise AssinaturasError("Esta assinatura já está cancelada.")

    assinatura.status = StatusAssinatura.CANCELADA
    assinatura.cancelada_em = datetime.now(UTC)
    await session.flush()
    return assinatura


# ---------------------------------------------------------------- ciclo


async def gerar_competencia(
    session: AsyncSession, *, tenant_id: uuid.UUID, ano: int, mes: int
) -> list[Cobranca]:
    """Gera a cobrança do mês para cada assinatura ativa. Devolve o que criou.

    Operação explícita, e não tarefa agendada: o projeto não tem agendador, e fingir que
    tem seria pior que pedir um clique por mês.

    Repetir não cobra de novo — a competência é única por assinatura, e quem já tem a
    linha é pulado. É o mesmo princípio do dado-semente (ADR 0010): rodar duas vezes não
    pode duplicar.
    """
    if not 1 <= mes <= 12:
        raise AssinaturasError("Mês inválido.")

    competencia = date(ano, mes, 1)
    fim_do_mes = date(ano + (mes // 12), (mes % 12) + 1, 1) - timedelta(days=1)

    ativas = await session.execute(
        select(Assinatura).where(
            Assinatura.tenant_id == tenant_id,
            Assinatura.status == StatusAssinatura.ATIVA,
            # Assinatura que começa depois do mês não é cobrada por ele.
            Assinatura.inicio <= fim_do_mes,
        )
    )

    ja_existem = set(
        (
            await session.execute(
                select(Cobranca.assinatura_id).where(Cobranca.competencia == competencia)
            )
        )
        .scalars()
        .all()
    )

    criadas: list[Cobranca] = []
    for assinatura in ativas.scalars().all():
        if assinatura.id in ja_existem:
            continue

        plano = await session.get(Plano, assinatura.plano_id)
        if plano is None:
            # Chave estrangeira RESTRICT: não deveria acontecer. Se acontecer, pular é
            # melhor que cobrar um valor inventado.
            continue

        cobranca = Cobranca(
            tenant_id=tenant_id,
            assinatura_id=assinatura.id,
            competencia=competencia,
            # Cópia, não referência: o preço de março tem de continuar sendo o de março.
            valor=plano.preco_mensal,
            vencimento=date(ano, mes, assinatura.dia_vencimento),
        )
        session.add(cobranca)
        criadas.append(cobranca)

    if criadas:
        await session.flush()
    return criadas


# ---------------------------------------------------------------- cobrança


async def baixar(
    session: AsyncSession,
    *,
    cobranca: Cobranca,
    pago_em: date,
    forma_pagamento: str | None = None,
) -> Cobranca:
    """Marca a cobrança como paga.

    À mão, porque não há gateway. Quando houver, ele entra como **quem confirma** — a
    cobrança continua sendo esta linha.
    """
    if cobranca.status is StatusCobranca.PAGA:
        raise AssinaturasError("Esta cobrança já está paga.")
    if cobranca.status is StatusCobranca.CANCELADA:
        raise AssinaturasError("Esta cobrança foi cancelada e não aceita baixa.")

    cobranca.status = StatusCobranca.PAGA
    cobranca.pago_em = pago_em
    cobranca.forma_pagamento = forma_pagamento
    await session.flush()
    return cobranca


async def conceder_prazo(
    session: AsyncSession,
    *,
    cobranca: Cobranca,
    ate: date,
    motivo: str,
    concedido_por: uuid.UUID | None,
    hoje: date | None = None,
) -> Cobranca:
    """Dá mais tempo antes de bloquear, por decisão de gente.

    O pedido chega por fora — WhatsApp, telefone. O que se guarda é o que foi **decidido
    aqui**, não a conversa.

    A concessão nova substitui a anterior; o histórico das duas fica na trilha de
    auditoria, que é onde mora histórico (ADR 0013, decisão 4).
    """
    hoje = hoje or date.today()

    if cobranca.status is not StatusCobranca.ABERTA:
        raise AssinaturasError("Só cobrança em aberto recebe prazo.")
    if ate <= hoje:
        # Data que já passou não é prazo; é bloqueio com outro nome.
        raise AssinaturasError("O prazo precisa terminar depois de hoje.")
    if not motivo.strip():
        # Sem motivo, daqui a três meses ninguém sabe por que aquele cliente teve prazo.
        raise AssinaturasError("Diga o motivo do prazo.")

    cobranca.prazo_ate = ate
    cobranca.prazo_motivo = motivo.strip()
    cobranca.prazo_por = concedido_por
    await session.flush()
    return cobranca


# ---------------------------------------------------------------- recebimento pelo Asaas


# O que aconteceu com o evento. Entra no banco e serve para alguém conferir depois — por
# isso são palavras, não números: `nao_casado` numa consulta diz o que houve; `3` não diz.
RESULTADO_BAIXADA = "baixada"
RESULTADO_REPETIDO = "repetido"
RESULTADO_IGNORADO = "ignorado"
RESULTADO_SEM_VINCULO = "sem_vinculo"
RESULTADO_NAO_CASADO = "nao_casado"
RESULTADO_JA_PAGA = "ja_paga"

# Só este evento baixa cobrança. A doc do Asaas distingue: CONFIRMED é "pagamento efetuado,
# mas com saldo ainda não disponibilizado"; RECEIVED é "valor disponível na conta". No cartão
# o segundo vem 32 dias depois do primeiro, e Pix de pessoa física pode ficar em CONFIRMED
# por até 72 horas de bloqueio cautelar. Baixar no CONFIRMED seria afirmar que o dinheiro
# chegou quando ele ainda pode não chegar (ADR 0030, decisão 7).
EVENTO_QUE_BAIXA = "PAYMENT_RECEIVED"


def _data_de(texto: object) -> date | None:
    """A data que o Asaas mandou, ou nada.

    Campo que falta ou vem torto não derruba o webhook: o evento é registrado com o que deu
    para entender. Quem chama aqui já trata o ``None``.
    """
    if not isinstance(texto, str) or not texto:
        return None
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


async def registrar_evento_asaas(payload: dict[str, object]) -> str:
    """Registra o evento do Asaas e, se for o caso, baixa a cobrança.

    Decisões e os motivos de cada uma:
    ``docs/adr/0030-recebimento-da-assinatura-pela-plataforma.md``.

    Abre **sessão própria**, e não recebe a da requisição, por uma razão de isolamento: o
    webhook chega sem empresa, precisa ler a tabela de plataforma para descobrir qual é, e só
    então amarrar a sessão àquela empresa para poder tocar a cobrança. Misturar isso com a
    sessão de uma requisição autenticada seria trocar de empresa no meio de uma sessão alheia.

    O evento e a baixa entram na **mesma transação**: ou o Asaas foi marcado como processado e
    a cobrança está paga, ou nenhum dos dois. Evento gravado sem a baixa que ele anunciava
    seria o pior resultado possível — o Asaas não reenviaria, e o dinheiro ficaria sem registro.
    """
    evento_id = payload.get("id")
    evento = payload.get("event")
    if not isinstance(evento_id, str) or not isinstance(evento, str):
        raise AssinaturasError("Evento do Asaas sem 'id' ou sem 'event'.")

    cobranca_asaas = payload.get("payment")
    cobranca_asaas = cobranca_asaas if isinstance(cobranca_asaas, dict) else {}
    pagamento_id = cobranca_asaas.get("id")
    pagamento_id = pagamento_id if isinstance(pagamento_id, str) else None

    async with SessionFactory() as session:
        try:
            async with session.begin():
                session.add(
                    EventoAsaas(
                        asaas_event_id=evento_id,
                        evento=evento,
                        asaas_payment_id=pagamento_id,
                        # Gravado já com o resultado final: o `_processar` abaixo roda antes
                        # do commit e devolve o que de fato aconteceu.
                        resultado=await _processar_evento_asaas(session, evento, cobranca_asaas),
                    )
                )
        except IntegrityError:
            # Evento que já veio antes. A doc do Asaas afirma entrega **pelo menos uma vez**,
            # então isto é esperado, não defeito — e é exatamente o que a trava existe para
            # pegar. Sem ela, um PAYMENT_RECEIVED reenviado baixaria a cobrança de novo.
            return RESULTADO_REPETIDO

    # Lido fora do `with` de propósito: dentro dele a sessão ainda não concluiu, e o que
    # interessa devolver é o que ficou gravado.
    return await _resultado_do_evento(evento_id)


async def _resultado_do_evento(evento_id: str) -> str:
    async with SessionFactory() as session:
        resultado = await session.scalar(
            select(EventoAsaas.resultado).where(EventoAsaas.asaas_event_id == evento_id)
        )
    return resultado or RESULTADO_IGNORADO


async def _processar_evento_asaas(
    session: AsyncSession, evento: str, cobranca_asaas: dict[str, object]
) -> str:
    """Faz o que o evento manda fazer, e devolve o que foi feito.

    Tudo que não for ``PAYMENT_RECEIVED`` é registrado e não mexe em nada. Isso inclui
    ``PAYMENT_CONFIRMED`` (ADR 0030, decisão 7) e a família de estorno e chargeback, que
    mexe na régua de acesso e por isso merece decisão própria em vez de um ``else`` aqui.
    """
    if evento != EVENTO_QUE_BAIXA:
        return RESULTADO_IGNORADO

    assinatura_asaas = cobranca_asaas.get("subscription")
    if not isinstance(assinatura_asaas, str) or not assinatura_asaas:
        # Cobrança avulsa, fora de assinatura. Não é erro: é coisa que este módulo não trata.
        return RESULTADO_IGNORADO

    vinculo = await session.scalar(
        select(VinculoAsaas).where(VinculoAsaas.asaas_subscription_id == assinatura_asaas)
    )
    if vinculo is None:
        # Assinatura que o Asaas conhece e nós não. Acontece se alguém criar assinatura pelo
        # painel deles. Fica registrado para alguém olhar — e nada é baixado, porque não há
        # a quem creditar.
        return RESULTADO_SEM_VINCULO

    vencimento = _data_de(cobranca_asaas.get("dueDate"))
    if vencimento is None:
        return RESULTADO_NAO_CASADO

    # Só agora a sessão passa a ver a empresa. Antes disto, nada do cliente foi lido: as duas
    # consultas acima são em tabela de plataforma, que não tem RLS.
    await bind_tenant(session, vinculo.tenant_id)

    cobranca = await session.scalar(
        select(Cobranca)
        .where(Cobranca.assinatura_id == vinculo.assinatura_id)
        .where(Cobranca.vencimento == vencimento)
    )
    if cobranca is None:
        # **Não se adivinha qual era.** A tentação era baixar "a mais antiga em aberto", e ela
        # foi recusada: num módulo que decide quem perde acesso por inadimplência, errar a
        # cobrança é errar o bloqueio de quem pagou (ADR 0030, decisão 6).
        return RESULTADO_NAO_CASADO

    if cobranca.status is StatusCobranca.PAGA:
        return RESULTADO_JA_PAGA

    pago_em = _data_de(cobranca_asaas.get("paymentDate")) or vencimento
    forma = cobranca_asaas.get("billingType")
    await baixar(
        session,
        cobranca=cobranca,
        pago_em=pago_em,
        forma_pagamento=str(forma).lower() if isinstance(forma, str) else None,
    )
    return RESULTADO_BAIXADA
