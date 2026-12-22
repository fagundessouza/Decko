import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field

from decko.documents import pydantic_cpf_cnpj
from decko_modules.core.security import MIN_PASSWORD_LENGTH


def _optional_cnpj(value: str | None) -> str | None:
    """Campo em branco é ausência de CNPJ; qualquer outra coisa é conferida.

    Apagar o campo precisa continuar possível — a empresa pode tê-lo digitado errado e
    querer tirá-lo enquanto confere o papel.
    """
    if value is None or value.strip() == "":
        return None
    return pydantic_cpf_cnpj(value)


OptionalCnpj = Annotated[str | None, BeforeValidator(_optional_cnpj)]


class LoginRequest(BaseModel):
    # O e-mail é único por empresa, não globalmente, então o login precisa dizer em qual
    # empresa está entrando.
    tenant_slug: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    # Nome do esquema HTTP exigido pela RFC 6750, não um segredo.
    token_type: str = "bearer"  # noqa: S105
    expires_in: int


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str


class TenantProfileOut(TenantOut):
    """A empresa como ela sai impressa no cabeçalho de um documento."""

    cnpj: str | None
    registro_mapa: str | None
    crea: str | None
    cda: str | None
    inscricao_estadual: str | None
    inscricao_municipal: str | None
    rodape: str | None


class TenantProfileIn(BaseModel):
    """Edição da identificação da empresa.

    O ``slug`` fica de fora: é o que a pessoa digita para entrar, e trocá-lo trancaria
    todo mundo do lado de fora. Entra num fluxo próprio, se um dia for preciso.
    """

    name: str = Field(min_length=1, max_length=200)
    cnpj: OptionalCnpj = None
    registro_mapa: str | None = Field(default=None, max_length=60)
    crea: str | None = Field(default=None, max_length=40)
    cda: str | None = Field(default=None, max_length=40)
    inscricao_estadual: str | None = Field(default=None, max_length=40)
    inscricao_municipal: str | None = Field(default=None, max_length=40)
    rodape: str | None = Field(default=None, max_length=300)


class ModuleOut(BaseModel):
    """Um módulo disponível na plataforma, com o estado dele nesta empresa."""

    name: str
    label: str
    version: str
    # Obrigatório não pode ser desativado e vale como ativo sempre.
    required: bool
    active: bool
    # Como aparece na vitrine. Vem do manifesto do módulo, não de uma lista na interface.
    category: str
    summary: str
    icon: str
    # Cor de identidade na vitrine. Nome do papel; o valor está nos tokens.
    accent: str
    # O que o módulo precisa que já esteja instalado. A vitrine avisa antes de instalar.
    depends: list[str]
    # Se o módulo traz itens iniciais. A empresa que o instalou antes de a semente existir
    # não os tem, e a vitrine é onde ela pede — ver ADR 0010, decisão 3.
    has_seed: bool = False


class SeedResultOut(BaseModel):
    """O que a carga de itens iniciais acrescentou.

    Devolve os identificadores, e não só a contagem, para a conferência saber **o que**
    entrou. A tela mostra o número, porque ``comercial.unidade.un`` não é frase para quem
    opera uma loja.
    """

    module: str
    created: list[str]


class AuditEntryOut(BaseModel):
    """Uma linha da trilha, como a tela de consulta a mostra.

    ``action`` sai como está — ``auth.login.failed`` — e quem traduz para o português é a
    interface. Texto de tela no servidor obrigaria a soltar versão do servidor para
    corrigir uma palavra, e a interface precisa mesmo de um padrão para ação que ela ainda
    não conhece.
    """

    id: uuid.UUID
    action: str
    entity: str
    entity_id: str | None
    data: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime
    user_id: uuid.UUID | None
    # Nulo quando a ação não teve autor, ou quando o usuário foi removido depois: a chave
    # estrangeira é SET NULL, e a trilha sobrevive a quem a gerou.
    author: str | None


class AuditPageOut(BaseModel):
    """Uma página da trilha, com o total para a tela saber o tamanho do histórico."""

    total: int
    entries: list[AuditEntryOut]


class ProfileOut(BaseModel):
    """Um segmento que a plataforma sabe configurar.

    É um conjunto de módulos, não um vínculo: a empresa não "é" de um segmento, ela tem
    módulos ativos — ver docs/adr/0005-perfil-de-segmento.md.
    """

    name: str
    label: str
    description: str
    modules: list[str]
    active: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    last_login_at: datetime | None
    # A tela precisa saber na entrada: quem tem senha inicial não passa da troca.
    must_change_password: bool = False
    # Para a tela dizer "trocar o PIN" em vez de "definir", e nada além disso.
    tem_pin: bool = False


class SessionOut(BaseModel):
    user: UserOut
    tenant: TenantOut
    permissions: list[str]
    # Quem vende o Decko enxerga quem o usa. Fica **fora** do `UserOut` de propósito: o
    # `UserOut` é o que a tela de equipe lista, e a marca de plataforma não aparece lá nem
    # é mexida de lá — ver docs/adr/0021-nivel-de-plataforma.md, decisão 1.
    #
    # Aqui ela serve só para o menu existir; quem de fato guarda a área é o
    # `require_platform_admin`, que confere no banco a cada requisição.
    is_platform_admin: bool = False
    # Módulos ativos nesta empresa. A interface monta o menu a partir daqui: ter a
    # permissão de um módulo não significa que a empresa o contratou.
    active_modules: list[str]


