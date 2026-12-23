"""As quatro tabelas do núcleo: local, ordem, execução e evidência.

O que entra aqui é o que um **segundo ofício** precisaria com o mesmo significado. Praga
alvo e diluição não entram: são de ``pragas``. Reservatório e permissão de entrada em
espaço confinado não entram: são de ``reservatorios``. Aeronave e croqui não entram: são
do ``agro``.

O critério está no ADR 0033, decisão 1, e existe para o núcleo não virar depósito.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from decko.db import Base, TenantMixin, TimestampMixin, primary_key
from decko_modules.servicos.estados import EstadoOrdem, Momento


def _enum(python_enum: type, name: str) -> Enum:
    return Enum(
        python_enum,
        name=name,
        values_callable=lambda enum_class: [member.value for member in enum_class],
    )


class Local(TenantMixin, TimestampMixin, Base):
    """Onde o serviço acontece.

    **Não é o endereço do cliente.** Um condomínio contrata uma vez e tem dez blocos; uma
    rede de lanchonetes contrata uma vez e tem seis lojas. O documento que a norma exige
    pede o endereço do imóvel atendido, não o da sede de quem assina o contrato — então
    local é entidade, e não um campo do cliente.
    """

    __tablename__ = "servicos_local"
    __table_args__ = (
        Index("ix_servicos_local_tenant_id_cliente_id", "tenant_id", "cliente_id"),
        Index("ix_servicos_local_tenant_id_nome", "tenant_id", "nome"),
    )

    id: Mapped[uuid.UUID] = primary_key()

    # Aponta para o cadastro de clientes, declarado em `depends`. RESTRICT: apagar um
    # cliente que tem local atendido deixaria ordem de serviço apontando para o vazio.
    cliente_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("clientes_cliente.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Como a equipe chama o lugar: "Bloco B", "Loja do Setor Bueno".
    nome: Mapped[str] = mapped_column(String(200), nullable=False)

    cep: Mapped[str | None] = mapped_column(String(8), nullable=True)
    logradouro: Mapped[str | None] = mapped_column(String(200), nullable=True)
    numero: Mapped[str | None] = mapped_column(String(20), nullable=True)
    complemento: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bairro: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cidade: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uf: Mapped[str | None] = mapped_column(String(2), nullable=True)

    # Quem abre a porta, e como falar com essa pessoa. Dado pessoal de terceiro, não do
    # cliente: o zelador não assinou contrato nenhum.
    responsavel_no_local: Mapped[str | None] = mapped_column(String(200), nullable=True)
    telefone_no_local: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # "Chave na portaria", "só depois das 18h", "cão solto no quintal". Texto livre de
    # propósito: tentar catalogar restrição de acesso é inventar regra de negócio.
    instrucao_de_acesso: Mapped[str | None] = mapped_column(Text(), nullable=True)


class Ordem(TenantMixin, TimestampMixin, Base):
    """A ordem de serviço.

    O ``tipo`` é texto, e não enum, de propósito: o núcleo não conhece as verticais. Enum
    obrigaria a alterar o núcleo a cada ofício novo — ver ADR 0033, decisão 4.
    """

    __tablename__ = "servicos_ordem"
    __table_args__ = (
        Index("ix_servicos_ordem_tenant_id_estado", "tenant_id", "estado"),
        Index("ix_servicos_ordem_tenant_id_local_id", "tenant_id", "local_id"),
        Index("ix_servicos_ordem_tenant_id_agendada_para", "tenant_id", "agendada_para"),
    )

    id: Mapped[uuid.UUID] = primary_key()

    local_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("servicos_local.id", ondelete="RESTRICT"),
        nullable=False,
    )

    tipo: Mapped[str] = mapped_column(String(60), nullable=False)

    estado: Mapped[EstadoOrdem] = mapped_column(
        _enum(EstadoOrdem, "servicos_estado_ordem"),
        nullable=False,
        default=EstadoOrdem.AGENDADA,
    )

    agendada_para: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Quem vai executar. SET NULL porque o usuário pode sair da empresa, e a ordem que ele
    # executou continua existindo — o nome de quem foi fica na execução, não aqui.
    executor_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("user_account.id", ondelete="SET NULL"), nullable=True
    )

    observacao: Mapped[str | None] = mapped_column(Text(), nullable=True)

    # Por que parou, quando o estado é `interrompida`. Sem acesso, sem água, local
    # ocupado. É o que separa "não deu" de "ninguém foi".
    motivo_interrupcao: Mapped[str | None] = mapped_column(Text(), nullable=True)
    motivo_cancelamento: Mapped[str | None] = mapped_column(Text(), nullable=True)


class Execucao(TenantMixin, TimestampMixin, Base):
    """O que de fato aconteceu na visita.

    Separada da ordem porque ordem é o que foi **combinado** e execução é o que
    **aconteceu**. Quando os dois divergem — e divergem — quem prova o serviço é esta.

    A ``chave_de_idempotencia`` é gerada no aparelho, na hora da chegada, e é única por
    empresa. É ela que torna a sincronização offline segura: o celular pode reenviar a
    mesma chegada quantas vezes a rede o obrigar, e o servidor devolve a execução que já
    existe em vez de abrir uma segunda.
    """

    __tablename__ = "servicos_execucao"
    __table_args__ = (
        # Uma execução por ordem: a visita é uma só. Retomar depois de interromper
        # continua a mesma execução, com o fim gravado mais tarde.
        UniqueConstraint("ordem_id", name="uq_servicos_execucao_ordem_id"),
        # **A defesa contra duplicata vem do banco, não do código.** Dois celulares
        # reenviando a mesma chegada ao mesmo tempo passariam por qualquer verificação
        # feita antes do INSERT; quem recusa a segunda é o índice único.
        UniqueConstraint("tenant_id", "chave_de_idempotencia", name="uq_servicos_execucao_chave"),
    )

    id: Mapped[uuid.UUID] = primary_key()

    ordem_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("servicos_ordem.id", ondelete="CASCADE"),
        nullable=False,
    )

    chave_de_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)

    chegada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    inicio_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fim_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Onde o aparelho estava quando registrou a chegada. Prova que alguém esteve no local,
    # e é o que o cliente pergunta quando duvida da visita.
    latitude: Mapped[float | None] = mapped_column(Numeric(10, 7), nullable=True)
    longitude: Mapped[float | None] = mapped_column(Numeric(10, 7), nullable=True)

    executado_por_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("user_account.id", ondelete="SET NULL"), nullable=True
    )

    # O nome de quem executou, copiado na hora. Não é redundância do usuário: se a pessoa
    # sair da empresa e o cadastro for desativado, o documento já emitido continua
    # precisando dizer quem foi.
    executado_por_nome: Mapped[str | None] = mapped_column(String(200), nullable=True)


class Evidencia(TenantMixin, TimestampMixin, Base):
    """A foto que prova.

    Guarda **quando foi colhida pelo aparelho** (``capturada_em``) além de quando chegou
    ao servidor (``created_at``): em visita offline os dois são horas diferentes, e o que
    vale para o documento é o primeiro.

    O arquivo em si não mora aqui — este é o registro do que existe e de que momento é.
    """

    __tablename__ = "servicos_evidencia"
    __table_args__ = (
        Index("ix_servicos_evidencia_tenant_id_ordem_id", "tenant_id", "ordem_id"),
        # A mesma foto reenviada pelo celular não vira duas linhas, pelo mesmo motivo da
        # chave de execução.
        UniqueConstraint("tenant_id", "chave_de_idempotencia", name="uq_servicos_evidencia_chave"),
    )

    id: Mapped[uuid.UUID] = primary_key()

    ordem_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("servicos_ordem.id", ondelete="CASCADE"),
        nullable=False,
    )

    chave_de_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)

    momento: Mapped[Momento] = mapped_column(
        _enum(Momento, "servicos_momento_evidencia"), nullable=False
    )

    capturada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Onde o arquivo está. Caminho e não conteúdo: foto em coluna de banco deixa o dump
    # impraticável, e o alvo inclui conexão ruim.
    arquivo: Mapped[str] = mapped_column(String(500), nullable=False)

    legenda: Mapped[str | None] = mapped_column(Text(), nullable=True)

    # Largura em bytes, para conferir que o arquivo chegou inteiro.
    tamanho_bytes: Mapped[int | None] = mapped_column(Integer(), nullable=True)


#: As tabelas desta ramificação que são de uma empresa. A migração usa esta lista para
#: ligar RLS, e o teste de isolamento usa para conferir que nenhuma ficou de fora.
TENANT_SCOPED_TABLES: tuple[str, ...] = (
    Local.__tablename__,
    Ordem.__tablename__,
    Execucao.__tablename__,
    Evidencia.__tablename__,
)
