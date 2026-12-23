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


# ---------------------------------------------------------------- toda a superfície


# As rotas que **podem** responder sem credencial, e o motivo de cada uma. Qualquer outra
# rota sem autenticação quebra o teste abaixo, e é para quebrar mesmo: acrescentar porta
# aberta na internet tem de ser um ato deliberado, que passa por editar esta lista.
#
# Esta lista existe porque a auditoria de 22/12/2026 fez esta conferência **à mão** — chamou
# 39 rotas sem credencial e contou quantas recusaram. Conferência à mão só vale no dia em que
# é feita; esta roda em toda alteração.
ROTAS_PUBLICAS = {
    # Entrar não pode exigir estar dentro. As três são a porta de autenticação, e o que
    # protege cada uma é outra coisa, não credencial de sessão: `login` tem trava de
    # tentativa no nginx (10/min por IP) e hash de senha de tempo constante; `refresh` e
    # `logout` exigem um token de renovação válido, conferido no corpo, e token revogado que
    # reaparece vira registro na trilha de auditoria.
    ("POST", "/api/v1/core/auth/login"),
    ("POST", "/api/v1/core/auth/refresh"),
    ("POST", "/api/v1/core/auth/logout"),
    # Sonda de disponibilidade. Não diz nada de ninguém, e precisa responder justamente
    # quando o banco está fora — exigir login aqui seria não ter sonda.
    ("GET", "/health"),
    # O começo da conversa com quem ainda não é cliente: quem preenche o formulário do site
    # não tem conta. Protegida por campo-armadilha e teto por IP, não por credencial.
    # Ver docs/adr/0021-lead-fora-do-rls.md.
    ("POST", "/api/v1/core/leads"),
    # Webhook do Asaas: quem bate aqui é o provedor, sem sessão e sem empresa. Autenticado
    # por token estático no cabeçalho e incapaz de criar ou alterar valor.
    # Ver docs/adr/0030-recebimento-da-assinatura-pela-plataforma.md, decisão 5.
    ("POST", "/api/v1/assinaturas/webhook/asaas"),
}

# O mapa da API, que em produção nem existe, e a raiz. Nenhum dos dois é rota de dados.
_NAO_SAO_DADOS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc", "/"}


def _rotas_da_app(app: object) -> list[tuple[str, str, object]]:
    """Toda rota montada, com o caminho completo e as dependências que valem nela.

    O FastAPI desta versão **não** deixa as rotas de um router incluído soltas em
    ``app.routes``: elas ficam dentro de um ``_IncludedRouter``, cujo ``path`` é ``None``.
    Percorrer só ``app.routes`` olhando ``path`` enxerga quatro rotas e deixa passar as mais
    de cem dos módulos — o primeiro rascunho deste teste fazia isso e passava vazio, que é o
    pior defeito que um teste de segurança pode ter.
    """
    from fastapi.routing import APIRoute

    achadas: list[tuple[str, str, object]] = []

    def caminhar(rotas: object, prefixo: str, herdadas: tuple[object, ...]) -> None:
        for rota in rotas:  # type: ignore[attr-defined]
            if isinstance(rota, APIRoute):
                for metodo in sorted(set(rota.methods or ()) - {"HEAD", "OPTIONS"}):
                    achadas.append((metodo, prefixo + rota.path, (rota, herdadas)))
                continue
            incluido = getattr(rota, "original_router", None)
            if incluido is not None:
                contexto = getattr(rota, "include_context", None)
                caminhar(
                    incluido.routes,
                    prefixo + (getattr(contexto, "prefix", "") or ""),
                    herdadas + tuple(getattr(contexto, "dependencies", ()) or ()),
                )

    caminhar(app.routes, "", ())  # type: ignore[attr-defined]
    return achadas


def _exige_credencial(rota: object, herdadas: tuple[object, ...]) -> bool:
    """Confere na árvore de dependências, sem chamar nada.

    Conferir estaticamente, e não batendo na rota, é de propósito: bater exigiria inventar
    valor para cada parâmetro de caminho e mandar POST em rota que grava. A árvore diz a
    mesma coisa e cobre **todos** os métodos, não só os GET sem parâmetro.
    """
    from decko_modules.core.deps import get_principal, require_platform_admin

    guardas = {get_principal, require_platform_admin}
    pilha = list(getattr(getattr(rota, "dependant", None), "dependencies", []))
    pilha.extend(herdadas)
    while pilha:
        dependencia = pilha.pop()
        alvo = getattr(dependencia, "call", None) or getattr(dependencia, "dependency", None)
        if alvo in guardas:
            return True
        # `require(...)` e o guard de ativação devolvem funções fechadas sobre
        # `get_principal`: a dependência deles aparece um nível abaixo.
        pilha.extend(getattr(dependencia, "dependencies", []))
        sub = getattr(alvo, "__wrapped__", None)
        if sub in guardas:
            return True
    return False


@pytest.mark.asyncio
async def test_toda_rota_exige_credencial_menos_as_declaradas() -> None:
    """Nenhuma rota fica aberta por esquecimento.

    O risco concreto que isto cobre: ``load_into`` monta um ``webhook_router`` **sem** o
    guard de ativação, porque webhook chega sem empresa. Essa exceção é estreita, mas é uma
    exceção — e um módulo que exponha ``webhook_router`` por engano abriria rota na internet
    sem ninguém perceber. Aqui alguém percebe.
    """
    from decko.main import create_app

    todas = _rotas_da_app(create_app())

    # Trava contra teste vazio: se a travessia parar de achar as rotas dos módulos — porque
    # o FastAPI mudou a forma de guardar router incluído, por exemplo — o teste tem de
    # quebrar aqui, barulhento, e não passar em silêncio achando que está tudo fechado.
    assert len(todas) > 80, f"a travessia achou só {len(todas)} rotas; o teste passaria vazio"
    assert any("/webhook/asaas" in caminho for _m, caminho, _d in todas)

    abertas = [
        (metodo, caminho)
        for metodo, caminho, (rota, herdadas) in todas
        if caminho not in _NAO_SAO_DADOS
        and (metodo, caminho) not in ROTAS_PUBLICAS
        and not _exige_credencial(rota, herdadas)
    ]

    assert not abertas, (
        "estas rotas respondem sem credencial e não estão declaradas em ROTAS_PUBLICAS: "
        f"{sorted(abertas)}"
    )
