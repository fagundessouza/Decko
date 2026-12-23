import uuid
from base64 import b64decode
from binascii import Error as BinasciiError
from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decko.db import get_session
from decko.documents import mask_cpf_cnpj
from decko_modules.agro import consolidation, croqui, pdf, service, smartfarm
from decko_modules.agro.models import (
    Aircraft,
    Client,
    MaintenanceLog,
    OperationalPlan,
    Pilot,
    PlanProduct,
    Prescription,
    Product,
    Property,
    Signature,
    WeatherReading,
)
from decko_modules.agro.schemas import (
    AircraftIn,
    AircraftOut,
    AplicacaoDoVooOut,
    AssinaturaIn,
    AssinaturaOut,
    ClientIn,
    ClientOut,
    ConferenciaAssinaturasOut,
    ConsolidationOut,
    CroquiIn,
    CroquiOut,
    FlightLogConfirmIn,
    FlightLogConfirmOut,
    FlightLogPreviewIn,
    FlightLogPreviewOut,
    HorasDoEquipamentoOut,
    HorimetroOut,
    MaintenanceIn,
    MaintenanceOut,
    MonthlyReportOut,
    MonthlyReportRowOut,
    PilotIn,
    PilotOut,
    PlanIn,
    PlanOut,
    PlanPrescriptionIn,
    PlanProductIn,
    PlanProductOut,
    PlanUpdateIn,
    PrescriptionIn,
    PrescriptionOut,
    ProductIn,
    ProductOut,
    PropertyIn,
    PropertyOut,
    VooConfirmadoIn,
    VooDoRegistroOut,
    WeatherCaptureIn,
    WeatherCaptureOut,
    WeatherReadingOut,
)
from decko_modules.agro.weather import OpenMeteoProvider, WeatherProvider, WeatherUnavailableError
from decko_modules.core import audit
from decko_modules.core.deps import CurrentPrincipal, Principal, require


def _trilha(
    session: AsyncSession,
    principal: Principal,
    acao: str,
    entidade: str,
    entidade_id: uuid.UUID | str | None = None,
    dados: dict[str, object] | None = None,
) -> None:
    """Registra na trilha o que mexeu num documento que a lei pede.

    Existe para não repetir ``tenant_id`` e ``user_id`` em cada ponto de chamada: eles
    vêm do mesmo lugar sempre, e repetir à mão é como um deles acaba trocado.

    A linha entra na **mesma transação** do efeito, de propósito. Se a operação for
    desfeita, o registro dela também é — trilha que afirma um fato que não aconteceu é
    pior que silêncio. Ver ``docs/adr/0029-trilha-de-auditoria-fora-do-nucleo.md``.

    ``dados`` nunca leva cópia do registro: só o que identifica a mudança. O nome do
    produtor, o documento e o conteúdo do receituário já estão guardados em outro lugar,
    com a proteção deles.
    """
    audit.registrar(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=acao,
        entity=entidade,
        entity_id=str(entidade_id) if entidade_id is not None else None,
        data=dados,
    )


# A lista sai do mesmo tipo que entrou: `ClientOut` ou `PilotOut`, nunca uma mistura. A
# sintaxe nova de genérico do Python 3.12 dispensa o `TypeVar` declarado à parte.
def _mascarar[ComDocumento: BaseModel](
    session: AsyncSession,
    principal: Principal,
    permissao: str,
    acao: str,
    entidade: str,
    saida: list[ComDocumento],
    campo: str,
) -> list[ComDocumento]:
    """Esconde o documento de quem não tem a permissão específica para vê-lo.

    Decisão e motivo: ``docs/adr/0031-documento-de-pessoa-criptografado.md``, decisão 5.

    **CNPJ sai inteiro mesmo mascarando**: é registro de empresa, público na Receita e
    impresso em toda nota. Quem decide pelo comprimento é a ``mask_cpf_cnpj``.

    Quando o documento inteiro sai, **uma** linha entra na trilha, com quantos saíram — e não
    uma por registro, que afogaria a trilha numa lista. É a exceção declarada à ADR 0029, que
    tirou leitura da trilha: quando o vazamento é de dado pessoal, a leitura é o fato.
    """
    if principal.can(permissao):
        quantos = sum(1 for item in saida if getattr(item, campo, None))
        if quantos:
            _trilha(session, principal, acao, entidade, dados={"documentos": quantos})
        return saida
    for item in saida:
        setattr(item, campo, mask_cpf_cnpj(getattr(item, campo, None)))
    return saida


