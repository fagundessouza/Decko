"""A borda HTTP do núcleo.

Nenhuma regra mora aqui: a borda traduz erro de regra em 422 e chama o serviço. O que a
borda **decide** é o código de resposta da chegada e da evidência — 201 quando criou,
200 quando a chave já havia chegado antes. Para o celular isso é a diferença entre "pode
parar de reenviar" e "deu certo da primeira vez".
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from decko.db import get_session
from decko_modules.core.deps import CurrentPrincipal, require
from decko_modules.servicos import service
from decko_modules.servicos.estados import EstadoOrdem, TransicaoInvalidaError
from decko_modules.servicos.schemas import (
    ChegadaIn,
    EvidenciaIn,
    EvidenciaOut,
    ExecucaoOut,
    LocalIn,
    LocalOut,
    MotivoIn,
    OrdemIn,
    OrdemOut,
)

router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _invalido(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/locais", response_model=list[LocalOut])
async def listar_locais(
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.local.read"))],
    cliente_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[LocalOut]:
    locais = await service.listar_locais(session, cliente_id=cliente_id)
    return [LocalOut.model_validate(local) for local in locais]


@router.post("/locais", response_model=LocalOut, status_code=status.HTTP_201_CREATED)
async def criar_local(
    corpo: LocalIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("servicos.local.write"))],
) -> LocalOut:
    try:
        local = await service.criar_local(
            session, tenant_id=principal.tenant_id, dados=corpo.model_dump()
        )
    except service.ServicosError as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return LocalOut.model_validate(local)


@router.get("/ordens", response_model=list[OrdemOut])
async def listar_ordens(
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.read"))],
    estado: Annotated[EstadoOrdem | None, Query()] = None,
    local_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[OrdemOut]:
    ordens = await service.listar_ordens(session, estado=estado, local_id=local_id)
    return [OrdemOut.model_validate(ordem) for ordem in ordens]


@router.post("/ordens", response_model=OrdemOut, status_code=status.HTTP_201_CREATED)
async def criar_ordem(
    corpo: OrdemIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("servicos.ordem.write"))],
) -> OrdemOut:
    try:
        ordem = await service.criar_ordem(
            session, tenant_id=principal.tenant_id, dados=corpo.model_dump()
        )
    except service.ServicosError as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return OrdemOut.model_validate(ordem)


@router.get("/ordens/{ordem_id}", response_model=OrdemOut)
async def ver_ordem(
    ordem_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.read"))],
) -> OrdemOut:
    try:
        ordem = await service.buscar_ordem(session, ordem_id)
    except service.ServicosError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return OrdemOut.model_validate(ordem)


@router.post("/ordens/{ordem_id}/chegada", response_model=ExecucaoOut)
async def registrar_chegada(
    ordem_id: uuid.UUID,
    corpo: ChegadaIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    resposta: Response,
    _: Annotated[object, Depends(require("servicos.ordem.executar"))],
) -> ExecucaoOut:
    try:
        execucao, criou = await service.registrar_chegada(
            session,
            tenant_id=principal.tenant_id,
            ordem_id=ordem_id,
            chave_de_idempotencia=corpo.chave_de_idempotencia,
            chegada_em=corpo.chegada_em,
            latitude=corpo.latitude,
            longitude=corpo.longitude,
            executado_por_id=principal.user_id,
        )
    except (service.ServicosError, TransicaoInvalidaError) as exc:
        raise _invalido(exc) from exc
    await session.commit()
    # 200 e não 201 no reenvio: para o celular é a diferença entre "já estava lá" e
    # "acabei de abrir".
    resposta.status_code = status.HTTP_201_CREATED if criou else status.HTTP_200_OK
    return ExecucaoOut.model_validate(execucao)


@router.post("/ordens/{ordem_id}/evidencias", response_model=EvidenciaOut)
async def anexar_evidencia(
    ordem_id: uuid.UUID,
    corpo: EvidenciaIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    resposta: Response,
    _: Annotated[object, Depends(require("servicos.ordem.executar"))],
) -> EvidenciaOut:
    try:
        evidencia, criou = await service.anexar_evidencia(
            session,
            tenant_id=principal.tenant_id,
            ordem_id=ordem_id,
            chave_de_idempotencia=corpo.chave_de_idempotencia,
            momento=corpo.momento,
            arquivo=corpo.arquivo,
            capturada_em=corpo.capturada_em,
            legenda=corpo.legenda,
            tamanho_bytes=corpo.tamanho_bytes,
        )
    except service.ServicosError as exc:
        raise _invalido(exc) from exc
    await session.commit()
    resposta.status_code = status.HTTP_201_CREATED if criou else status.HTTP_200_OK
    return EvidenciaOut.model_validate(evidencia)


@router.post("/ordens/{ordem_id}/concluir", response_model=OrdemOut)
async def concluir(
    ordem_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.executar"))],
) -> OrdemOut:
    try:
        ordem = await service.concluir(session, ordem_id=ordem_id)
    except (service.ServicosError, TransicaoInvalidaError) as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return OrdemOut.model_validate(ordem)


@router.post("/ordens/{ordem_id}/interromper", response_model=OrdemOut)
async def interromper(
    ordem_id: uuid.UUID,
    corpo: MotivoIn,
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.executar"))],
) -> OrdemOut:
    try:
        ordem = await service.interromper(session, ordem_id=ordem_id, motivo=corpo.motivo)
    except (service.ServicosError, TransicaoInvalidaError) as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return OrdemOut.model_validate(ordem)


@router.post("/ordens/{ordem_id}/retomar", response_model=OrdemOut)
async def retomar(
    ordem_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.executar"))],
) -> OrdemOut:
    try:
        ordem = await service.retomar(session, ordem_id=ordem_id)
    except (service.ServicosError, TransicaoInvalidaError) as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return OrdemOut.model_validate(ordem)


@router.post("/ordens/{ordem_id}/cancelar", response_model=OrdemOut)
async def cancelar(
    ordem_id: uuid.UUID,
    corpo: MotivoIn,
    session: SessionDep,
    _: Annotated[object, Depends(require("servicos.ordem.cancelar"))],
) -> OrdemOut:
    try:
        ordem = await service.cancelar(session, ordem_id=ordem_id, motivo=corpo.motivo)
    except (service.ServicosError, TransicaoInvalidaError) as exc:
        raise _invalido(exc) from exc
    await session.commit()
    return OrdemOut.model_validate(ordem)
