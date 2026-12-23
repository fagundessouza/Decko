"""Cifra do documento de pessoa, e o índice que permite procurá-lo mesmo cifrado.

Decisões e o que foi recusado: ``docs/adr/0031-documento-de-pessoa-criptografado.md``.

Mora aqui, junto de ``documents.py`` e ``db.py``, e não dentro de um módulo de negócio: três
módulos guardam documento de pessoa, e a regra de como guardar não é de nenhum deles.

**Perder a chave é perder o dado.** Não há recuperação — é essa a propriedade pela qual se
está pagando. O backup do banco não carrega a chave, de propósito: backup que leva o dado e a
chave juntos não protege de nada.
"""

from __future__ import annotations

import base64
import hmac
import os
from hashlib import sha256
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import String, Text, TypeDecorator

from decko.config import get_settings
from decko.documents import strip_mask

# O rótulo da versão da chave vai no começo do texto cifrado. Não existe máquina de rotação
# ainda; existe o rótulo, que é o que torna possível construí-la sem ter de adivinhar depois,
# linha a linha, qual chave cifrou o quê (ADR 0031, decisão 2).
VERSAO = "v1"

# AES-GCM pede nonce de 96 bits, que é o tamanho recomendado para ele.
NONCE_BYTES = 12

# Rótulos do HKDF. Chaves diferentes para trabalhos diferentes, derivadas de um segredo só:
# usar a mesma chave para cifrar e para calcular o índice é o erro clássico aqui.
_INFO_CIFRA = b"decko/documento/cifra/v1"
_INFO_INDICE = b"decko/documento/indice-cego/v1"


class ChaveAusenteError(RuntimeError):
    """Não há chave configurada, e a operação pedida precisa de uma.

    Esta falha é **alta de propósito**. Instalação sem chave que aceitasse gravar guardaria
    CPF em texto puro achando que está protegido, que é o pior resultado possível — por isso
    gravar sem chave estoura em vez de degradar (ADR 0031, decisão 6).
    """


class DocumentoIlegivelError(ValueError):
    """O texto cifrado não abre com a chave de agora.

    Chave trocada, texto adulterado, ou linha gravada por outra instalação. A cifra é
    autenticada: adulterar não produz um CPF diferente, produz este erro.
    """


def _chave_mestra() -> bytes:
    """A chave de 32 bytes, em base64, vinda do ambiente.

    Lida a cada chamada, e não guardada em variável de módulo, para que trocar a variável não
    exija reiniciar o processo em teste. O custo é desprezível perto da cifra em si.
    """
    # Lida pelo mesmo caminho de todo segredo do projeto, e não de ``os.environ`` cru: é o
    # que faz o ``.env`` valer também aqui. Ler o ambiente direto funcionava no servidor, onde
    # systemd exporta tudo, e falhava em desenvolvimento e na migração — onde o ``.env`` só
    # existe para quem passa pelo ``get_settings``.
    bruta = get_settings().encryption_key
    if not bruta:
        raise ChaveAusenteError(
            "DECKO_ENCRYPTION_KEY não está configurada. Sem ela o sistema não grava "
            "CPF nem CNPJ de pessoa, porque gravar em texto puro seria pior que recusar."
        )
    # Os dois alfabetos do base64 são aceitos, e isto não é conveniência: é o conserto de uma
    # bomba-relógio.
    #
    # ``openssl rand -base64 32``, que os instaladores usam, produz o alfabeto **padrão** (com
    # ``+`` e ``/``). ``base64.urlsafe_b64decode`` hoje aceita esses caracteres, mas o Python
    # já avisa que vai passar a **descartá-los**. No dia dessa atualização a mesma variável de
    # ambiente derivaria uma chave diferente, em silêncio, e **todo documento gravado viraria
    # ilegível** — a falha apareceria como "documento ilegível" muito depois, longe da causa.
    #
    # A tradução deixa os dois alfabetos darem sempre os mesmos 32 bytes, hoje e depois.
    try:
        chave = base64.b64decode(bruta.strip().replace("-", "+").replace("_", "/"), validate=True)
    except (ValueError, TypeError) as exc:
        raise ChaveAusenteError("DECKO_ENCRYPTION_KEY não está em base64 válido.") from exc
    if len(chave) != 32:
        raise ChaveAusenteError(
            f"DECKO_ENCRYPTION_KEY precisa ter 32 bytes; esta tem {len(chave)}. "
            'Gere uma com: python -c "import base64,os;'
            'print(base64.urlsafe_b64encode(os.urandom(32)).decode())"'
        )
    return chave


