"""A máquina de estados da ordem de serviço, num lugar só.

Mora em arquivo próprio, e não dentro do modelo, porque é **a** regra do núcleo: as três
verticais a compartilham, e o teste que a cobre precisa poder quebrá-la sem tocar em banco.

O desenho dos estados e o motivo de cada um estão em
``docs/design/pragas-e-reservatorios.md``, seção 4.
"""

from enum import StrEnum


class EstadoOrdem(StrEnum):
    AGENDADA = "agendada"
    EM_EXECUCAO = "em_execucao"
    INTERROMPIDA = "interrompida"
    EXECUTADA = "executada"
    DOCUMENTO_EMITIDO = "documento_emitido"
    ENTREGUE = "entregue"
    CANCELADA = "cancelada"


class Momento(StrEnum):
    """Quando a evidência foi colhida.

    Antes e depois são o par que prova o serviço: o laudo diz que limpou, a foto é o que
    mostra. ``durante`` existe para o que só aparece no meio — o sedimento retirado, a
    praga encontrada — e não conta como evidência mínima.
    """

    ANTES = "antes"
    DURANTE = "durante"
    DEPOIS = "depois"


#: Para onde cada estado pode ir. O que não está aqui é recusado.
#:
#: ``executada`` está separada de ``documento_emitido`` de propósito: é o que torna
#: "não existe certificado de serviço não executado" uma regra estrutural, e não uma
#: validação que a interface possa pular.
TRANSICOES: dict[EstadoOrdem, frozenset[EstadoOrdem]] = {
    EstadoOrdem.AGENDADA: frozenset({EstadoOrdem.EM_EXECUCAO, EstadoOrdem.CANCELADA}),
    EstadoOrdem.EM_EXECUCAO: frozenset({EstadoOrdem.EXECUTADA, EstadoOrdem.INTERROMPIDA}),
    # Interrompida volta para execução quando a pessoa consegue retomar — o condomínio
    # abriu, a água voltou. O que ela nunca faz é virar documento direto.
    EstadoOrdem.INTERROMPIDA: frozenset({EstadoOrdem.EM_EXECUCAO, EstadoOrdem.CANCELADA}),
    EstadoOrdem.EXECUTADA: frozenset({EstadoOrdem.DOCUMENTO_EMITIDO}),
    EstadoOrdem.DOCUMENTO_EMITIDO: frozenset({EstadoOrdem.ENTREGUE}),
    EstadoOrdem.ENTREGUE: frozenset(),
    EstadoOrdem.CANCELADA: frozenset(),
}

#: Estados a partir dos quais a ordem ainda aceita evidência.
#:
#: Fora deles, não: evidência numa ordem ``agendada`` seria foto de serviço que não
#: começou, e numa ordem com documento emitido seria prova trocada depois do documento.
ACEITAM_EVIDENCIA: frozenset[EstadoOrdem] = frozenset(
    {EstadoOrdem.EM_EXECUCAO, EstadoOrdem.INTERROMPIDA}
)

#: O par que toda ordem precisa ter para poder ser dada por executada.
EVIDENCIA_MINIMA: frozenset[Momento] = frozenset({Momento.ANTES, Momento.DEPOIS})


class TransicaoInvalidaError(Exception):
    """Pediram um estado para o qual a ordem não pode ir de onde está."""

    def __init__(self, de: EstadoOrdem, para: EstadoOrdem) -> None:
        permitidos = ", ".join(sorted(destino.value for destino in TRANSICOES[de]))
        super().__init__(
            f"Uma ordem {de.value} não pode passar para {para.value}."
            + (f" De {de.value} dá para ir a: {permitidos}." if permitidos else "")
        )
        self.de = de
        self.para = para


def pode_ir(de: EstadoOrdem, para: EstadoOrdem) -> bool:
    return para in TRANSICOES[de]


def exigir_transicao(de: EstadoOrdem, para: EstadoOrdem) -> None:
    """Recusa a transição que o diagrama não prevê."""
    if not pode_ir(de, para):
        raise TransicaoInvalidaError(de, para)
