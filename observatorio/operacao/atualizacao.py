"""Rotina de atualização para rodar SEM pessoa presente (agendador de um servidor).

    python -m observatorio.operacao atualizar --dados /caminho/privado [--inicio 2025-01-01] [--lotes 3]

Em cada execução, por fonte: lê as listagens mensais que faltam (histórico desde 01/01/2025 e os dois
meses mais recentes), executa o piloto se a fonte ainda não foi validada, ou até `--lotes` lotes
históricos se já foi; depois lê os PDFs novos e classifica. Tudo é retomável: executar de novo continua
de onde parou, e uma recusa da fonte suspende a coleta em vez de insistir.

O resumo devolvido (e gravado na tabela `execucao`) não contém dados pessoais. Os registros
classificados nascem PENDENTES; esta rotina nunca confere nada.

SITUAÇÃO: testada somente contra um servidor simulado. Nunca foi executada contra as fontes reais,
porque nenhum ambiente disponível até aqui consegue conectar-se a elas.
"""
from __future__ import annotations

import time
from datetime import date
from pathlib import Path

from ..coleta import coletor, lotes
from ..coleta.fontes import FONTES
from ..gerencias.gediv import processo
from ..leitura import leitor
from ..nucleo import rede
from ..nucleo.acervo import Acervo
from ..nucleo.banco import Banco

INICIO_DO_HISTORICO = date(2025, 1, 1)


def atualizar(pasta_dados: str | Path, inicio: date = INICIO_DO_HISTORICO, fim: date | None = None, fontes=None,
              politica: rede.Politica | None = None, lotes_por_fonte: int = 1, pausa_entre_lotes: float = 120.0,
              ler_e_classificar: bool = True, dormir=time.sleep) -> dict:
    fim = fim or date.today()
    fontes = fontes if fontes is not None else [FONTES[s]() for s in sorted(FONTES)]
    pasta = Path(pasta_dados)
    banco, acervo = Banco(pasta / "observatorio.sqlite3"), Acervo(pasta / "acervo")
    resumo: dict = {"inicio_do_historico": inicio.isoformat(), "ate": fim.isoformat(), "fontes": {}}
    execucao = banco.iniciar_execucao(f"atualizar {inicio} {fim}")
    try:
        for fonte in fontes:
            p = coletor.politica_da(fonte, politica)
            varreduras = coletor.descobrir(fonte, banco, p, inicio, fim)
            lidas = [v for v in varreduras if "erro" not in v and "pulado" not in v]
            erros = [v for v in varreduras if "erro" in v]
            parte = {"meses_lidos_agora": len(lidas), "meses_ja_lidos": sum("pulado" in v for v in varreduras),
                     "meses_com_erro": len(erros), "primeiro_erro": erros[0]["erro"][:160] if erros else None,
                     "publicacoes_novas": sum(v.get("novas", 0) for v in lidas), "lotes": []}
            resumo["fontes"][fonte.sigla] = parte
            if erros and not lidas and not banco.publicacoes(fonte.sigla):
                parte["situacao"] = "SEM_ACESSO"          # nenhuma listagem lida, nada a baixar
                continue
            if not banco.piloto_aprovado(fonte.sigla) or lotes.situacao_das_fontes(banco, [fonte.sigla])[fonte.sigla]["situacao"] == "SUSPENSA":
                execucoes = [lotes.executar_lote(fonte, banco, acervo, lotes.PILOTO, politica=politica, dormir=dormir)]
            else:
                execucoes = lotes.executar_sequencia(fonte, banco, acervo, lotes_por_fonte, pausa_entre_lotes, dormir=dormir,
                                                     politica=politica)
            parte["lotes"] = [{k: e.get(k) for k in ("executado", "motivo", "tipo", "estado", "aprovado", "tentados", "resultados", "mes")}
                              for e in execucoes]
            parte["situacao"] = lotes.situacao_das_fontes(banco, [fonte.sigla])[fonte.sigla]["situacao"]
        if ler_e_classificar:
            resumo["leitura"] = leitor.processar(banco, acervo)
            resumo["classificacao"] = processo.classificar_pendentes(banco)
        situacoes = {p.get("situacao") for p in resumo["fontes"].values()}
        if situacoes <= {"SEM_ACESSO", "INACESSIVEL", None}:
            resumo["veredito"] = "SEM_ACESSO_AS_FONTES"
        elif "VALIDADA" in situacoes and not any(p["meses_com_erro"] for p in resumo["fontes"].values()):
            resumo["veredito"] = "ATUALIZADO"
        else:
            resumo["veredito"] = "PARCIAL"
        resumo["decisoes_por_validacao"] = {l[0]: l[1] for l in banco.con.execute("SELECT validacao, COUNT(*) FROM decisao GROUP BY validacao")}
        return resumo
    finally:
        banco.concluir_execucao(execucao, resumo)
        banco.fechar()
