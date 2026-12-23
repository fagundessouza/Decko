"""O que entra e o que sai pela borda HTTP.

A chave de idempotência é **obrigatória** em tudo que o campo envia. Não tem valor
padrão e não é gerada no servidor: se o servidor a gerasse, cada reenvio traria uma chave
nova e a proteção não existiria. Ela nasce no aparelho, junto com a visita.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from decko_modules.servicos.estados import EstadoOrdem, Momento

CHAVE = Field(min_length=8, max_length=64, description="Gerada no aparelho, na criação.")


class LocalIn(BaseModel):
    cliente_id: uuid.UUID
    nome: str = Field(min_length=1, max_length=200)
    cep: str | None = Field(default=None, max_length=8)
    logradouro: str | None = Field(default=None, max_length=200)
    numero: str | None = Field(default=None, max_length=20)
    complemento: str | None = Field(default=None, max_length=100)
    bairro: str | None = Field(default=None, max_length=100)
    cidade: str | None = Field(default=None, max_length=100)
    uf: str | None = Field(default=None, max_length=2)
    responsavel_no_local: str | None = Field(default=None, max_length=200)
    telefone_no_local: str | None = Field(default=None, max_length=20)
    instrucao_de_acesso: str | None = None


class LocalOut(LocalIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class OrdemIn(BaseModel):
    local_id: uuid.UUID
    # Texto, e não enum: o núcleo não conhece as verticais (ADR 0033, decisão 4).
    tipo: str = Field(min_length=1, max_length=60)
    agendada_para: datetime
    executor_id: uuid.UUID | None = None
    observacao: str | None = None


class OrdemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    local_id: uuid.UUID
    tipo: str
    estado: EstadoOrdem
    agendada_para: datetime
    executor_id: uuid.UUID | None
    observacao: str | None
    motivo_interrupcao: str | None
    motivo_cancelamento: str | None


class ChegadaIn(BaseModel):
    chave_de_idempotencia: str = CHAVE
    chegada_em: datetime | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class ExecucaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ordem_id: uuid.UUID
    chave_de_idempotencia: str
    chegada_em: datetime
    inicio_em: datetime | None
    fim_em: datetime | None
    executado_por_id: uuid.UUID | None
    executado_por_nome: str | None


class EvidenciaIn(BaseModel):
    chave_de_idempotencia: str = CHAVE
    momento: Momento
    arquivo: str = Field(min_length=1, max_length=500)
    # Quando o aparelho tirou a foto. Em visita offline é horas antes de chegar aqui, e
    # é este o horário que vale para o documento.
    capturada_em: datetime | None = None
    legenda: str | None = None
    tamanho_bytes: int | None = Field(default=None, ge=0)


class EvidenciaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ordem_id: uuid.UUID
    momento: Momento
    capturada_em: datetime
    arquivo: str
    legenda: str | None
    tamanho_bytes: int | None


class MotivoIn(BaseModel):
    motivo: str = Field(min_length=1)
