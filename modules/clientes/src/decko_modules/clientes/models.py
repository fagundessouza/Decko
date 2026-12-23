"""Quem compra da empresa.

Pessoa física ou jurídica, com um documento só: CPF ou CNPJ, conferido pelo dígito e
guardado sem máscara, como no resto do sistema.

O cliente **não é apagado**. Quem comprou aparece em venda, em nota e em trilha de
auditoria; apagar o cadastro deixaria documento apontando para o vazio. O que existe é
desativar, que tira da busca e das telas de lançamento.
"""

import uuid
from enum import StrEnum

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, validates

from decko.crypto import DocumentoCifrado, IndiceCego
from decko.db import Base, TenantMixin, TimestampMixin, primary_key


class TipoPessoa(StrEnum):
    FISICA = "fisica"
    JURIDICA = "juridica"


def _enum(python_enum: type, name: str) -> Enum:
    return Enum(
        python_enum,
        name=name,
        values_callable=lambda enum_class: [member.value for member in enum_class],
    )


class Cliente(TenantMixin, TimestampMixin, Base):
    """Um cliente da empresa."""

    __tablename__ = "clientes_cliente"
    __table_args__ = (
        # Documento é único quando existe. Cliente de balcão sem documento é comum e
        # permitido: exigir CPF para vender um pão travaria a loja.
        # A unicidade mora no índice cego, não no documento: o documento agora é cifrado, e
        # cifra autenticada produz texto diferente a cada gravação — unicidade sobre ela
        # aceitaria o mesmo CPF duas vezes sem reclamar.
        UniqueConstraint("tenant_id", "cpf_cnpj_indice", name="uq_clientes_cliente_cpf_cnpj"),
        Index("ix_clientes_cliente_tenant_id_nome", "tenant_id", "nome"),
        Index("ix_clientes_cliente_tenant_id_ativo", "tenant_id", "ativo"),
        # Uma empresa da plataforma é apontada por no máximo um contato. Duas assinaturas
        # pagando o mesmo acesso tornaria "está bloqueada?" uma pergunta sem resposta, e
        # quem recusa a segunda é o banco.
        UniqueConstraint("tenant_assinante_id", name="uq_clientes_cliente_tenant_assinante_id"),
    )

    id: Mapped[uuid.UUID] = primary_key()

    tipo: Mapped[TipoPessoa] = mapped_column(
        _enum(TipoPessoa, "clientes_tipo_pessoa"), nullable=False, default=TipoPessoa.FISICA
    )
    # Nome da pessoa ou razão social da empresa. Um campo só: a distinção é do tipo, e
    # duas colunas sempre acabam com uma delas vazia.
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    # Nome de fantasia, para empresa. A nota sai com a razão social; o balcão chama pelo
    # fantasia, e procurar por ele é o que o vendedor faz.
    apelido: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Qual empresa **da plataforma** este contato é, quando ele é uma.
    #
    # É o que liga "quem o Decko cobra" a "quem usa o Decko": sem isto, bloquear uma
    # assinatura não tem o que bloquear. Nulo é o caso normal — cliente de balcão não é
    # empresa nenhuma na plataforma, e academia cobra mensalidade de aluno que não usa
    # sistema. Ver docs/adr/0021-nivel-de-plataforma.md, decisão 4.
    #
    # `RESTRICT`: apagar a empresa por baixo de uma assinatura que a cobra não pode ser
    # silencioso.
    tenant_assinante_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenant.id", ondelete="RESTRICT"), nullable=True
    )

    # Só os dígitos, conferidos pelo dígito verificador.
    #
    # **Guardado cifrado** desde 23/12/2026 — ver
    # ``docs/adr/0031-documento-de-pessoa-criptografado.md``. O tipo cuida disso sozinho: o
    # código deste módulo continua lendo e escrevendo o documento em texto, e nunca vê o
    # texto cifrado. A coluna é ``Text`` porque cifra autenticada leva nonce e selo, e não
    # cabe em 14 caracteres.
    cpf_cnpj: Mapped[str | None] = mapped_column(DocumentoCifrado, nullable=True)
    # O HMAC pelo qual se procura o documento sem poder lê-lo. Recebe o documento e guarda o
    # resumo: a unicidade e a busca por igualdade moraram em ``cpf_cnpj`` até a cifra entrar,
    # e cifra autenticada dá texto diferente a cada gravação — o que quebraria as duas.
    cpf_cnpj_indice: Mapped[str | None] = mapped_column(IndiceCego, nullable=True)

    @validates("cpf_cnpj")
    def _espelhar_indice(self, _campo: str, valor: str | None) -> str | None:
        """Mantém o índice cego em dia sozinho, a cada escrita no documento.

        **Está aqui, e não em cada ponto de escrita, de propósito.** Índice que depende de
        alguém lembrar de preencher é índice que um dia fica vazio — e índice vazio passa
        silenciosamente pela unicidade, deixando entrar o mesmo CPF duas vezes. O tipo
        ``IndiceCego`` recebe o documento e guarda o HMAC, então basta repassar o valor.
        """
        self.cpf_cnpj_indice = valor
        return valor

    # Inscrição estadual, para empresa. "ISENTO" é resposta válida e por isso é texto.
    inscricao_estadual: Mapped[str | None] = mapped_column(String(40), nullable=True)

    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Endereço em campos separados, e não em texto livre, porque é o que a nota fiscal
    # exige um dia e o que permite achar cliente por cidade.
    cep: Mapped[str | None] = mapped_column(String(8), nullable=True)
    logradouro: Mapped[str | None] = mapped_column(String(200), nullable=True)
    numero: Mapped[str | None] = mapped_column(String(20), nullable=True)
    complemento: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bairro: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cidade: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uf: Mapped[str | None] = mapped_column(String(2), nullable=True)

    observacao: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Desativado some da busca e das telas de lançamento, mas continua existindo para os
    # documentos que já o citam.
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


TENANT_SCOPED_TABLES = (Cliente.__tablename__,)
