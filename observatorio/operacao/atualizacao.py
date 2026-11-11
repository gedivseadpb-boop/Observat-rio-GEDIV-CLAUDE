"""Rotina de atualização para rodar SEM pessoa presente (agendador na nuvem ou em servidor).

    python -m observatorio.operacao atualizar --dados PASTA [--inicio 2025-01-01] [--lotes 3] [--contingencia]

Em cada execução, por fonte: lê as listagens mensais que faltam (histórico desde 01/01/2025 e os dois
meses mais recentes), executa o piloto se a fonte ainda não foi validada, ou até `--lotes` lotes
históricos se já foi; depois lê os PDFs novos (OCR quando necessário) e classifica.

- Retomável: executar de novo continua de onde parou; nada é baixado ou registrado em duplicidade.
- Educada: após 3 listagens seguidas sem conexão, a fonte é dada como SEM_ACESSO nesta execução e a
  varredura para; 403, 429 ou página de verificação suspendem a fonte.
- Com `--contingencia`, se NENHUMA fonte oficial aceitar conexão, tenta as cópias do arquivo público da
  internet (fonte "wayback"), sempre registradas como não oficiais.
- O resumo (gravado na tabela `execucao`) não contém dados pessoais. Nada é conferido automaticamente.
"""
from __future__ import annotations

import time
from datetime import date
from pathlib import Path

from ..coleta import coletor, lotes
from ..coleta.fontes import FONTE_DE_CONTINGENCIA, FONTES, FONTES_OFICIAIS
from ..gerencias.gediv import processo
from ..leitura import leitor
from ..nucleo import rede
from ..nucleo.acervo import Acervo
from ..nucleo.banco import Banco

INICIO_DO_HISTORICO = date(2025, 1, 1)
FALHAS_SEGUIDAS_PARA_DESISTIR = 3
_SEM_CONEXAO = ("TEMPO_ESGOTADO", "CONEXAO")


def _descobrir(fonte, banco: Banco, politica: rede.Politica, inicio: date, fim: date) -> dict:
    """Como coletor.descobrir, mas desiste da fonte após falhas seguidas de CONEXÃO (não insiste em quem não responde)."""
    lidos = {(v["ano"], v["mes"]) for v in banco.varreduras() if v["fonte"] == fonte.sigla and v["erro"] is None}
    periodo = list(coletor.meses(inicio, fim))
    parte = {"meses_no_periodo": len(periodo), "meses_lidos_agora": 0, "meses_ja_lidos": 0, "meses_com_erro": 0,
             "meses_nao_tentados": 0, "primeiro_erro": None, "publicacoes_novas": 0, "varredura_interrompida": False}
    seguidas = 0
    # Do mais recente para o mais antigo: a edição de hoje vem antes do histórico.
    for indice, (ano, mes) in enumerate(reversed(periodo)):
        if (ano, mes) in lidos and (ano, mes) not in periodo[-2:]:
            parte["meses_ja_lidos"] += 1
            continue
        if seguidas >= FALHAS_SEGUIDAS_PARA_DESISTIR:
            parte["meses_nao_tentados"] += 1
            parte["varredura_interrompida"] = True
            continue
        try:
            resultado = coletor.descobrir_mes(fonte, banco, politica, ano, mes, inicio, fim)
        except ValueError as e:                    # resposta que não pôde ser interpretada
            banco.registrar_varredura(fonte.sigla, ano, mes, None, f"RESPOSTA_INVALIDA: {e}"[:200])
            resultado = {"erro": f"RESPOSTA_INVALIDA: {e}"}
        if "erro" in resultado:
            parte["meses_com_erro"] += 1
            parte["primeiro_erro"] = parte["primeiro_erro"] or resultado["erro"][:160]
            seguidas = seguidas + 1 if resultado["erro"].startswith(_SEM_CONEXAO) else 0
        else:
            seguidas = 0
            parte["meses_lidos_agora"] += 1
            parte["publicacoes_novas"] += resultado.get("novas", 0)
    return parte


