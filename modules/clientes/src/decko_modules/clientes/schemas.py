import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, field_validator
from pydantic_core import PydanticCustomError

from decko.documents import pydantic_cpf_cnpj
from decko_modules.clientes.models import TipoPessoa


def _optional_documento(value: str | None) -> str | None:
    """Campo em branco é ausência de documento; qualquer outra coisa é conferida.

    Cliente de balcão sem CPF é comum: exigir documento para vender um pão travaria a
    loja. O que não pode é aceitar um número que não fecha.
    """
    if value is None or value.strip() == "":
        return None
    # Valor mascarado nunca pode voltar como se fosse documento.
    #
    # O caso real: quem não tem ``clientes.cliente.documento`` recebe ``***.982.247-**`` na
    # listagem. Se a tela devolvesse isso num salvamento, o CPF verdadeiro seria sobrescrito
    # pela máscara — perda silenciosa do dado que esta mudança existe para proteger.
    # Ver ``docs/adr/0031-documento-de-pessoa-criptografado.md``, decisão 5.
    if "*" in value:
        raise PydanticCustomError(
            "cpf_cnpj",
            "Este documento está oculto para você. Peça a permissão de ver documento, ou "
            "deixe o campo como está — salvar assim apagaria o documento verdadeiro.",
        )
    return pydantic_cpf_cnpj(value)


def _so_digitos(value: str | None) -> str | None:
    if value is None:
        return None
    apenas = "".join(caractere for caractere in value if caractere.isdigit())
    return apenas or None


OptionalDocumento = Annotated[str | None, BeforeValidator(_optional_documento)]
OptionalCep = Annotated[str | None, BeforeValidator(_so_digitos)]


class ClienteIn(BaseModel):
    # Identidade gerada no aparelho, quando o cadastro nasceu sem rede.
    #
    # É o que torna o reenvio idempotente sem inventar um segundo campo de correlação:
    # mandar o mesmo cadastro duas vezes é mandar a mesma chave primária. Nulo é o caso
    # de quem está online — aí o servidor gera, como sempre fez. Ver ADR 0019, decisão 2.
    id: uuid.UUID | None = None

    tipo: TipoPessoa = TipoPessoa.FISICA
    nome: str = Field(min_length=1, max_length=200)
    apelido: str | None = Field(default=None, max_length=200)
    # Qual empresa da plataforma este contato é, quando ele é uma. Nulo é o caso normal:
    # cliente de balcão não é empresa nenhuma — ver ADR 0021, decisão 4.
    tenant_assinante_id: uuid.UUID | None = None

    cpf_cnpj: OptionalDocumento = None
    inscricao_estadual: str | None = Field(default=None, max_length=40)

    email: EmailStr | None = None
    telefone: str | None = Field(default=None, max_length=20)

    cep: OptionalCep = None
    logradouro: str | None = Field(default=None, max_length=200)
    numero: str | None = Field(default=None, max_length=20)
    complemento: str | None = Field(default=None, max_length=100)
    bairro: str | None = Field(default=None, max_length=100)
    cidade: str | None = Field(default=None, max_length=100)
    uf: str | None = Field(default=None, min_length=2, max_length=2)

    observacao: str | None = None

    @field_validator("uf")
    @classmethod
    def _uf_maiuscula(cls, value: str | None) -> str | None:
        """``go`` e ``GO`` são a mesma unidade federativa; guardar as duas não é."""
        return value.upper() if value else value


class ClienteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: TipoPessoa
    nome: str
    apelido: str | None
    tenant_assinante_id: uuid.UUID | None = None

    cpf_cnpj: str | None
    # Diz à tela que o documento acima está escondido, para ela bloquear o campo em vez de
    # deixar o usuário salvar a máscara por cima do documento. Sem isto a tela não tem como
    # saber: ``***.982.247-**`` é só texto.
    cpf_cnpj_mascarado: bool = False
    inscricao_estadual: str | None

    email: str | None
    telefone: str | None

    cep: str | None
    logradouro: str | None
    numero: str | None
    complemento: str | None
    bairro: str | None
    cidade: str | None
    uf: str | None

    observacao: str | None
    ativo: bool
