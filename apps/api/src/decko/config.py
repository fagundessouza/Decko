from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# src/decko/config.py -> src -> api -> apps -> raiz do repositório
REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DECKO_",
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    debug: bool = False

    # Conexão da aplicação. Usa o papel decko_app, que está sujeito a RLS.
    database_url: str
    # Conexão das migrações. Usa o dono do schema; não é usada em tempo de requisição.
    migration_database_url: str

    secret_key: str
    # Conferir a senha escolhida contra vazamentos conhecidos. Desligar é para instalação
    # sem internet, onde a consulta é latência garantida sem resposta possível — ver
    # docs/adr/0011-senha-conhecidamente-vazada.md.
    breach_check_enabled: bool = True
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 60 * 60 * 24 * 14

    # Origens que podem chamar a API de outro domínio, separadas por vírgula.
    #
    # Vazio é o padrão, e quer dizer **nenhuma**: com front e API atrás do mesmo domínio —
    # ou atrás do proxy do Vite em desenvolvimento — não há requisição entre origens, e
    # ligar CORS sem precisar só amplia a superfície.
    cors_origins: str = ""

    # Conexões que a aplicação mantém com o banco. Era fixo em código, escolhido quando
    # havia uma empresa; vira configuração porque o número certo depende da máquina e da
    # quantidade de inquilinos — ver docs/adr/0015-modo-de-implantacao-e-licenca.md.
    #
    # Cada conexão custa memória **no PostgreSQL**, não só aqui: aumentar sem olhar o
    # `max_connections` do servidor troca um limite por outro.
    db_pool_size: int = 10
    db_max_overflow: int = 5

    # Para onde sai o aviso de que chegou pedido de contato pela página. Um POST de texto
    # puro, no formato do ntfy: `https://ntfy.sh/<um-tópico-que-só-você-sabe>`.
    #
    # Vazio é o padrão, e quer dizer **não avisa ninguém**: sem isso o comando
    # `decko-admin aviso-de-lead` diz que não há destino e sai sem erro, para que um
    # servidor sem a variável não acumule falha de timer.
    #
    # O tópico do ntfy é segredo, porque quem souber dele lê os avisos — por isso vem de
    # variável de ambiente, como todo o resto (regra 3 do `CLAUDE.md`). O que trafega por
    # ali não tem dado de ninguém: ver `AvisoDeLead`, no serviço do `core`.
    aviso_webhook_url: str = ""

    # Recebimento da assinatura pelo Asaas — ``docs/adr/0030-...``, decisão 8.
    #
    # As três nascem vazias e, vazias, **desligam a integração**: o webhook responde 503 e o
    # cliente HTTP recusa chamar. É o que permite este código estar em produção sem nada
    # ligado enquanto o enquadramento do CNPJ não sai (``docs/NEGOCIO.md``, seção 5.3).
    #
    # A URL não tem valor padrão de propósito. A documentação pública do Asaas que foi lida
    # só publica o servidor de testes (``https://api-sandbox.asaas.com``) e a página de
    # ambientes respondeu 404 — chutar o endereço de produção num módulo que move dinheiro
    # é pior que exigir que alguém confira na conta e preencha.
    # Cifra do CPF e do CNPJ de pessoa guardados no banco —
    # ``docs/adr/0031-documento-de-pessoa-criptografado.md``.
    #
    # **Perder esta chave é perder o dado.** O backup do banco não a carrega, de propósito.
    #
    # Vazia, o sistema **recusa gravar** documento de pessoa em vez de gravar em texto puro:
    # instalação que aceitasse gravar sem chave guardaria CPF aberto achando que está
    # protegido, que é o pior resultado possível. Quem não guarda CPF opera sem ela.
    encryption_key: str = ""

    asaas_api_url: str = ""
    asaas_api_key: str = ""
    # Não é a chave de API: a própria doc do Asaas pede para não reusar uma como token de
    # webhook. Esta só prova que quem bateu na porta conhece o combinado.
    asaas_webhook_token: str = ""

    @property
    def asaas_ligado(self) -> bool:
        """As três, ou nenhuma.

        Meia configuração é o pior estado possível: chave sem token aceitaria webhook de
        qualquer um, e token sem chave receberia aviso de cobrança que ninguém emitiu.
        """
        return bool(self.asaas_api_url and self.asaas_api_key and self.asaas_webhook_token)

    @property
    def allowed_origins(self) -> list[str]:
        """As origens, separadas, sem espaço em branco e sem barra no fim.

        A barra final é o erro fácil de cometer e difícil de enxergar: o navegador manda
        `Origin: https://x.vercel.app`, sem ela, e a comparação é exata — uma barra a mais
        na configuração faz o CORS recusar em silêncio, e o sintoma aparece como "não foi
        possível entrar".
        """
        return [
            origem.strip().rstrip("/") for origem in self.cors_origins.split(",") if origem.strip()
        ]

    @property
    def modules_dir(self) -> Path:
        return REPO_ROOT / "modules"

    @property
    def profiles_dir(self) -> Path:
        return REPO_ROOT / "profiles"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
