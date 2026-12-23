"""A conversa com o Asaas: criar assinante lá, criar a assinatura, e nada mais.

Decisões e o que ficou de fora de propósito:
``docs/adr/0030-recebimento-da-assinatura-pela-plataforma.md``.

**Este módulo não decide valor.** Ele leva para o Asaas o que o ``assinaturas`` já definiu, e
traz de volta os identificadores. Quem decide quanto se cobra é o plano, no nosso banco.

O que **não** está aqui, e cada ausência tem motivo registrado no ADR: cartão de crédito
(tem endpoint próprio e traz dado de cartão para dentro), nota fiscal (depende do
enquadramento do CNPJ, não do código) e estorno (mexe na régua de acesso e merece decisão
própria).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import httpx

# Tempo limite **finito**, e curto. Chamada de provedor acontece dentro de uma requisição
# nossa: provedor lento sem teto vira requisição nossa pendurada, e conexão pendurada no
# banco atrás dela.
TIMEOUT = 20.0

# Os valores que a API aceita na criação, escritos como ela espera. São constantes e não
# enum porque vêm de fora: quem manda neles é o Asaas, e inventar nome nosso para eles
# criaria uma tradução a manter sem ganho nenhum.
COBRANCA_PIX = "PIX"
COBRANCA_BOLETO = "BOLETO"
CICLO_MENSAL = "MONTHLY"


class AsaasError(Exception):
    """Falha ao falar com o Asaas, ou configuração ausente."""


@dataclass(frozen=True, slots=True)
class Credenciais:
    """O endereço e a chave, vindos de variável de ambiente \u2014 nunca de código.

    A URL não tem valor padrão: a documentação pública lida só publica o servidor de testes,
    e chutar o endereço de produção em código que move dinheiro não se faz.
    """

    api_url: str
    api_key: str

    def __post_init__(self) -> None:
        if not self.api_url or not self.api_key:
            raise AsaasError(
                "Asaas não configurado: DECKO_ASAAS_API_URL e DECKO_ASAAS_API_KEY são "
                "obrigatórias para falar com o provedor."
            )


def _cabecalhos(credenciais: Credenciais) -> dict[str, str]:
    return {
        "access_token": credenciais.api_key,
        "Content-Type": "application/json",
        # A doc do Asaas pede identificação própria em todos os exemplos.
        "User-Agent": "Decko/0.1.0",
    }


def _erro_de(resposta: httpx.Response) -> str:
    """A mensagem do Asaas, quando ele manda uma.

    O corpo de erro dele vem como ``{"errors": [{"code", "description"}]}``. Quando não vier
    assim \u2014 porque mudou, ou porque o que respondeu não foi o Asaas \u2014 o código HTTP ainda
    diz algo, e é melhor que estourar tentando ler o que não está lá.
    """
    try:
        corpo = resposta.json()
        erros = corpo.get("errors") or []
        if erros:
            return "; ".join(str(e.get("description") or e.get("code") or e) for e in erros)
    except (ValueError, AttributeError):
        pass
    return f"HTTP {resposta.status_code}"


async def _pedir(
    credenciais: Credenciais,
    caminho: str,
    corpo: dict[str, object],
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, object]:
    url = f"{credenciais.api_url.rstrip('/')}{caminho}"
    try:
        if client is not None:
            resposta = await client.post(url, json=corpo, headers=_cabecalhos(credenciais))
        else:
            async with httpx.AsyncClient(timeout=TIMEOUT) as proprio:
                resposta = await proprio.post(url, json=corpo, headers=_cabecalhos(credenciais))
    except httpx.HTTPError as exc:
        raise AsaasError(f"Asaas inacessível ({type(exc).__name__}).") from exc

    # A doc do Asaas responde 200 na criação, não 201. Aceitar os dois evita quebrar se eles
    # corrigirem isso um dia.
    if resposta.status_code not in (200, 201):
        raise AsaasError(f"Asaas recusou: {_erro_de(resposta)}")

    dados = resposta.json()
    if not isinstance(dados, dict) or not dados.get("id"):
        raise AsaasError("Asaas respondeu sem identificador.")
    return dados


async def criar_assinante(
    credenciais: Credenciais,
    *,
    nome: str,
    cpf_cnpj: str,
    email: str | None = None,
    referencia_externa: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> str:
    """Cria o assinante no Asaas e devolve o ``cus_...``.

    ``referencia_externa`` leva o id do nosso cliente. Ela existe porque **a própria doc
    avisa que a API permite criar clientes duplicados**: se a chamada estourar por tempo
    esgotado sem a gente saber se criou, é por ela que se confere antes de repetir.
    """
    corpo: dict[str, object] = {"name": nome, "cpfCnpj": cpf_cnpj}
    if email:
        corpo["email"] = email
    if referencia_externa:
        corpo["externalReference"] = referencia_externa
    dados = await _pedir(credenciais, "/v3/customers", corpo, client=client)
    return str(dados["id"])


async def criar_assinatura(
    credenciais: Credenciais,
    *,
    assinante_asaas_id: str,
    valor: Decimal,
    primeiro_vencimento: date,
    forma: str = COBRANCA_PIX,
    descricao: str | None = None,
    referencia_externa: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> str:
    """Cria a assinatura recorrente e devolve o ``sub_...``.

    **Criar não confirma pagamento nenhum** \u2014 a doc do Asaas diz isso com todas as letras, e
    as cobranças vão sendo geradas ao longo da recorrência. Quem avisa que o dinheiro entrou
    é o webhook, e só o evento ``PAYMENT_RECEIVED`` baixa (ADR 0030, decisão 7).
    """
    corpo: dict[str, object] = {
        "customer": assinante_asaas_id,
        "billingType": forma,
        "value": float(valor),
        "nextDueDate": primeiro_vencimento.isoformat(),
        "cycle": CICLO_MENSAL,
    }
    if descricao:
        corpo["description"] = descricao
    if referencia_externa:
        corpo["externalReference"] = referencia_externa
    dados = await _pedir(credenciais, "/v3/subscriptions", corpo, client=client)
    return str(dados["id"])
