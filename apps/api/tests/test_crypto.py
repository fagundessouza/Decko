"""A cifra do documento, o índice cego e a máscara.

Decisões: ``docs/adr/0031-documento-de-pessoa-criptografado.md``.

O que cada caso protege, e por que cada um é uma propriedade e não um detalhe:

- **A cifra não é determinística.** Se fosse, o mesmo CPF daria sempre o mesmo texto, e quem
  tem o banco poderia pré-calcular todos os CPF válidos — o conjunto é finito e pequeno.
- **O índice é estável e não reversível.** É ele que sustenta a unicidade e a busca; se mudasse
  a cada cálculo, o mesmo CPF entraria duas vezes.
- **Adulterar o texto cifrado é recusado.** AES-GCM é autenticado: mexer no dado não produz um
  CPF diferente, produz erro. Um CPF diferente seria muito pior.
- **Chave trocada não abre.** É a propriedade pela qual se está pagando, e a razão de perder a
  chave ser perder o dado.
- **Sem chave não grava.** Gravar em texto puro achando que está protegido é o pior resultado
  possível.
"""

from __future__ import annotations

import base64
import warnings

import pytest

from decko import config
from decko.crypto import (
    ChaveAusenteError,
    DocumentoIlegivelError,
    cifrar,
    decifrar,
    gerar_chave,
    indice_cego,
)
from decko.documents import mask_cpf_cnpj

CPF = "52998224725"
CNPJ = "12345678000195"


@pytest.fixture
def chave(monkeypatch: pytest.MonkeyPatch) -> str:
    """Uma chave só para este teste, e o cache limpo nas duas pontas.

    ``get_settings`` tem ``lru_cache``: sem limpar, a chave de um teste vazaria para o
    seguinte e o resultado dependeria da ordem em que eles rodam.
    """
    nova = gerar_chave()
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", nova)
    config.get_settings.cache_clear()
    yield nova
    config.get_settings.cache_clear()


def test_a_cifra_nao_e_deterministica(chave: str) -> None:
    assert cifrar(CPF) != cifrar(CPF)


def test_o_que_foi_cifrado_volta_igual(chave: str) -> None:
    assert decifrar(cifrar(CPF)) == CPF


def test_o_texto_cifrado_nao_contem_o_documento(chave: str) -> None:
    assert CPF not in cifrar(CPF)


def test_o_indice_e_o_mesmo_com_mascara_e_sem(chave: str) -> None:
    """``529.982.247-25`` e ``52998224725`` são o mesmo CPF.

    Se dessem índices diferentes, a unicidade não pegaria o mesmo documento digitado de dois
    jeitos — e o balcão digita dos dois.
    """
    assert indice_cego("529.982.247-25") == indice_cego(CPF)


def test_o_indice_nao_revela_o_documento(chave: str) -> None:
    assert CPF not in indice_cego(CPF)


def test_documentos_diferentes_dao_indices_diferentes(chave: str) -> None:
    assert indice_cego(CPF) != indice_cego(CNPJ)