router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_weather_provider() -> WeatherProvider:
    """Ponto de injeção do provedor de clima.

    Declarado como dependência para que o teste substitua a chamada externa sem depender
    da rede, e para que trocar de provedor não toque no endpoint.
    """
    return OpenMeteoProvider()


WeatherProviderDep = Annotated[WeatherProvider, Depends(get_weather_provider)]


@router.get("/clients", response_model=list[ClientOut])
async def list_clients(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require("agro.client.read"))],
) -> list[ClientOut]:
    # Sem filtro por empresa na consulta: quem filtra é a política de RLS, a partir do
    # tenant que a dependência de autenticação amarrou nesta sessão.
    result = await session.execute(select(Client).order_by(Client.nome))
    saida = [ClientOut.model_validate(cliente) for cliente in result.scalars().all()]
    return _mascarar(
        session,
        principal,
        "agro.client.documento",
        "agro.client.documento.read",
        "agro_client",
        saida,
        "cpf_cnpj",
    )


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClientIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.client.write"))],
) -> Client:
    client = Client(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(client)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um contratante com este CPF/CNPJ.",
        ) from exc
    return client


@router.get("/properties", response_model=list[PropertyOut])
async def list_properties(
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.property.read"))],
) -> list[Property]:
    result = await session.execute(select(Property).order_by(Property.nome))
    return list(result.scalars().all())


@router.post("/properties", response_model=PropertyOut, status_code=status.HTTP_201_CREATED)
async def create_property(
    payload: PropertyIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.property.write"))],
) -> Property:
    prop = Property(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(prop)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Contratante não encontrado.",
        ) from exc
    return prop


@router.post("/plans", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
async def create_plan(
    payload: PlanIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    resposta: Response,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> OperationalPlan:
    """Cria o planejamento, ou devolve o que já existe com aquela identidade.

    Responde **200** no reenvio e 201 quando nasceu agora. A diferença importa para quem
    está esvaziando uma fila de aparelho e precisa saber o que de fato entrou.

    O planejamento preenchido na lavoura chega com o `id` escolhido pelo aparelho. Sem
    isto, oscilação de sinal criaria dois planejamentos do mesmo voo, cada um com o seu
    número — e número de planejamento é o que o produtor recebe no documento.
    """
    dados = payload.model_dump()
    pedido = dados.pop("id", None)

    if pedido is not None:
        # Enxerga só esta empresa: a consulta corre sob o Row Level Security, como o resto.
        existente = await session.get(OperationalPlan, pedido)
        if existente is not None:
            resposta.status_code = status.HTTP_200_OK
            return existente

    plan = OperationalPlan(
        tenant_id=principal.tenant_id,
        numero=await service.next_plan_number(session, principal.tenant_id),
        **dados,
    )
    if pedido is not None:
        plan.id = pedido

    session.add(plan)
    try:
        await session.flush()
    except IntegrityError as exc:
        # A chave primária agora pode vir de fora, e ela é única no banco inteiro: uma
        # identidade já usada em outra empresa cai aqui junto com o vínculo inexistente.
        # A recusa não diz qual dos dois foi, porque dizer "esta identidade é de outra
        # empresa" já seria contar que ela existe.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Contratante, propriedade, aeronave ou receituário não encontrados.",
        ) from exc
    _trilha(
        session,
        principal,
        "agro.plan.create",
        "plan",
        plan.id,
        {"numero": plan.numero},
    )
    return plan


@router.get("/plans", response_model=list[PlanOut])
async def list_plans(
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> list[OperationalPlan]:
    result = await session.execute(select(OperationalPlan).order_by(OperationalPlan.numero.desc()))
    return list(result.scalars().all())


@router.post(
    "/plans/{plan_id}/weather",
    response_model=WeatherCaptureOut,
    status_code=status.HTTP_201_CREATED,
)
async def capture_weather(
    plan_id: uuid.UUID,
    payload: WeatherCaptureIn,
    session: SessionDep,
    provider: WeatherProviderDep,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> WeatherCaptureOut:
    """Registra a condição meteorológica daquele ponto do formulário.

    Substitui as doze leituras que hoje são escritas à mão, e guarda junto a procedência
    do dado, que é o que a torna defensável em disputa de deriva.
    """
    plan = await session.get(OperationalPlan, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Planejamento não encontrado."
        )

    try:
        reading, problems = await service.capture_weather(
            session,
            plan=plan,
            provider=provider,
            data=payload.data,
            periodo=payload.periodo,
            momento=payload.momento,
            hora=payload.hora,
            latitude=float(payload.latitude) if payload.latitude is not None else None,
            longitude=float(payload.longitude) if payload.longitude is not None else None,
        )
    except service.PlanError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except WeatherUnavailableError as exc:
        # 502: a falha é do provedor externo, não do pedido de quem chamou.
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return WeatherCaptureOut(leitura=WeatherReadingOut.model_validate(reading), alertas=problems)


@router.get("/plans/{plan_id}/pdf", response_class=Response)
async def export_plan_pdf(
    plan_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.export"))],
) -> Response:
    """Emite o Planejamento Operacional no formato do talão, pronto para impressão."""
    plan = await session.get(OperationalPlan, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Planejamento não encontrado."
        )

    document = await service.build_document(session, plan)
    return Response(
        content=pdf.render(document),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="planejamento-operacional-{plan.numero}.pdf"'
            )
        },
    )


@router.get("/plans/{plan_id}/weather", response_model=list[WeatherReadingOut])
async def list_weather(
    plan_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> list[WeatherReading]:
    result = await session.execute(
        select(WeatherReading)
        .where(WeatherReading.plan_id == plan_id)
        .order_by(WeatherReading.data, WeatherReading.periodo, WeatherReading.momento)
    )
    return list(result.scalars().all())


@router.get("/pilots", response_model=list[PilotOut])
async def list_pilots(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require("agro.pilot.read"))],
) -> list[PilotOut]:
    """Os pilotos da empresa.

    Pedido do Nathan: antes o nome do piloto só existia como texto dentro da assinatura,
    redigitado a cada documento.
    """
    result = await session.execute(select(Pilot).order_by(Pilot.nome))
    saida = [PilotOut.model_validate(piloto) for piloto in result.scalars().all()]
    return _mascarar(
        session,
        principal,
        "agro.pilot.documento",
        "agro.pilot.documento.read",
        "agro_pilot",
        saida,
        "cpf",
    )