def _tratar_fonte(fonte, banco: Banco, acervo: Acervo, politica, inicio, fim, lotes_por_fonte, pausa_entre_lotes, dormir) -> dict:
    parte = _descobrir(fonte, banco, coletor.politica_da(fonte, politica), inicio, fim)
    parte["lotes"] = []
    if not parte["meses_lidos_agora"] and not parte["meses_ja_lidos"] and not banco.publicacoes(fonte.sigla):
        parte["situacao"] = "SEM_ACESSO"              # nenhuma listagem lida, nada a baixar
        return parte
    situacao = lotes.situacao_das_fontes(banco, [fonte.sigla])[fonte.sigla]["situacao"]
    if not banco.piloto_aprovado(fonte.sigla) or situacao == "SUSPENSA":
        execucoes = [lotes.executar_lote(fonte, banco, acervo, lotes.PILOTO, politica=politica, dormir=dormir)]
    else:
        execucoes = lotes.executar_sequencia(fonte, banco, acervo, lotes_por_fonte, pausa_entre_lotes, dormir=dormir, politica=politica)
    parte["lotes"] = [{k: e.get(k) for k in ("executado", "motivo", "tipo", "estado", "aprovado", "tentados", "resultados", "mes")}
                      for e in execucoes]
    parte["situacao"] = lotes.situacao_das_fontes(banco, [fonte.sigla])[fonte.sigla]["situacao"]
    return parte


def atualizar(pasta_dados: str | Path, inicio: date = INICIO_DO_HISTORICO, fim: date | None = None, fontes=None,
              politica: rede.Politica | None = None, lotes_por_fonte: int = 1, pausa_entre_lotes: float = 120.0,
              ler_e_classificar: bool = True, contingencia=None, dormir=time.sleep) -> dict:
    """`contingencia`: None/False = só fontes oficiais; True = usa a fonte de contingência padrão; ou um objeto fonte."""
    fim = fim or date.today()
    fontes = fontes if fontes is not None else [FONTES[s]() for s in FONTES_OFICIAIS]
    pasta = Path(pasta_dados)
    banco, acervo = Banco(pasta / "observatorio.sqlite3"), Acervo(pasta / "acervo")
    resumo: dict = {"inicio_do_historico": inicio.isoformat(), "ate": fim.isoformat(), "fontes": {}, "contingencia_usada": False}
    execucao = banco.iniciar_execucao(f"atualizar {inicio} {fim}")
    try:
        for fonte in fontes:
            resumo["fontes"][fonte.sigla] = _tratar_fonte(fonte, banco, acervo, politica, inicio, fim, lotes_por_fonte, pausa_entre_lotes, dormir)
        oficiais_sem_acesso = all(p["situacao"] in ("SEM_ACESSO", "INACESSIVEL") for p in resumo["fontes"].values())
        if contingencia and oficiais_sem_acesso:
            reserva = FONTE_DE_CONTINGENCIA() if contingencia is True else contingencia
            resumo["fontes"][reserva.sigla] = _tratar_fonte(reserva, banco, acervo, politica, inicio, fim, lotes_por_fonte, pausa_entre_lotes, dormir)
            resumo["contingencia_usada"] = True
        if ler_e_classificar:
            resumo["leitura"] = leitor.processar(banco, acervo)
            resumo["classificacao"] = processo.classificar_pendentes(banco)
        oficiais = {s: p["situacao"] for s, p in resumo["fontes"].items() if s != "wayback"}
        if all(v in ("SEM_ACESSO", "INACESSIVEL") for v in oficiais.values()):
            reserva = resumo["fontes"].get("wayback", {}).get("situacao")
            resumo["veredito"] = "SOMENTE_COPIAS_ARQUIVADAS" if reserva == "VALIDADA" else "SEM_ACESSO_AS_FONTES"
        elif "VALIDADA" in oficiais.values() and not any(p["meses_com_erro"] for s, p in resumo["fontes"].items() if oficiais.get(s) == "VALIDADA"):
            resumo["veredito"] = "ATUALIZADO"
        else:
            resumo["veredito"] = "PARCIAL"
        resumo["decisoes_por_validacao"] = {l[0]: l[1] for l in banco.con.execute("SELECT validacao, COUNT(*) FROM decisao GROUP BY validacao")}
        return resumo
    finally:
        banco.concluir_execucao(execucao, resumo)
        banco.fechar()
