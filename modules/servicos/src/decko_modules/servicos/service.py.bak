"""As regras do núcleo, fora da borda HTTP.

Duas delas são o motivo deste módulo existir, e as duas são cobradas aqui e no banco:

1. **A ordem só anda pelo diagrama.** Nenhum caminho da interface pula de ``agendada``
   para ``documento_emitido``.
2. **Chegada é idempotente.** O celular em campo reenvia o que a rede engoliu, e reenviar
   não pode abrir uma segunda visita.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decko_modules.core.models import User
from decko_modules.servicos.estados import (
    ACEITAM_EVIDENCIA,
    EVIDENCIA_MINIMA,
    EstadoOrdem,
    Momento,
    exigir_transicao,
)
from decko_modules.servicos.models import Evidencia, Execucao, Local, Ordem


class ServicosError(Exception):
    """Erro de regra do núcleo. Vira 422 na borda."""


async def criar_local(
    session: AsyncSession, *, tenant_id: uuid.UUID, dados: dict[str, object]
) -> Local:
    local = Local(tenant_id=tenant_id, **dados)
    session.add(local)
    await session.flush()
    return local


async def listar_locais(
    session: AsyncSession, *, cliente_id: uuid.UUID | None = None
) -> list[Local]:
    consulta = select(Local).order_by(Local.nome)
    if cliente_id is not None:
        consulta = consulta.where(Local.cliente_id == cliente_id)
    return list((await session.execute(consulta)).scalars())


async def criar_ordem(
    session: AsyncSession, *, tenant_id: uuid.UUID, dados: dict[str, object]
) -> Ordem:
    local_id = dados.get("local_id")
    local = (await session.execute(select(Local).where(Local.id == local_id))).scalar_one_or_none()
    if local is None:
        raise ServicosError("Este local não existe.")

    ordem = Ordem(tenant_id=tenant_id, estado=EstadoOrdem.AGENDADA, **dados)
    session.add(ordem)
    await session.flush()
    return ordem


async def buscar_ordem(session: AsyncSession, ordem_id: uuid.UUID) -> Ordem:
    ordem = (await session.execute(select(Ordem).where(Ordem.id == ordem_id))).scalar_one_or_none()
    if ordem is None:
        raise ServicosError("Esta ordem não existe.")
    return ordem


async def registrar_chegada(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    ordem_id: uuid.UUID,
    chave_de_idempotencia: str,
    chegada_em: datetime | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    executado_por_id: uuid.UUID | None = None,
    executado_por_nome: str | None = None,
) -> tuple[Execucao, bool]:
    """Abre a execução e põe a ordem em andamento.

    Devolve ``(execucao, criou)``. Quando ``criou`` é ``False``, a mesma chave já havia
    chegado antes e o que volta é a execução que já existia — **não** é erro: é o celular
    reenviando o que a rede engoliu, e para ele o resultado tem de ser o mesmo.
    """
    if not chave_de_idempotencia.strip():
        raise ServicosError("A chegada precisa de uma chave de idempotência.")

    existente = (
        await session.execute(
            select(Execucao).where(Execucao.chave_de_idempotencia == chave_de_idempotencia)
        )
    ).scalar_one_or_none()
    if existente is not None:
        return existente, False

    ordem = await buscar_ordem(session, ordem_id)
    # Retomar uma visita interrompida é voltar a `em_execucao`, e aí já existe execução:
    # o caminho acima devolveu. Chegar numa ordem `agendada` é o caso de abrir.
    exigir_transicao(ordem.estado, EstadoOrdem.EM_EXECUCAO)

    # O nome é copiado agora, do cadastro, e não guardado só por referência: a pessoa
    # pode sair da empresa, e o documento já emitido continua precisando dizer quem foi.
    if executado_por_nome is None and executado_por_id is not None:
        executado_por_nome = (
            await session.execute(select(User.full_name).where(User.id == executado_por_id))
        ).scalar_one_or_none()

    execucao = Execucao(
        tenant_id=tenant_id,
        ordem_id=ordem.id,
        chave_de_idempotencia=chave_de_idempotencia,
        chegada_em=chegada_em or datetime.now(UTC),
        latitude=latitude,
        longitude=longitude,
        executado_por_id=executado_por_id,
        executado_por_nome=executado_por_nome,
    )
    session.add(execucao)
    ordem.estado = EstadoOrdem.EM_EXECUCAO

    try:
        await session.flush()
    except IntegrityError:
        # Dois aparelhos com a mesma chave chegaram juntos, e o índice único recusou o
        # segundo. Quem perdeu a corrida lê o que o vencedor gravou.
        await session.rollback()
        vencedora = (
            await session.execute(
                select(Execucao).where(Execucao.chave_de_idempotencia == chave_de_idempotencia)
            )
        ).scalar_one_or_none()
        if vencedora is None:
            raise
        return vencedora, False

    return execucao, True


async def anexar_evidencia(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    ordem_id: uuid.UUID,
    chave_de_idempotencia: str,
    momento: Momento,
    arquivo: str,
    capturada_em: datetime | None = None,
    legenda: str | None = None,
    tamanho_bytes: int | None = None,
) -> tuple[Evidencia, bool]:
    """Guarda a prova, e só enquanto a ordem está em campo."""
    if not chave_de_idempotencia.strip():
        raise ServicosError("A evidência precisa de uma chave de idempotência.")

    existente = (
        await session.execute(
            select(Evidencia).where(Evidencia.chave_de_idempotencia == chave_de_idempotencia)
        )
    ).scalar_one_or_none()
    if existente is not None:
        return existente, False

    ordem = await buscar_ordem(session, ordem_id)
    if ordem.estado not in ACEITAM_EVIDENCIA:
        aceitos = ", ".join(sorted(estado.value for estado in ACEITAM_EVIDENCIA))
        raise ServicosError(
            f"Uma ordem {ordem.estado.value} não aceita evidência. "
            f"Ela só entra enquanto a ordem está em: {aceitos}."
        )

    evidencia = Evidencia(
        tenant_id=tenant_id,
        ordem_id=ordem.id,
        chave_de_idempotencia=chave_de_idempotencia,
        momento=momento,
        arquivo=arquivo,
        capturada_em=capturada_em or datetime.now(UTC),
        legenda=legenda,
        tamanho_bytes=tamanho_bytes,
    )
    session.add(evidencia)
    await session.flush()
    return evidencia, True


async def momentos_registrados(session: AsyncSession, ordem_id: uuid.UUID) -> set[Momento]:
    linhas = await session.execute(
        select(Evidencia.momento).where(Evidencia.ordem_id == ordem_id).distinct()
    )
    return set(linhas.scalars())


async def concluir(
    session: AsyncSession, *, ordem_id: uuid.UUID, fim_em: datetime | None = None
) -> Ordem:
    """Dá a visita por executada — e cobra a evidência mínima para isso.

    **O par antes/depois não é zelo: é o que faz o documento provar alguma coisa.** Um
    certificado que diz que limpou, sem foto de antes e de depois, não sustenta nada
    diante de quem fiscaliza nem de quem contratou.
    """
    ordem = await buscar_ordem(session, ordem_id)
    exigir_transicao(ordem.estado, EstadoOrdem.EXECUTADA)

    registrados = await momentos_registrados(session, ordem.id)
    faltando = EVIDENCIA_MINIMA - registrados
    if faltando:
        nomes = ", ".join(sorted(momento.value for momento in faltando))
        raise ServicosError(
            f"Falta evidência de: {nomes}. A ordem só é dada por executada com foto de "
            f"antes e de depois."
        )

    execucao = (
        await session.execute(select(Execucao).where(Execucao.ordem_id == ordem.id))
    ).scalar_one_or_none()
    if execucao is None:
        raise ServicosError("Esta ordem não teve chegada registrada.")
    execucao.fim_em = fim_em or datetime.now(UTC)

    ordem.estado = EstadoOrdem.EXECUTADA
    await session.flush()
    return ordem


async def interromper(session: AsyncSession, *, ordem_id: uuid.UUID, motivo: str) -> Ordem:
    """Registra que não deu para fazer, e por quê.

    O motivo é obrigatório: "não deu" sem motivo é indistinguível de "ninguém foi", e a
    diferença entre os dois é o que o cliente pergunta.
    """
    if not motivo.strip():
        raise ServicosError("Interromper exige dizer o motivo.")

    ordem = await buscar_ordem(session, ordem_id)
    exigir_transicao(ordem.estado, EstadoOrdem.INTERROMPIDA)
    ordem.estado = EstadoOrdem.INTERROMPIDA
    ordem.motivo_interrupcao = motivo.strip()
    await session.flush()
    return ordem


async def retomar(session: AsyncSession, *, ordem_id: uuid.UUID) -> Ordem:
    ordem = await buscar_ordem(session, ordem_id)
    exigir_transicao(ordem.estado, EstadoOrdem.EM_EXECUCAO)
    ordem.estado = EstadoOrdem.EM_EXECUCAO
    await session.flush()
    return ordem


async def cancelar(session: AsyncSession, *, ordem_id: uuid.UUID, motivo: str) -> Ordem:
    if not motivo.strip():
        raise ServicosError("Cancelar exige dizer o motivo.")

    ordem = await buscar_ordem(session, ordem_id)
    exigir_transicao(ordem.estado, EstadoOrdem.CANCELADA)
    ordem.estado = EstadoOrdem.CANCELADA
    ordem.motivo_cancelamento = motivo.strip()
    await session.flush()
    return ordem


async def listar_ordens(
    session: AsyncSession,
    *,
    estado: EstadoOrdem | None = None,
    local_id: uuid.UUID | None = None,
) -> list[Ordem]:
    consulta = select(Ordem).order_by(Ordem.agendada_para)
    if estado is not None:
        consulta = consulta.where(Ordem.estado == estado)
    if local_id is not None:
        consulta = consulta.where(Ordem.local_id == local_id)
    return list((await session.execute(consulta)).scalars())


async def contar_por_estado(session: AsyncSession) -> dict[str, int]:
    linhas = await session.execute(select(Ordem.estado, func.count()).group_by(Ordem.estado))
    return {estado.value: quantas for estado, quantas in linhas}
