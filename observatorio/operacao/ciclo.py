"""Ciclo completo de uma execução agendada: atualizar → relatório de cobertura → site público estático.

Cada etapa grava seu resultado mesmo que a anterior tenha terminado com pendências: uma execução sem
acesso às fontes ainda publica o estado ("sem acesso desde …") em vez de falhar em silêncio.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..nucleo.banco import Banco
from . import atualizacao, cobertura


def executar(pasta_dados, inicio: date = atualizacao.INICIO_DO_HISTORICO, etapas=("atualizar", "cobertura", "publicar"),
             lotes_por_fonte: int = 1, contingencia=None, pasta_site=None, pasta_relatorio=None, **opcoes_de_atualizacao) -> dict:
    resumo: dict = {}
    if "atualizar" in etapas:
        resumo["atualizacao"] = atualizacao.atualizar(pasta_dados, inicio, lotes_por_fonte=lotes_por_fonte, contingencia=contingencia,
                                                      **opcoes_de_atualizacao)
        resumo["veredito"] = resumo["atualizacao"]["veredito"]
    banco = Banco(Path(pasta_dados) / "observatorio.sqlite3")
    try:
        relatorio = cobertura.relatorio(banco, inicio, opcoes_de_atualizacao.get("fim"))
        resumo["cobertura"] = {**relatorio["resumo"], "fontes": relatorio["fontes"], "historico_completo": False}
        if pasta_relatorio:
            destino = Path(pasta_relatorio)
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "cobertura.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
            (destino / "cobertura.md").write_text(cobertura.em_markdown(relatorio), encoding="utf-8")
        if "publicar" in etapas and pasta_site:
            from ..publicacao import site
            resumo["site"] = site.exportar(banco, pasta_site, relatorio)
    finally:
        banco.fechar()
    return resumo