def test_o_indice_muda_com_a_chave(chave: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """O índice depende da chave, e é isso que impede ataque por dicionário.

    Fosse um resumo sem chave, quem tem o banco calcularia o resumo dos 10 bilhões de CPF
    possíveis e casaria todos — é o motivo de ser HMAC e não SHA-256 puro.
    """
    antes = indice_cego(CPF)
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", gerar_chave())
    config.get_settings.cache_clear()
    assert indice_cego(CPF) != antes


def test_adulterar_o_texto_cifrado_e_recusado(chave: str) -> None:
    cifrado = cifrar(CPF)
    corpo = cifrado.removeprefix("v1:")
    cru = bytearray(base64.urlsafe_b64decode(corpo))
    cru[-1] ^= 0x01
    adulterado = "v1:" + base64.urlsafe_b64encode(bytes(cru)).decode()
    with pytest.raises(DocumentoIlegivelError):
        decifrar(adulterado)


def test_chave_trocada_nao_abre(chave: str, monkeypatch: pytest.MonkeyPatch) -> None:
    cifrado = cifrar(CPF)
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", gerar_chave())
    config.get_settings.cache_clear()
    with pytest.raises(DocumentoIlegivelError):
        decifrar(cifrado)


def test_sem_chave_nao_cifra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", "")
    config.get_settings.cache_clear()
    try:
        with pytest.raises(ChaveAusenteError):
            cifrar(CPF)
    finally:
        config.get_settings.cache_clear()


def test_chave_de_tamanho_errado_e_recusada(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chave curta é recusada na hora, não aceita e usada fraca."""
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"curta").decode())
    config.get_settings.cache_clear()
    try:
        with pytest.raises(ChaveAusenteError, match="32 bytes"):
            cifrar(CPF)
    finally:
        config.get_settings.cache_clear()


def test_chave_no_alfabeto_padrao_do_base64_serve(monkeypatch: pytest.MonkeyPatch) -> None:
    """``openssl rand -base64``, que os instaladores usam, produz ``+`` e ``/``.

    O que este caso guarda é uma bomba-relógio: ``urlsafe_b64decode`` aceita esses caracteres
    hoje, mas o Python 3.15 já avisa que vai passar a **descartá-los**. No dia dessa mudança a
    mesma variável de ambiente derivaria uma chave diferente, em silêncio, e todo documento
    gravado viraria ilegível — longe da causa, meses depois.

    **Este caso tem dentes desde que a esteira subiu para o 3.15.** Antes disso não tinha, e o
    teste de mutação provou: com a esteira no 3.13, devolver o defeito não fazia este caso
    falhar, porque decodificar com o alfabeto errado funcionava e nem avisava. Era o achado
    2.13 da auditoria de 23/12/2026 — esteira e servidor em versões diferentes. Com as duas no
    3.15, devolver o defeito faz este caso falhar.
    """
    cru = b"\xfb\xff\xfe" + b"k" * 29  # força ``+`` e ``/`` no base64 padrão
    padrao = base64.b64encode(cru).decode()
    assert "+" in padrao or "/" in padrao, "este caso precisa de uma chave com + ou /"

    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", padrao)
    config.get_settings.cache_clear()
    try:
        # Todo aviso vira erro aqui dentro, e é isto que faz o caso ter dentes: decodificar
        # com o alfabeto errado **funciona hoje** e só emite ``FutureWarning``. Sem transformar
        # o aviso em erro, este teste passaria com o defeito de volta no lugar — foi o que o
        # teste de mutação mostrou.
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            assert decifrar(cifrar(CPF)) == CPF
    finally:
        config.get_settings.cache_clear()


def test_os_dois_alfabetos_dao_a_mesma_chave(monkeypatch: pytest.MonkeyPatch) -> None:
    """O mesmo segredo escrito nos dois alfabetos abre o dado um do outro.

    É o que garante que trocar a forma de escrever a variável não perde dado nenhum.
    """
    cru = b"\xfb\xff\xfe" + b"k" * 29
    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", base64.b64encode(cru).decode())
    config.get_settings.cache_clear()
    cifrado = cifrar(CPF)

    monkeypatch.setenv("DECKO_ENCRYPTION_KEY", base64.urlsafe_b64encode(cru).decode())
    config.get_settings.cache_clear()
    try:
        assert decifrar(cifrado) == CPF
    finally:
        config.get_settings.cache_clear()


def test_texto_puro_antigo_continua_legivel(chave: str) -> None:
    """Linha gravada antes desta mudança não tem o rótulo, e é devolvida como está.

    Produção tinha zero linhas assim, mas um banco de desenvolvimento qualquer pode ter — e
    estourar na leitura delas tornaria o sistema inutilizável em vez de migrável.
    """
    assert decifrar(CPF) == CPF


# ---------------------------------------------------------------- a máscara


def test_a_mascara_esconde_o_cpf() -> None:
    assert mask_cpf_cnpj(CPF) == "***.982.247-**"


def test_a_mascara_aceita_documento_ja_formatado() -> None:
    assert mask_cpf_cnpj("529.982.247-25") == "***.982.247-**"


def test_o_cnpj_sai_inteiro() -> None:
    """CNPJ é registro de empresa: público na Receita e impresso em toda nota.

    Esconder não protege ninguém e atrapalha quem confere nota contra o sistema.
    """
    assert mask_cpf_cnpj(CNPJ) == "12.345.678/0001-95"


def test_documento_fora_do_padrao_e_escondido_inteiro() -> None:
    """Não dá para saber o que é, e deixar passar o que não se entendeu é a falha errada."""
    assert mask_cpf_cnpj("123") == "***"


def test_vazio_continua_vazio() -> None:
    assert mask_cpf_cnpj(None) is None
    assert mask_cpf_cnpj("") == ""