@router.post("/pilots", response_model=PilotOut, status_code=status.HTTP_201_CREATED)
async def create_pilot(
    payload: PilotIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.pilot.write"))],
) -> Pilot:
    pilot = Pilot(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(pilot)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um piloto com este código ANAC.",
        ) from exc
    return pilot


@router.get("/aircraft", response_model=list[AircraftOut])
async def list_aircraft(
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.aircraft.read"))],
) -> list[Aircraft]:
    result = await session.execute(select(Aircraft).order_by(Aircraft.prefixo))
    return list(result.scalars().all())


@router.post("/aircraft", response_model=AircraftOut, status_code=status.HTTP_201_CREATED)
async def create_aircraft(
    payload: AircraftIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.aircraft.write"))],
) -> Aircraft:
    aircraft = Aircraft(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(aircraft)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma aeronave com este prefixo.",
        ) from exc
    return aircraft


@router.get("/products", response_model=list[ProductOut])
async def list_products(
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.product.read"))],
) -> list[Product]:
    result = await session.execute(select(Product).order_by(Product.nome_comercial))
    return list(result.scalars().all())


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.product.write"))],
) -> Product:
    product = Product(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(product)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um produto com este nome comercial.",
        ) from exc
    return product


@router.get("/prescriptions", response_model=list[PrescriptionOut])
async def list_prescriptions(
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.prescription.read"))],
) -> list[Prescription]:
    # Mais recente primeiro: é o receituário que está em uso na aplicação de hoje.
    result = await session.execute(select(Prescription).order_by(Prescription.emitido_em.desc()))
    return list(result.scalars().all())


@router.post("/prescriptions", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
async def create_prescription(
    payload: PrescriptionIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.prescription.write"))],
) -> Prescription:
    prescription = Prescription(tenant_id=principal.tenant_id, **payload.model_dump())
    session.add(prescription)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um receituário com este número.",
        ) from exc
    # O receituário é o documento que a fiscalização pede. Só o número vai na trilha:
    # o conteúdo já está guardado, e a trilha registra o que aconteceu, não uma cópia.
    _trilha(
        session,
        principal,
        "agro.prescription.create",
        "prescription",
        prescription.id,
        {"numero": prescription.numero},
    )
    return prescription


async def _plan_or_404(session: AsyncSession, plan_id: uuid.UUID) -> OperationalPlan:
    plan = await session.get(OperationalPlan, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Planejamento não encontrado."
        )
    return plan


