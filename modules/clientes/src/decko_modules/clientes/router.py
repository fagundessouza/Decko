import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from decko.db import get_session
from decko.documents import mask_cpf_cnpj
from decko_modules.clientes import service
from decko_modules.clientes.models import Cliente
from decko_modules.clientes.schemas import ClienteIn, ClienteOut
from decko_modules.core import audit
from decko_modules.core.deps import CurrentPrincipal, Principal, require

router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _invalido(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


PERMISSAO_DOCUMENTO = "clientes.cliente.documento"


async def _entregar(
    session: AsyncSession, principal: Principal, clientes: list[Cliente]
) -> list[ClienteOut]:
    """Mascara o CPF de quem não tem permissão para o documento inteiro.

    Decisão e motivo: ``docs/adr/0031-documento-de-pessoa-criptografado.md``, decisão 5.

    **CNPJ sai inteiro mesmo mascarando**, porque é registro de empresa, público na Receita e
    impresso em toda nota — a ``mask_cpf_cnpj`` decide pelo comprimento do documento.

    Quando o documento inteiro é entregue, **uma** linha entra na trilha, com quantos
    documentos saíram. Uma por requisição e não uma por cliente: numa lista de cinquenta, uma
    linha por cliente afogaria a trilha e, pela ADR 0029, trilha que ninguém lê não defende
    ninguém. O que a autoridade pergunta é quem teve acesso e a quantos.

    Esta é a exceção declarada à ADR 0029, que tirou leitura da trilha: quando o vazamento é
    de dado pessoal, a leitura **é** o fato a registrar.
    """
    saida = [ClienteOut.model_validate(cliente) for cliente in clientes]
    if principal.can(PERMISSAO_DOCUMENTO):
        quantos = sum(1 for cliente in saida if cliente.cpf_cnpj)
        if quantos:
            audit.registrar(
                session,
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                action="clientes.cliente.documento.read",
                entity="clientes_cliente",
                entity_id=str(saida[0].id) if len(saida) == 1 else None,
                data={"documentos": quantos},
            )
        return saida
    for cliente in saida:
        if cliente.cpf_cnpj:
            mascarado = mask_cpf_cnpj(cliente.cpf_cnpj)
            # Só marca quando a máscara de fato escondeu algo: CNPJ sai inteiro, e dizer à
            # tela que ele está oculto bloquearia a edição de um dado que está todo ali.
            cliente.cpf_cnpj_mascarado = mascarado != cliente.cpf_cnpj
            cliente.cpf_cnpj = mascarado
    return saida


async def _carregar(session: AsyncSession, cliente_id: uuid.UUID) -> Cliente:
    cliente = await session.get(Cliente, cliente_id)
    if cliente is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cliente não encontrado.")
    return cliente


@router.get("/clientes", response_model=list[ClienteOut])
async def listar_clientes(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require("clientes.cliente.read"))],
    busca: Annotated[str | None, Query(max_length=120)] = None,
    incluir_inativos: Annotated[bool, Query()] = False,
    limite: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[ClienteOut]:
    """Acha por nome, apelido ou documento. Inativo fica de fora salvo se pedido."""
    achados = await service.procurar(
        session, busca=busca, incluir_inativos=incluir_inativos, limite=limite
    )
    return await _entregar(session, principal, achados)


@router.post("/clientes", response_model=ClienteOut, status_code=status.HTTP_201_CREATED)
async def criar_cliente(
    payload: ClienteIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    resposta: Response,
    _: Annotated[object, Depends(require("clientes.cliente.write"))],
) -> Cliente:
    """Cadastra um cliente, ou reconhece um que já chegou antes.

    Quando o aparelho manda a identidade junto e ela já está cadastrada, a resposta é
    **200 com o cadastro existente**, e não 201 nem erro. É o reenvio de quem estava sem
    sinal: a requisição saiu, a resposta se perdeu no caminho, e o aparelho tentou de novo.
    """
    try:
        cliente, nasceu_agora = await service.criar(
            session,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            dados=payload.model_dump(),
        )
    except service.ClientesError as exc:
        raise _invalido(exc) from exc

    if not nasceu_agora:
        resposta.status_code = status.HTTP_200_OK
    return cliente


@router.get("/clientes/{cliente_id}", response_model=ClienteOut)
async def ver_cliente(
    cliente_id: uuid.UUID,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require("clientes.cliente.read"))],
) -> ClienteOut:
    cliente = await _carregar(session, cliente_id)
    return (await _entregar(session, principal, [cliente]))[0]


@router.put("/clientes/{cliente_id}", response_model=ClienteOut)
async def atualizar_cliente(
    cliente_id: uuid.UUID,
    payload: ClienteIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("clientes.cliente.write"))],
) -> Cliente:
    cliente = await _carregar(session, cliente_id)
    try:
        return await service.atualizar(
            session,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            cliente=cliente,
            # O `id` fica de fora: mudar identidade por formulário de edição seria trocar
            # a chave primária sem dizer, e quem aponta para o cadastro ficaria órfão.
            dados=payload.model_dump(exclude={"id"}),
        )
    except service.ClientesError as exc:
        raise _invalido(exc) from exc


@router.post("/clientes/{cliente_id}/desativar", response_model=ClienteOut)
async def desativar_cliente(
    cliente_id: uuid.UUID,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("clientes.cliente.deactivate"))],
) -> Cliente:
    """Tira das telas de lançamento. O cadastro continua, porque documentos o citam."""
    return await service.definir_ativo(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        cliente=await _carregar(session, cliente_id),
        ativo=False,
    )


@router.post("/clientes/{cliente_id}/reativar", response_model=ClienteOut)
async def reativar_cliente(
    cliente_id: uuid.UUID,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("clientes.cliente.deactivate"))],
) -> Cliente:
    return await service.definir_ativo(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        cliente=await _carregar(session, cliente_id),
        ativo=True,
    )