def _derivar(info: bytes) -> bytes:
    """Uma subchave para cada trabalho, a partir da chave mestra.

    Sem sal, de propósito: a chave mestra já é aleatória de 32 bytes, e sal fixo não
    acrescentaria nada; sal variável exigiria guardá-lo, virando uma segunda coisa a perder.
    """
    return HKDF(algorithm=SHA256(), length=32, salt=None, info=info).derive(_chave_mestra())


def gerar_chave() -> str:
    """Uma chave nova, pronta para pôr na variável de ambiente.

    Existe para que ninguém invente a própria: chave escolhida por pessoa é chave adivinhável.
    """
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


def cifrar(valor: str) -> str:
    """Cifra o documento. O mesmo documento dá texto diferente a cada chamada.

    Isso é desejado — e é também o motivo de existir o índice cego, porque texto que muda não
    serve para unicidade nem para busca.
    """
    aesgcm = AESGCM(_derivar(_INFO_CIFRA))
    nonce = os.urandom(NONCE_BYTES)
    selado = aesgcm.encrypt(nonce, valor.encode(), None)
    return f"{VERSAO}:{base64.urlsafe_b64encode(nonce + selado).decode()}"


def decifrar(texto: str) -> str:
    """Abre o documento cifrado.

    Texto sem o rótulo de versão é tratado como **texto puro**, e devolvido como veio: é o que
    permite ler linha gravada antes desta mudança sem quebrar. Produção tinha zero linhas
    assim em 23/12/2026, mas um banco de desenvolvimento qualquer pode ter.
    """
    if not texto.startswith(f"{VERSAO}:"):
        return texto
    bruto = texto[len(VERSAO) + 1 :]
    try:
        cru = base64.urlsafe_b64decode(bruto)
        aesgcm = AESGCM(_derivar(_INFO_CIFRA))
        return aesgcm.decrypt(cru[:NONCE_BYTES], cru[NONCE_BYTES:], None).decode()
    except (InvalidTag, ValueError, TypeError) as exc:
        raise DocumentoIlegivelError(
            "O documento guardado não abre com a chave atual. A chave mudou, ou o dado foi "
            "alterado fora do sistema."
        ) from exc


def indice_cego(valor: str) -> str:
    """O HMAC pelo qual se procura um documento sem poder lê-lo.

    Normaliza antes: ``123.456.789-09`` e ``12345678909`` precisam dar o mesmo índice, senão a
    unicidade não pega o mesmo CPF digitado de dois jeitos.

    O que isto **vaza, e é aceito** (ADR 0031, decisão 4): dá para saber que duas linhas têm o
    mesmo documento. Não dá para voltar do índice ao documento sem a chave.
    """
    limpo = strip_mask(valor)
    return hmac.new(_derivar(_INFO_INDICE), limpo.encode(), sha256).hexdigest()


class DocumentoCifrado(TypeDecorator[str]):
    """Coluna que guarda cifrado e entrega aberto, sem o código do módulo saber disso.

    ``Text`` e não ``String(14)``: texto cifrado leva nonce e selo de autenticidade, e não
    cabe no tamanho do documento. É espaço em disco, não lentidão — não há busca por conteúdo
    nesta coluna, para isso existe o índice cego.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return cifrar(value)

    def process_result_value(self, value: str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return decifrar(value)


class IndiceCego(TypeDecorator[str]):
    """Coluna do índice cego: recebe o documento, guarda o HMAC.

    Receber o documento e não o HMAC é de propósito: assim nenhum ponto de escrita precisa
    lembrar de chamar ``indice_cego`` — esquecer disso gravaria índice vazio, e índice vazio
    passa silenciosamente pela unicidade.
    """

    impl = String(64)
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return indice_cego(value)