@router.post("/plans/{plan_id}/croqui", response_model=CroquiOut)
async def import_croqui(
    plan_id: uuid.UUID,
    payload: CroquiIn,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> CroquiOut:
    """Lê o KML exportado pelo aplicativo do drone e guarda a geometria do croqui.

    Não altera a área nem a coordenada do planejamento: devolve o que deduziu para a tela
    mostrar ao lado do que está declarado — ver docs/discovery/agro-normas-mapa.md.
    """
    plan = await _plan_or_404(session, plan_id)

    conteudo: str | bytes = payload.kml
    if payload.base64:
        try:
            conteudo = b64decode(payload.kml, validate=True)
        except BinasciiError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="O arquivo chegou corrompido. Tente enviar de novo.",
            ) from exc

    try:
        lido = await service.importar_croqui(
            session, plan=plan, conteudo=conteudo, origem=payload.origem
        )
    except croqui.CroquiInvalidoError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    return CroquiOut(
        faixas=lido.faixas,
        tem_limite=lido.tem_limite,
        area_sugerida_ha=lido.area_sugerida_ha,
        direcao_tiros_graus=lido.direcao_tiros_graus,
        latitude=lido.latitude,
        longitude=lido.longitude,
    )


@router.post("/plans/{plan_id}/signatures", response_model=AssinaturaOut)
async def sign_plan(
    plan_id: uuid.UUID,
    payload: AssinaturaIn,
    request: Request,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.sign"))],
) -> Signature:
    """Registra a assinatura desenhada na tela, com o que a prende ao documento.

    O produtor assina no celular do agrônomo, em campo — é como o Nathan descreve. Por
    isso a procedência guardada é a de quem operou o aparelho: o traço sozinho não prova
    nada, e o que torna a assinatura eletrônica simples defensável é saber o que foi
    assinado, por quem, quando e de onde.
    """
    plan = await _plan_or_404(session, plan_id)
    try:
        assinatura = await service.assinar(
            session,
            plan=plan,
            papel=payload.papel,
            nome=payload.nome,
            registro=payload.registro,
            traco=payload.traco,
            assinado_por=principal.user_id,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        # O aceite é o que torna o documento oponível a quem recebeu o serviço. Quem
        # colheu a assinatura fica na trilha; quem assinou já está no próprio registro.
        _trilha(
            session,
            principal,
            "agro.plan.sign",
            "plan",
            plan.id,
            {"papel": str(payload.papel)},
        )
        return assinatura
    except service.AssinaturaError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get("/plans/{plan_id}/signatures/check", response_model=ConferenciaAssinaturasOut)
async def check_signatures(
    plan_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> ConferenciaAssinaturasOut:
    """Diz se o planejamento mudou depois de assinado."""
    plan = await _plan_or_404(session, plan_id)
    return ConferenciaAssinaturasOut(divergentes=await service.conferir_assinaturas(session, plan))


@router.get("/plans/{plan_id}/products", response_model=list[PlanProductOut])
async def list_plan_products(
    plan_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> list[PlanProduct]:
    result = await session.execute(
        select(PlanProduct).where(PlanProduct.plan_id == plan_id).order_by(PlanProduct.id)
    )
    return list(result.scalars().all())


@router.post(
    "/plans/{plan_id}/products",
    response_model=PlanProductOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_plan_product(
    plan_id: uuid.UUID,
    payload: PlanProductIn,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> PlanProduct:
    """Acrescenta uma linha à tabela de produtos, que é o que o receituário determina."""
    plan = await _plan_or_404(session, plan_id)
    try:
        return await service.add_plan_product(session, plan=plan, **payload.model_dump())
    except service.PlanError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.delete("/plans/{plan_id}/products/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_plan_product(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> None:
    item = await session.get(PlanProduct, item_id)
    # A conferência do plano evita que um identificador de linha de outro planejamento
    # apague a linha errada por engano de digitação.
    if item is None or item.plan_id != plan_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Linha de produto não encontrada."
        )
    # Tirar produto de um planejamento muda o que o documento diz ter sido aplicado.
    # O identificador do produto fica registrado porque, depois do apagamento, a linha
    # não existe mais para ser consultada.
    produto_id = item.product_id
    await session.delete(item)
    await session.flush()
    _trilha(
        session,
        principal,
        "agro.plan.product.remove",
        "plan",
        plan_id,
        {"product_id": str(produto_id), "item_id": str(item_id)},
    )


@router.put("/plans/{plan_id}/prescription", response_model=PlanOut)
async def set_plan_prescription(
    plan_id: uuid.UUID,
    payload: PlanPrescriptionIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> OperationalPlan:
    """Amarra o receituário ao planejamento depois que ele foi criado.

    O planejamento nasce em campo, muitas vezes antes de o receituário estar digitalizado;
    exigi-lo na criação travaria o preenchimento no momento em que ele precisa ser rápido.
    """
    plan = await _plan_or_404(session, plan_id)
    try:
        await service.link_prescription(session, plan=plan, prescription_id=payload.prescription_id)
    except service.PlanError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    await session.flush()
    _trilha(
        session,
        principal,
        "agro.plan.prescription",
        "plan",
        plan.id,
        {"prescription_id": str(payload.prescription_id)},
    )
    return plan


# Recorte do mês. O limite inferior evita que um erro de digitação no ano produza uma
# varredura inútil; o superior não existe, porque data futura é planejamento legítimo.
ANO_MINIMO = 2000


@router.get("/consolidation/{ano}/{mes}", response_model=ConsolidationOut)
async def read_consolidation(
    ano: int,
    mes: int,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> consolidation.MonthlyConsolidation:
    """Fecha o mês: o que foi aplicado, onde, com o quê, e o que saiu do planejado."""
    _check_month(ano, mes)
    return await consolidation.monthly(session, ano=ano, mes=mes)


# Sufixo em segmento próprio, como em /plans/{id}/pdf: um ".csv" colado ao mês seria
# lido como parte dele, e o pedido morreria antes de chegar aqui.
@router.get("/consolidation/{ano}/{mes}/csv", response_class=Response)
async def export_consolidation(
    ano: int,
    mes: int,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.export"))],
) -> Response:
    """O mês em CSV, para conferência da própria empresa.

    Não é o relatório do MAPA: esse é o ``/monthly-report``, com o conteúdo que a Portaria
    298/2021 exige.
    """
    _check_month(ano, mes)
    month = await consolidation.monthly(session, ano=ano, mes=mes)
    return Response(
        content=consolidation.to_csv(month),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="consolidacao-{ano}-{mes:02d}.csv"'},
    )


@router.get("/monthly-report/{ano}/{mes}", response_model=MonthlyReportOut)
async def read_monthly_report(
    ano: int,
    mes: int,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> MonthlyReportOut:
    """O relatório mensal do operador de ARP, como a Portaria MAPA 298/2021 pede.

    Agregado por município/UF, aeronave e tipo de atividade, com área aplicada, horas de
    execução e os produtos com volume e dosagem. Entregue pelo SIPEAGRO até o dia 15 do
    mês seguinte — ver docs/discovery/agro-normas-mapa.md.
    """
    _check_month(ano, mes)
    report = await consolidation.monthly_report(session, ano=ano, mes=mes)
    return MonthlyReportOut(
        ano=report.ano,
        mes=report.mes,
        linhas=[
            MonthlyReportRowOut(
                municipio=linha.municipio,
                uf=linha.uf,
                aeronave=linha.aeronave,
                tipo_atividade=linha.tipo_atividade,
                area_ha=linha.area_ha,
                horas=linha.horas,
                produtos=[str(produto) for produto in linha.produtos],
            )
            for linha in report.linhas
        ],
        area_total_ha=report.area_total_ha,
        horas_totais=report.horas_totais,
        rascunhos_no_mes=report.rascunhos_no_mes,
        prazo=report.prazo,
    )


@router.get("/monthly-report/{ano}/{mes}/csv", response_class=Response)
async def export_monthly_report(
    ano: int,
    mes: int,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.export"))],
) -> Response:
    """O relatório mensal em CSV, na ordem dos incisos, para digitar no SIPEAGRO."""
    _check_month(ano, mes)
    report = await consolidation.monthly_report(session, ano=ano, mes=mes)
    return Response(
        content=consolidation.report_to_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="relatorio-mensal-mapa-{ano}-{mes:02d}.csv"'
            )
        },
    )


def _check_month(ano: int, mes: int) -> None:
    if not 1 <= mes <= 12:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Mês deve estar entre 1 e 12.",
        )
    if ano < ANO_MINIMO:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Ano deve ser {ANO_MINIMO} ou posterior.",
        )


@router.post("/flight-log/preview", response_model=FlightLogPreviewOut)
async def preview_flight_log(
    payload: FlightLogPreviewIn,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> FlightLogPreviewOut:
    """Lê o registro de voo do drone e devolve o que ele descreve, para revisão.

    **Não grava nada.** É o pedido do Nathan, de 13/11/2026 — não redigitar horário de
    início, fim e área aplicada —, e a forma é a da entrada por nota do módulo `compras`
    (ADR 0009): o sistema lê, propõe, e quem operou confirma.

    Não gravar é decisão, e o motivo é o relatório mensal: ele é obrigatório, vai ao
    SIPEAGRO até o dia 15 do mês seguinte (Portaria MAPA 298/2021, art. 11 e art. 19, I),
    e a sanção por irregularidade é multa, suspensão ou cancelamento do registro (Decreto
    86.765/1981, art. 30). Gravar sozinho o que um arquivo de terceiro disse é o caminho
    mais curto para um relatório divergente.

    Três coisas que esta resposta traz e o arquivo não tem:

    - **A aeronave cadastrada**, encontrada pelo número de série do equipamento. O apelido
      que aparece no aplicativo não identifica ARP; o prefixo, que está no cadastro, sim.
    - **Os horários ajustados**, ao lado dos do arquivo. O arquivo não declara fuso.
    - **O horímetro**, separando o que pulverizou do que não pulverizou — sem descartar o
      que não pulverizou, que é o que desgasta a frota.
    """
    try:
        conteudo = b64decode(payload.arquivo, validate=True)
    except BinasciiError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O arquivo chegou corrompido. Tente enviar de novo.",
        ) from exc

    try:
        leitura = smartfarm.ler(conteudo)
    except smartfarm.PlanilhaInvalidaError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    deslocamento = timedelta(minutes=payload.fuso_minutos)
    series = {
        serie
        for serie in (
            [aplicacao.equipamento_serie for aplicacao in leitura.aplicacoes]
            + [voo.equipamento_serie for voo in leitura.voos_auxiliares]
        )
        if serie
    }
    aeronaves = await service.aeronaves_por_serie(session, series)

    def cadastrada(serie: str | None) -> Aircraft | None:
        return aeronaves.get(serie) if serie else None

    return FlightLogPreviewOut(
        unidade_de_area=leitura.unidade_de_area,
        fuso_minutos=payload.fuso_minutos,
        avisos=leitura.avisos,
        series_sem_aeronave=sorted(serie for serie in series if serie not in aeronaves),
        aplicacoes=[
            AplicacaoDoVooOut(
                plot_id=aplicacao.plot_id,
                talhao=aplicacao.talhao,
                dia=aplicacao.dia,
                comecou_em=aplicacao.comecou_em,
                terminou_em=aplicacao.terminou_em,
                comecou_em_ajustado=aplicacao.comecou_em + deslocamento,
                terminou_em_ajustado=aplicacao.terminou_em + deslocamento,
                area_ha=aplicacao.area_ha,
                volume_l=aplicacao.volume_l,
                volume_por_ha=aplicacao.volume_por_ha,
                duracao_segundos=int(aplicacao.duracao.total_seconds()),
                voos=aplicacao.voos,
                aeronave=aplicacao.aeronave,
                equipamento_serie=aplicacao.equipamento_serie,
                aircraft_id=getattr(cadastrada(aplicacao.equipamento_serie), "id", None),
                prefixo=getattr(cadastrada(aplicacao.equipamento_serie), "prefixo", None),
                piloto=aplicacao.piloto,
                lugar=aplicacao.local,
                largura_faixa_m=aplicacao.largura_faixa_m,
                altura_voo_m=aplicacao.altura_voo_m,
                largura_faixa_min=_ponta(aplicacao.largura_faixa_intervalo, 0),
                largura_faixa_max=_ponta(aplicacao.largura_faixa_intervalo, 1),
                altura_voo_min=_ponta(aplicacao.altura_voo_intervalo, 0),
                altura_voo_max=_ponta(aplicacao.altura_voo_intervalo, 1),
                voos_detalhados=[_voo_lido(voo, deslocamento) for voo in aplicacao.detalhe],
            )
            for aplicacao in leitura.aplicacoes
        ],
        voos_auxiliares=[_voo_lido(voo, deslocamento) for voo in leitura.voos_auxiliares],
        horimetro=[
            HorasDoEquipamentoOut(
                equipamento_serie=horas.equipamento_serie,
                aeronave=horas.aeronave,
                aircraft_id=getattr(cadastrada(horas.equipamento_serie), "id", None),
                prefixo=getattr(cadastrada(horas.equipamento_serie), "prefixo", None),
                voos=horas.voos,
                duracao_total_segundos=int(horas.duracao_total.total_seconds()),
                duracao_aplicando_segundos=int(horas.duracao_aplicando.total_seconds()),
                duracao_auxiliar_segundos=int(horas.duracao_auxiliar.total_seconds()),
            )
            for horas in leitura.horimetro
        ],
    )


def _ponta(intervalo: tuple[Decimal, Decimal] | None, qual: int) -> Decimal | None:
    return None if intervalo is None else intervalo[qual]


def _voo_lido(voo: smartfarm.VooLido, deslocamento: timedelta) -> VooDoRegistroOut:
    """Um voo para a tela, com o horário do arquivo e o ajustado lado a lado."""
    return VooDoRegistroOut(
        comecou_em=voo.comecou_em,
        terminou_em=voo.terminou_em,
        comecou_em_ajustado=voo.comecou_em + deslocamento,
        terminou_em_ajustado=voo.terminou_em + deslocamento,
        duracao_segundos=int(voo.duracao.total_seconds()),
        aeronave=voo.aeronave,
        equipamento_serie=voo.equipamento_serie,
        piloto=voo.piloto,
        lugar=voo.local,
    )


@router.post("/flight-log/confirm", response_model=FlightLogConfirmOut)
async def confirm_flight_log(
    payload: FlightLogConfirmIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> FlightLogConfirmOut:
    """Grava o que o operador revisou da importação do registro de voo.

    É o passo que `/flight-log/preview` deixou em aberto de propósito: ali o sistema lê e
    propõe, aqui a pessoa confirma. Tudo numa transação só — ou entra o voo, a baixa de
    estoque e a atualização do planejamento, ou não entra nada.

    **O executado prevalece sobre o planejado**, por decisão do dono do projeto em
    17/11/2026: a área e o volume medidos pelo equipamento vão para o documento e para o
    relatório do MAPA, e a divergência com o que estava planejado volta em `avisos`.
    """
    try:
        resultado = await service.confirmar_voos(
            session,
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            aplicacoes=[
                service.AplicacaoParaGravar(
                    plot_id=aplicacao.plot_id,
                    talhao=aplicacao.talhao,
                    aircraft_id=aplicacao.aircraft_id,
                    plan_id=aplicacao.plan_id,
                    area_ha=aplicacao.area_ha,
                    volume_l=aplicacao.volume_l,
                    largura_faixa_m=aplicacao.largura_faixa_m,
                    altura_voo_m=aplicacao.altura_voo_m,
                    voos=[_voo_para_gravar(voo) for voo in aplicacao.voos],
                    insumos=[
                        service.InsumoParaBaixar(
                            produto_id=insumo.produto_id,
                            quantidade=insumo.quantidade,
                            unidade_id=insumo.unidade_id,
                            lote_id=insumo.lote_id,
                        )
                        for insumo in aplicacao.insumos
                    ],
                )
                for aplicacao in payload.aplicacoes
            ],
            auxiliares=[_voo_para_gravar(voo) for voo in payload.voos_auxiliares],
        )
    except service.PlanError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    # O voo confirmado vira o que o documento e o relatório do MAPA afirmam ter
    # acontecido, e ainda baixa estoque de defensivo. São contagens na trilha, e não o
    # conteúdo: o que se precisa saber depois é que alguém confirmou, quando e quanto.
    _trilha(
        session,
        principal,
        "agro.flight_log.confirm",
        "plan",
        None,
        {
            "voos_gravados": resultado.voos_gravados,
            "voos_repetidos": resultado.voos_repetidos,
            "planos_atualizados": resultado.planos_atualizados,
            "baixas_de_estoque": resultado.baixas_de_estoque,
        },
    )

    return FlightLogConfirmOut(
        aplicacoes=resultado.aplicacoes,
        voos_gravados=resultado.voos_gravados,
        voos_repetidos=resultado.voos_repetidos,
        baixas_de_estoque=resultado.baixas_de_estoque,
        planos_atualizados=resultado.planos_atualizados,
        avisos=resultado.avisos,
    )


def _voo_para_gravar(voo: VooConfirmadoIn) -> service.VooParaGravar:
    return service.VooParaGravar(
        comecou_em=voo.comecou_em,
        terminou_em=voo.terminou_em,
        comecou_em_arquivo=voo.comecou_em_arquivo,
        duracao_segundos=voo.duracao_segundos,
        equipamento_serie=voo.equipamento_serie,
        equipamento_apelido=voo.equipamento_apelido,
        piloto=voo.piloto,
        lugar=voo.lugar,
        aircraft_id=voo.aircraft_id,
    )


@router.get("/aircraft/{aircraft_id}/horimetro", response_model=HorimetroOut)
async def read_horimetro(
    aircraft_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.aircraft.read"))],
) -> HorimetroOut:
    """As horas desta aeronave, somadas dos voos importados.

    Alimenta o controle de manutenção: é o translado e a calibração, que não vão ao
    relatório do MAPA, que fazem a revisão vencer junto com a aplicação.
    """
    aircraft = await session.get(Aircraft, aircraft_id)
    if aircraft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Aeronave não encontrada."
        )

    horas = await service.horimetro_da_aeronave(session, aircraft_id)
    return HorimetroOut(
        aircraft_id=horas.aircraft_id,
        voos=horas.voos,
        segundos_total=horas.segundos_total,
        segundos_aplicando=horas.segundos_aplicando,
        segundos_auxiliar=horas.segundos_auxiliar,
        area_ha=horas.area_ha,
        primeiro_voo=horas.primeiro_voo,
        ultimo_voo=horas.ultimo_voo,
    )


@router.put("/plans/{plan_id}", response_model=PlanOut)
async def update_plan(
    plan_id: uuid.UUID,
    payload: PlanUpdateIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> OperationalPlan:
    """Completa o planejamento, campo a campo.

    O talão não é preenchido de uma vez: nasce com contratante e área, recebe o receituário
    quando ele chega, e só depois do voo tem horímetro, tempo de serviço, tipo de bico e o
    aparelho com que o clima foi medido. **O que não vem no pedido não é tocado** — enviar
    o formulário pela metade não pode apagar o que a parte anterior preencheu.

    Até 18/11/2026 esta rota não existia, e metade dos campos do documento não tinha como
    ser preenchida: a coluna estava no banco, o PDF imprimia o rótulo, e a linha saía em
    branco para sempre. A quebra estava no schema, que é onde a corrente arrebenta sem dar
    erro em teste nenhum.
    """
    plan = await _plan_or_404(session, plan_id)

    campos_tocados: list[str] = []
    for campo, valor in payload.model_dump(exclude_unset=True).items():
        # A identidade não se troca por formulário: trocá-la deixaria órfão o voo, a
        # leitura de clima e a assinatura que apontam para este planejamento.
        if campo == "id":
            continue
        setattr(plan, campo, valor)
        campos_tocados.append(campo)

    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Contratante, propriedade, aeronave ou receituário não encontrados.",
        ) from exc
    # Quais campos foram tocados, e não o que passaram a valer: saber que o horímetro foi
    # alterado é o que responde à fiscalização. Guardar valor antigo e novo seria
    # histórico de alteração, que a ADR 0029 separa de propósito da trilha.
    _trilha(
        session,
        principal,
        "agro.plan.update",
        "plan",
        plan.id,
        {"campos": sorted(campos_tocados)},
    )
    return plan


@router.put("/plans/{plan_id}/maintenance", response_model=MaintenanceOut)
async def set_maintenance(
    plan_id: uuid.UUID,
    payload: MaintenanceIn,
    session: SessionDep,
    principal: CurrentPrincipal,
    _: Annotated[object, Depends(require("agro.plan.write"))],
) -> MaintenanceLog:
    """Grava uma linha do "Controle de Manutenção (Horas x Voo)" do talão.

    Uma por momento — inicial e final —, e o segundo envio do mesmo momento substitui o
    primeiro: é correção de leitura do horímetro, não um segundo voo.

    O `total` fica como vem e não é recalculado: o número é lido do mostrador do
    equipamento, e a soma das partes pode legitimamente não fechar com ele. Recalcular aqui
    poria no documento um número que nenhum horímetro mostrou.
    """
    await _plan_or_404(session, plan_id)

    existente = await session.scalar(
        select(MaintenanceLog).where(
            MaintenanceLog.plan_id == plan_id, MaintenanceLog.momento == payload.momento
        )
    )
    if existente is None:
        existente = MaintenanceLog(
            tenant_id=principal.tenant_id, plan_id=plan_id, momento=payload.momento
        )
        session.add(existente)

    for campo, valor in payload.model_dump(exclude={"momento"}).items():
        setattr(existente, campo, valor)

    await session.flush()
    return existente


@router.get("/plans/{plan_id}/maintenance", response_model=list[MaintenanceOut])
async def list_maintenance(
    plan_id: uuid.UUID,
    session: SessionDep,
    _: Annotated[object, Depends(require("agro.plan.read"))],
) -> list[MaintenanceLog]:
    await _plan_or_404(session, plan_id)
    resultado = await session.execute(
        select(MaintenanceLog).where(MaintenanceLog.plan_id == plan_id)
    )
    return list(resultado.scalars().all())