# ----------------------------------------------------------------------- equipe da loja


class PapelResumoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None


class PapelOut(PapelResumoOut):
    """O papel e o que ele concede.

    As permissões vêm na resposta porque o dono precisa ver o que está dando antes de dar.
    """

    permissoes: list[str]


class EmpresaDaPlataformaOut(BaseModel):
    """Uma empresa que usa o Decko, como quem o vende a enxerga.

    Só o que a tabela `tenant` já diz: nome, identificador, se está ativa e desde quando.
    **Nada de dentro dela** — ver `docs/adr/0021-nivel-de-plataforma.md`, decisão 3.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    is_active: bool
    created_at: datetime


class PapelIn(BaseModel):
    """Um papel montado pelo dono: nome, por que existe, e o que concede."""

    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    permissoes: list[str] = Field(default_factory=list)


class ModuloPermissoesOut(BaseModel):
    """As permissões de um módulo, agrupadas para a tela não virar uma lista de sessenta."""

    modulo: str
    label: str
    permissoes: list[str]


class MembroOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    last_login_at: datetime | None
    # Quem ainda não trocou a senha inicial ainda não é dono da própria credencial.
    must_change_password: bool
    # Se tem PIN, não qual é. O dono precisa saber quem já consegue trocar de operador no
    # balcão; o segredo continua sendo só da pessoa.
    tem_pin: bool
    # O crachá não é segredo: é um cartão que a loja emite e que identifica, sozinho não
    # entra. Aparece para o dono poder conferir e reemitir.
    cracha: str | None
    papeis: list[PapelResumoOut]


class MembroIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    # Inicial: o sistema obriga a troca na primeira entrada — ADR 0020, decisão 6.
    senha_inicial: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)
    papeis: list[uuid.UUID] = Field(default_factory=list)


class MembroPatchIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)


class PapeisIn(BaseModel):
    """Substitui o conjunto: a tela mostra tudo, e quem desmarca espera que saia."""

    papeis: list[uuid.UUID] = Field(default_factory=list)


class TrocaDeSenhaIn(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=256)
    nova_senha: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)


class RedefinicaoDeSenhaIn(BaseModel):
    """O dono devolve o acesso a quem esqueceu. Não há senha atual: é esse o ponto."""

    nova_senha: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)


class RedefinicaoOut(BaseModel):
    """O que a tela precisa dizer depois: a pessoa troca ao entrar, e as sessões caíram."""

    sessoes_encerradas: int


# ------------------------------------------------------------------- entrada rápida


class EntrarPorPinIn(BaseModel):
    """Troca de operador na estação. Um dos dois identifica; o PIN autentica."""

    pin: str = Field(min_length=1, max_length=16)
    user_id: uuid.UUID | None = None
    # Código impresso no cartão, lido pelo mesmo leitor de código de barras das vendas.
    cracha: str | None = Field(default=None, max_length=60)


class DefinirPinIn(BaseModel):
    """A pessoa define o próprio PIN, confirmando com a senha dela."""

    senha: str = Field(min_length=1, max_length=256)
    pin: str = Field(min_length=1, max_length=16)


class CrachaIn(BaseModel):
    """Vazio apaga o crachá."""

    cracha: str | None = Field(default=None, max_length=60)


class OperadorOut(BaseModel):
    """Quem dá para escolher na troca de operador. Só o nome sai daqui."""

    id: uuid.UUID
    nome: str


class LeadIn(BaseModel):
    """O pedido de contato vindo da página pública.

    Pede só o que serve para ligar de volta. Nada de CPF, nada de endereço: é formulário
    aberto na internet, e cada campo a mais é dado pessoal guardado sem necessidade.
    """

    nome: str = Field(min_length=2, max_length=200)
    email: EmailStr
    empresa: str | None = Field(default=None, max_length=200)
    telefone: str | None = Field(default=None, max_length=30)
    segmento: str | None = Field(default=None, max_length=80)
    mensagem: str | None = Field(default=None, max_length=2000)
    #: De onde a pessoa veio: campanha, indicação, busca.
    origem: str | None = Field(default=None, max_length=200)
    #: Marcar que aceita ser contatada. É a base legal do contato, então é obrigatório.
    consentimento: bool
    #: Campo-armadilha: invisível na página, preenchido só por robô. Chega preenchido, o
    #: pedido é recusado — sem CAPTCHA, que empurraria o custo do nosso spam para a
    #: paciência de quem quer falar com a gente.
    site: str | None = Field(default=None, max_length=200)


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    empresa: str | None
    email: str
    telefone: str | None
    segmento: str | None
    mensagem: str | None
    origem: str | None
    created_at: datetime
    consentimento_em: datetime
    atendido_em: datetime | None
    observacao: str | None


class LeadAtendimentoIn(BaseModel):
    """O que mudou depois de alguém falar com a pessoa."""

    atendido: bool = True
    observacao: str | None = Field(default=None, max_length=2000)


class LeadRecebidoOut(BaseModel):
    """A resposta do formulário público.

    Devolve só isto, e sempre isto: dizer mais — "já existe um cadastro com este e-mail",
    por exemplo — transformaria a página numa forma de descobrir quem é cliente do Decko
    perguntando de fora.
    """

    recebido: bool
