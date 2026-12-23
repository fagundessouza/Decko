"""Serviços: o núcleo da ordem de serviço.

O que é comum aos três ofícios que o Decko atende fora do escritório. A vertical traz o
que só ela tem — praga-alvo, reservatório, aeronave — e chama o serviço daqui para o
resto.

Decisão e motivo: ``docs/adr/0033-nucleo-de-ordem-de-servico.md``.
"""

from decko_modules.servicos import models as models
from decko_modules.servicos.router import router as router

__all__ = ["models", "router"]
