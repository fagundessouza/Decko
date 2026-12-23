"""O que a API entrega a quem ainda não se identificou.

Em produção, a página ``/docs`` já era fechada. Só que ela é apenas um leitor: o
conteúdo mora em ``/openapi.json``, que continuava aberto e entregava o mapa inteiro
— toda rota e todo campo de todo esquema. Fechar metade não fecha.

Estes testes existem para que a outra metade não volte a abrir sozinha numa
atualização do FastAPI ou num ajuste distraído de ``create_app``.
"""

from __future__ import annotations

import importlib

import pytest


def _app_com_ambiente(monkeypatch: pytest.MonkeyPatch, ambiente: str):
    """Monta a aplicação como ela nasce naquele ambiente.

    ``get_settings`` tem ``lru_cache``, e ``create_app`` lê as opções no momento em
    que o módulo é importado. Por isso o ambiente é posto no lugar **antes** de
    recarregar, e não depois.
    """
    monkeypatch.setenv("DECKO_ENV", ambiente)
    from decko import config

    config.get_settings.cache_clear()
    main = importlib.reload(importlib.import_module("decko.main"))
    try:
        return main.create_app()
    finally:
        config.get_settings.cache_clear()


def test_em_producao_o_mapa_da_api_nao_e_servido(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _app_com_ambiente(monkeypatch, "production")
    assert app.openapi_url is None, "openapi.json continua aberto em produção"
    assert app.docs_url is None
    assert app.redoc_url is None

    caminhos = {getattr(r, "path", None) for r in app.routes}
    assert "/openapi.json" not in caminhos
    assert "/docs" not in caminhos


def test_fora_de_producao_o_mapa_continua_servido(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fechar em desenvolvimento seria cegar quem está construindo, sem ganho nenhum."""
    app = _app_com_ambiente(monkeypatch, "development")
    assert app.openapi_url == "/openapi.json"
    assert app.docs_url == "/docs"
