"""Relatório de cobertura e lacunas do histórico (desde 01/01/2025), sem dados pessoais.

Nunca declara o histórico completo: descreve, mês a mês e fonte a fonte, o que foi listado, baixado,
lido e classificado, e o que falta. Um mês cuja listagem não pôde ser lida é LACUNA, não "sem publicação".
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from ..coleta import coletor, inventario, lotes
from ..coleta.fontes import FONTES_OFICIAIS
from ..nucleo.banco import Banco
from .atualizacao import INICIO_DO_HISTORICO


def relatorio(banco: Banco, inicio: date = INICIO_DO_HISTORICO, fim: date | None = None) -> dict:
    fim = fim or date.today()
    fontes = list(FONTES_OFICIAIS) + (["wayback"] if banco.publicacoes("wayback") or any(v["fonte"] == "wayback" for v in banco.varreduras()) else [])
    varreduras = {(v["fonte"], v["ano"], v["mes"]): v for v in banco.varreduras()}
    lidos = {l["sha256"]: l["situacao"] for l in banco.leituras()}
    classificados = {l[0] for l in banco.con.execute("SELECT sha256 FROM classificacao")}
    meses = []
    for ano, mes in coletor.meses(inicio, fim):
        chave = f"{ano}-{mes:02d}"
        pubs = [p for p in banco.publicacoes() if (p["data_publicacao"] or "").startswith(chave)]
        arquivos = {p["sha256"] for p in pubs if p["sha256"]}
        por_fonte = {}
        for sigla in fontes:
            v = varreduras.get((sigla, ano, mes))
            da_fonte = [p for p in pubs if p["fonte"] == sigla]
            por_fonte[sigla] = {
                "listagem": "NAO_TENTADA" if v is None else ("LIDA" if v["erro"] is None else "ERRO"),
                "erro": (v["erro"] or "")[:120] or None if v is not None else None,
                "publicacoes_listadas": len(da_fonte), "baixadas": sum(p["estado"] == "BAIXADA" for p in da_fonte),
                "com_falha": sum(p["estado"] in ("FALHA_DOWNLOAD", "INVALIDA") for p in da_fonte)}
        oficial_lida = any(por_fonte[s]["listagem"] == "LIDA" for s in FONTES_OFICIAIS)
        pendentes = sum(p["estado"] != "BAIXADA" for p in pubs)
        if not oficial_lida and not arquivos:
            situacao = "LACUNA_SEM_ACESSO" if any(por_fonte[s]["listagem"] == "ERRO" for s in fontes) else "NAO_INICIADO"
        elif pendentes or any(lidos.get(a) in (None, "ERRO") for a in arquivos) or not oficial_lida:
            situacao = "PARCIAL"
        else:
            situacao = "COLETADO_SEM_LACUNA_CONHECIDA"
        meses.append({
            "mes": chave, "situacao": situacao, "fontes": por_fonte, "edicoes_distintas_no_acervo": len(arquivos),
            "manuais": sum(p["fonte"] == "manual" for p in pubs),
            "lidas": sum(lidos.get(a) in ("LIDA", "LIDA_COM_PENDENCIAS") for a in arquivos),
            "com_pendencia_de_leitura": sum(lidos.get(a) == "LIDA_COM_PENDENCIAS" for a in arquivos),
            "com_erro_de_leitura": sum(lidos.get(a) == "ERRO" for a in arquivos),
            "classificadas": len(arquivos & classificados),
            "dias_com_edicao": sorted({p["data_publicacao"] for p in pubs if p["sha256"]})})
    dias = inventario.cobertura(banco, inicio, fim, list(FONTES_OFICIAIS))
    situacao_fontes = lotes.situacao_das_fontes(banco, fontes)
    com_arquivo = [p for p in banco.publicacoes() if p["sha256"] and p["data_publicacao"]]
    contagem = lambda chave: sum(m["situacao"] == chave for m in meses)
    um = lambda sql: banco.con.execute(sql).fetchone()[0]
    return {
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat(), "meses": len(meses), "dias": len(dias)},
        "historico_completo": False,
        "parecer": inventario.parecer(dias, {s: situacao_fontes[s] for s in FONTES_OFICIAIS}),
        "fontes": {s: {k: situacao_fontes[s][k] for k in ("situacao", "piloto_aprovado", "meses_varridos", "meses_com_erro")} for s in fontes},
        "resumo": {
            "meses_coletados_sem_lacuna_conhecida": contagem("COLETADO_SEM_LACUNA_CONHECIDA"), "meses_parciais": contagem("PARCIAL"),
            "meses_em_lacuna_por_falta_de_acesso": contagem("LACUNA_SEM_ACESSO"), "meses_nao_iniciados": contagem("NAO_INICIADO"),
            "edicoes_no_acervo": um("SELECT COUNT(*) FROM arquivo"),
            "edicao_mais_antiga": min((p["data_publicacao"] for p in com_arquivo), default=None),
            "edicao_mais_recente": max((p["data_publicacao"] for p in com_arquivo), default=None),
            "edicoes_so_de_copia_arquivada": sum(banco.so_copia_arquivada(a["sha256"]) for a in banco.arquivos()),
            "dias_por_situacao": inventario.totais(dias),
            "decisoes_por_validacao": {l[0]: l[1] for l in banco.con.execute("SELECT validacao, COUNT(*) FROM decisao GROUP BY validacao")},
        },
        "meses": meses,
        "observacao": ("O histórico NÃO é declarado completo. Mês em LACUNA_SEM_ACESSO ou NAO_INICIADO não foi verificado: "
                       "ausência de registro não comprova ausência de publicação."),
    }


def em_markdown(r: dict) -> str:
    s, linhas = r["resumo"], []
    linhas += [f"# Cobertura do histórico — {r['periodo']['inicio']} a {r['periodo']['fim']}", "",
               f"Gerado em {r['gerado_em_utc']} (UTC). **O histórico não é declarado completo.**", "",
               "| Indicador | Valor |", "|---|---|",
               f"| Meses no período | {r['periodo']['meses']} |",
               f"| Meses coletados sem lacuna conhecida | {s['meses_coletados_sem_lacuna_conhecida']} |",
               f"| Meses parciais | {s['meses_parciais']} |",
               f"| Meses em lacuna por falta de acesso às fontes | {s['meses_em_lacuna_por_falta_de_acesso']} |",
               f"| Meses não iniciados | {s['meses_nao_iniciados']} |",
               f"| Edições no acervo | {s['edicoes_no_acervo']} |",
               f"| Edição mais antiga / mais recente | {s['edicao_mais_antiga'] or '—'} / {s['edicao_mais_recente'] or '—'} |",
               f"| Edições obtidas só de cópia arquivada (não oficial) | {s['edicoes_so_de_copia_arquivada']} |", "",
               "## Fontes", "", "| Fonte | Situação | Piloto aprovado | Meses lidos | Meses com erro |", "|---|---|---|---|---|"]
    linhas += [f"| {f} | {d['situacao']} | {'sim' if d['piloto_aprovado'] else 'não'} | {d['meses_varridos']} | {d['meses_com_erro']} |"
               for f, d in r["fontes"].items()]
    linhas += ["", "## Mês a mês", "", "| Mês | Situação | Edições no acervo | Lidas | Classificadas | Listagens (fonte: estado) |", "|---|---|---|---|---|---|"]
    linhas += [f"| {m['mes']} | {m['situacao']} | {m['edicoes_distintas_no_acervo']} | {m['lidas']} | {m['classificadas']} | "
               + "; ".join(f"{f}: {d['listagem']}" for f, d in m["fontes"].items()) + " |" for m in r["meses"]]
    linhas += ["", r["observacao"], ""]
    return "\n".join(linhas)
