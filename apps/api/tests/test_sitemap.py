"""O mapa do site não pode mentir sobre quando cada página mudou.

Este teste existe porque isso já aconteceu: em 23/12/2026 quatro páginas estavam com
`lastmod` de um mês antes, e duas com data **à frente** da alteração real. Dizer ao buscador
que a página não mudou quando ela mudou é pedir para ele não voltar — e a data mantida de
memória sempre envelhece, porque ninguém lembra de mexer num XML ao editar HTML.

A conferência é contra o **git**, e não contra a data de modificação do arquivo: `git clone`
põe a data de hoje em tudo, então mtime não serve para nada numa esteira.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SITE = REPO_ROOT / "apps" / "site"
SITEMAP = SITE / "sitemap.xml"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


# O caminho servido não tem `.html`: a Vercel resolve `/termos` para `termos.html`.
def _arquivo_do_caminho(caminho: str) -> Path:
    nome = caminho.strip("/") or "index"
    return SITE / f"{nome}.html"


def _entradas() -> list[tuple[str, str]]:
    # O ruff avisa sobre XML de origem desconhecida. Este arquivo é escrito à mão neste
    # repositório e lido do disco, não recebido de ninguém: trazer `defusedxml` só para ler o
    # próprio mapa do site seria dependência nova sem ameaça para conter.
    raiz = ET.parse(SITEMAP).getroot()  # noqa: S314
    saida = []
    for url in raiz.findall("sm:url", NS):
        loc = url.findtext("sm:loc", default="", namespaces=NS)
        lastmod = url.findtext("sm:lastmod", default="", namespaces=NS)
        caminho = re.sub(r"^https://[^/]+", "", loc)
        saida.append((caminho, lastmod))
    return saida


def _ultimo_commit(arquivo: Path) -> date | None:
    """A data do último commit que tocou o arquivo, ou ``None`` se ele ainda não tem commit."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git não está no PATH; sem ele não há com o que comparar a data")
    # Argumentos fixos, numa lista, sem shell: não há entrada de ninguém aqui.
    bruto = subprocess.run(  # noqa: S603
        [git, "log", "-1", "--format=%ad", "--date=short", "--", str(arquivo)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return date.fromisoformat(bruto) if bruto else None


ENTRADAS = _entradas()


def test_o_mapa_nao_esta_vazio() -> None:
    """Trava contra o próprio teste: mapa vazio faria todos os casos abaixo passarem."""
    assert len(ENTRADAS) >= 8, f"o mapa tem só {len(ENTRADAS)} páginas"


@pytest.mark.parametrize(("caminho", "lastmod"), ENTRADAS)
def test_a_pagina_do_mapa_existe(caminho: str, lastmod: str) -> None:
    """Página anunciada que não existe vira 404 no relatório do Search Console."""
    assert _arquivo_do_caminho(caminho).is_file(), f"{caminho} não tem arquivo"


@pytest.mark.parametrize(("caminho", "lastmod"), ENTRADAS)
def test_toda_pagina_do_site_tem_data(caminho: str, lastmod: str) -> None:
    assert lastmod, f"{caminho} está sem lastmod"
    date.fromisoformat(lastmod)  # estoura se o formato não for AAAA-MM-DD


@pytest.mark.parametrize(("caminho", "lastmod"), ENTRADAS)
def test_a_data_do_mapa_nao_e_anterior_a_ultima_alteracao(caminho: str, lastmod: str) -> None:
    """A data não pode ficar para trás do que o git registrou.

    Este é o caso que pega o esquecimento de verdade: mexeu no HTML, esqueceu o XML.
    """
    arquivo = _arquivo_do_caminho(caminho)
    commit = _ultimo_commit(arquivo)
    if commit is None:
        pytest.skip(f"{caminho} ainda não tem commit; a data será conferida quando tiver")
    assert date.fromisoformat(lastmod) >= commit, (
        f"{caminho} mudou em {commit} e o mapa diz {lastmod}. "
        "Atualize o lastmod em apps/site/sitemap.xml."
    )


@pytest.mark.parametrize(("caminho", "lastmod"), ENTRADAS)
def test_a_data_do_mapa_nao_esta_no_futuro(caminho: str, lastmod: str) -> None:
    """Data adiantada é tão ruim quanto atrasada, e é erro de digitação fácil de cometer."""
    assert date.fromisoformat(lastmod) <= date.today(), (
        f"{caminho} diz {lastmod}, que ainda não chegou."
    )


def test_toda_pagina_do_site_esta_no_mapa() -> None:
    """O contrário também: página nova que ninguém pôs no mapa não é encontrada.

    Quem quiser deixar uma página de fora de propósito precisa dizer aqui, com o motivo.
    """
    fora_de_proposito: dict[str, str] = {}
    no_mapa = {_arquivo_do_caminho(c).name for c, _ in ENTRADAS}
    for arquivo in sorted(SITE.glob("*.html")):
        if arquivo.name in fora_de_proposito or arquivo.name in no_mapa:
            continue
        pytest.fail(
            f"{arquivo.name} não está em apps/site/sitemap.xml. "
            "Acrescente a página ao mapa, ou declare o motivo de ela ficar fora."
        )
