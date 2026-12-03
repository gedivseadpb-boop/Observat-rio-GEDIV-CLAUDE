"""Atualização do Painel sem pessoa presente e sem guardar dados pessoais fora da máquina que os processa.

Desenho (usado pelo workflow `painel-atualizacao.yml`, mas executável em qualquer máquina):

    planejar     decide quais meses precisam ser (re)processados, a partir das PARCIAIS já publicadas;
    mes          coleta um mês na fonte oficial, lê (OCR quando preciso), classifica e grava a PARCIAL do mês;
    consolidar   junta as parciais na projeção pública (dados.json) e no relatório de cobertura.

Uma PARCIAL é um arquivo SEM dados pessoais: a projeção pública do mês (faixas de 5, recortes pequenos
omitidos) e a lista das edições do mês (data, número, endereço oficial, SHA-256, situação da leitura).
Nenhum nome, matrícula, processo, trecho de texto ou contagem exata por edição entra nela. O banco com
os registros individuais existe só durante a execução do mês e nunca é enviado nem guardado.

Consequência assumida: como os registros individuais não são guardados, as conferências humanas não
persistem por este caminho; o painel público mostra dados PROVISÓRIOS (pendentes de conferência) até que
exista armazenamento privado autorizado para as revisões.

Uso:
    python -m observatorio.operacao.painel_diario planejar --partes DIR [--ate AAAA-MM-DD] [--inicio 2025-01-01] [--forcar]
    python -m observatorio.operacao.painel_diario mes --mes AAAA-MM --dados PASTA --saida parcial.json [--fonte cge]
    python -m observatorio.operacao.painel_diario consolidar --partes DIR --dados-json dados.json --cobertura DIR
Códigos de saída: 0 = concluído; 3 = concluído com pendências (por exemplo, fonte sem acesso); outro = falha.
"""
from __future__ import annotations

import argparse
import calendar
import html
import importlib.util
import json
import math
import re
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

from ..coleta.fontes import FONTES
from ..gerencias.gediv import catalogo as C
from ..painel import publicacao
from . import aquisicao, fluxo

ESQUEMA_PARCIAL = 1
INICIO_DO_HISTORICO = date(2025, 1, 1)
RECALCULAR_ULTIMOS_MESES = 2       # o mês corrente e o anterior podem ganhar edições ou correções
_PROIBIDO_NA_PARCIAL = re.compile(r"SAD-PSE|[A-Z]{3}-PRC-|\b\d{3}\.\d{3}-\d\b|\bPESSOA\b", re.I)


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def meses_do_periodo(inicio: date, fim: date) -> list[str]:
    saida, ano, mes = [], inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        saida.append(f"{ano}-{mes:02d}")
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return saida


def _limites(mes: str, hoje: date) -> tuple[date, date]:
    ano, m = (int(x) for x in mes.split("-"))
    return date(ano, m, 1), min(date(ano, m, calendar.monthrange(ano, m)[1]), hoje)


# --------------------------------------------------------------------------- planejar

def carregar_partes(pasta: Path) -> dict[str, dict]:
    partes = {}
    for arquivo in sorted(Path(pasta).glob("20??-??.json")) if Path(pasta).is_dir() else []:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if dados.get("esquema") == ESQUEMA_PARCIAL and dados.get("mes") == arquivo.stem:
            partes[arquivo.stem] = dados
    return partes


def planejar(pasta_partes, hoje: date | None = None, inicio: date = INICIO_DO_HISTORICO, forcar: bool = False) -> dict:
    """Quais meses processar. Um mês fechado só é refeito se faltar a parcial, se ela tiver falhado ou se as regras mudaram."""
    hoje = hoje or date.today()
    partes = carregar_partes(Path(pasta_partes))
    todos = meses_do_periodo(inicio, hoje)
    recentes = set(todos[-RECALCULAR_ULTIMOS_MESES:])
    motivos, escolhidos = {}, []
    for mes in todos:
        parte = partes.get(mes)
        if forcar:
            motivo = "forçado"
        elif parte is None:
            motivo = "sem parcial"
        elif mes in recentes:
            motivo = "mês recente"
        elif parte.get("versao_regras") != C.VERSAO_REGRAS:
            motivo = "regras de classificação mudaram"
        elif parte.get("situacao") not in ("COMPLETO", "SEM_EDICOES_LISTADAS"):
            motivo = f"última tentativa: {parte.get('situacao')}"
        else:
            continue
        escolhidos.append(mes)
        motivos[mes] = motivo
    return {"meses": escolhidos, "motivos": motivos, "total_no_periodo": len(todos), "ja_prontos": len(todos) - len(escolhidos)}


# --------------------------------------------------------------------------- mês

def _consultar_edicoes(banco: Path, fonte: str, inicio: date, fim: date) -> list[dict]:
    if not banco.is_file():
        return []
    with closing(sqlite3.connect(banco.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        ocr = dict(con.execute("SELECT sha256, SUM(metodo <> 'TEXTO') FROM pagina GROUP BY sha256").fetchall())
        com_ato = {l[0] for l in con.execute(
            "SELECT DISTINCT sha256 FROM ato WHERE gerencia = 'GEDIV' AND eixo IS NOT NULL")}
        linhas = con.execute(
            "SELECT p.ultimo_erro, p.data_publicacao, p.url, p.tipo, p.ordem, p.estado, p.sha256, a.tamanho, l.situacao, l.numero_edicao, "
            "l.paginas, l.paginas_com_pendencia FROM publicacao p LEFT JOIN arquivo a ON a.sha256 = p.sha256 "
            "LEFT JOIN leitura l ON l.sha256 = p.sha256 WHERE p.fonte = ? AND p.data_publicacao BETWEEN ? AND ? "
            "ORDER BY p.data_publicacao, p.ordem, p.url", (fonte, inicio.isoformat(), fim.isoformat())).fetchall()
        return [{"data": l["data_publicacao"], "numero_edicao": l["numero_edicao"], "tipo": l["tipo"], "ordem": l["ordem"],
                 "url": l["url"], "motivo": (l["ultimo_erro"] or None) and str(l["ultimo_erro"])[:200], "sha256": l["sha256"], "bytes": l["tamanho"], "coleta": l["estado"],
                 "leitura": l["situacao"] or ("NAO_LIDA" if l["sha256"] else None), "paginas": l["paginas"],
                 "paginas_por_ocr": int(ocr.get(l["sha256"]) or 0), "paginas_pendentes": l["paginas_com_pendencia"] or 0,
                 "tem_ato_gediv": bool(l["sha256"] in com_ato)} for l in linhas]


def _situacao_do_mes(coleta_erro, listadas: int, edicoes: list[dict]) -> str:
    if coleta_erro and not edicoes:
        return "SEM_ACESSO"
    if not edicoes:
        return "SEM_EDICOES_LISTADAS" if listadas == 0 and not coleta_erro else "SEM_ACESSO"
    if any(e["coleta"] != "BAIXADA" for e in edicoes) or any(e["leitura"] in (None, "NAO_LIDA", "ERRO") for e in edicoes):
        return "PARCIAL"
    return "PARCIAL" if coleta_erro else "COMPLETO"


def processar_mes(mes: str, dados: str | Path, fonte: str = "cge", hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    inicio, fim = _limites(mes, hoje)
    parcial = {"esquema": ESQUEMA_PARCIAL, "mes": mes, "fonte": fonte, "versao_regras": C.VERSAO_REGRAS, "gerado_em_utc": _agora(),
               "situacao": None, "listagem": None, "edicoes": [], "projecao": None, "erros": []}
    if inicio > fim:
        parcial["situacao"] = "MES_FUTURO"
        return parcial
    pasta = Path(dados)
    coleta_erro, listadas = None, 0
    try:
        resumo = aquisicao.coletar(str(pasta), [fonte], inicio, fim, None, False, False, None, True)
        parte = resumo["fontes"][fonte]
        varreduras = [v for v in parte.get("varreduras", []) if v.get("ano") == inicio.year and v.get("mes") == inicio.month]
        listadas = sum(v.get("listadas", 0) for v in varreduras)
        erros = [str(v["erro"]) for v in varreduras if "erro" in v]
        if parte.get("robots") in ("RESTRINGE_A_COLETA", "RECUSADO", "FONTE_SUSPENSA", "INACESSIVEL") or parte.get("suspensa"):
            erros.append(f"fonte não coletada: {parte.get('robots') or 'suspensa'}")
        coleta_erro = "; ".join(e[:160] for e in erros) or None
        parcial["listagem"] = {"mes_lido": bool(varreduras) and not erros, "publicacoes_listadas": listadas, "erro": coleta_erro,
                               "downloads": {k: v for k, v in (parte.get("downloads") or {}).items() if isinstance(v, int)}}
    except Exception as erro:  # a falha de um mês nunca derruba os demais
        coleta_erro = f"{type(erro).__name__}: {str(erro)[:200]}"
        parcial["erros"].append(coleta_erro)
        parcial["listagem"] = {"mes_lido": False, "publicacoes_listadas": 0, "erro": coleta_erro, "downloads": {}}
    caminho_banco = pasta / "observatorio.sqlite3"
    try:
        execucao = fluxo.executar(pasta, None, None, None, True)
        parcial["leitura"] = {k: v for k, v in (execucao.get("leitura") or {}).items() if isinstance(v, int)}
        parcial["codigo_do_fluxo"] = (execucao.get("resultado") or {}).get("codigo")
    except Exception as erro:
        parcial["erros"].append(f"leitura/classificação: {type(erro).__name__}: {str(erro)[:200]}")
    parcial["edicoes"] = _consultar_edicoes(caminho_banco, fonte, inicio, fim)
    lidas = [e for e in parcial["edicoes"] if e["leitura"] in ("LIDA", "LIDA_COM_PENDENCIAS")]
    cobertura = {"ausencia_tecnica_edicoes": sum(not e["tem_ato_gediv"] for e in lidas if e["leitura"] == "LIDA"),
                 "inconclusivas": len(parcial["edicoes"]) - sum(e["leitura"] == "LIDA" for e in parcial["edicoes"])}
    if lidas:
        try:
            parcial["projecao"] = publicacao.projetar([caminho_banco], cobertura=cobertura)
        except Exception as erro:
            parcial["erros"].append(f"projeção: {type(erro).__name__}: {str(erro)[:200]}")
    parcial["situacao"] = _situacao_do_mes(coleta_erro, listadas, parcial["edicoes"])
    if parcial["erros"] and parcial["situacao"] == "COMPLETO":
        parcial["situacao"] = "PARCIAL"
    texto = json.dumps(parcial, ensure_ascii=False)
    if _PROIBIDO_NA_PARCIAL.search(texto):
        raise RuntimeError("a parcial contém algo com aspecto de dado individual; gravação recusada")
    return parcial


# --------------------------------------------------------------------------- consolidar

def _faixa(minimo: int, maximo: int) -> dict:
    """Soma de faixas mensais: alarga para múltiplo de 5 (mais protetor, nunca menos)."""
    if minimo == 0 and maximo == 0:
        return {"valor": 0, "minimo": 0, "maximo": 0, "rotulo": "0", "protegido": False}
    largura = math.ceil((maximo - minimo + 1) / 5) * 5
    hi = minimo + largura - 1
    return {"valor": None, "minimo": minimo, "maximo": hi, "rotulo": f"{minimo}–{hi}", "protegido": True}


def _limites_da_metrica(m: dict) -> tuple[int, int]:
    return (0, 0) if m.get("valor") == 0 else (int(m["minimo"]), int(m["maximo"]))


def _somar(metricas: list[dict]) -> dict:
    pares = [_limites_da_metrica(m) for m in metricas]
    return _faixa(sum(p[0] for p in pares), sum(p[1] for p in pares))


def _validador_publico():
    caminho = Path(__file__).resolve().parents[2] / "scripts" / "preparar_painel_publico.py"
    spec = importlib.util.spec_from_file_location("preparar_painel_publico", caminho)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("preparar_painel_publico", modulo)
    spec.loader.exec_module(modulo)
    return modulo


def consolidar_projecao(partes: dict[str, dict]) -> dict:
    base = publicacao.projetar([])
    projecoes = [p["projecao"] for _, p in sorted(partes.items()) if p.get("projecao")]
    celulas, vistas = [], set()
    for proj in projecoes:
        for c in proj["celulas"]:
            chave = (c["periodo"], c["eixo"], c["modalidade"], c["grupo"], c["subcategoria"], c["situacao"])
            if chave not in vistas:
                vistas.add(chave)
                celulas.append(c)
    celulas.sort(key=lambda c: tuple(str(c[k] or "") for k in ("periodo", "eixo", "modalidade", "grupo", "subcategoria", "situacao")))
    campos = ("conferidos", "provisorios", "atos", "publicacoes_pendentes")
    eixos = sorted({e for proj in projecoes for e in proj["resumo_eixos"]})
    datas = [(proj["cobertura"]["primeira_publicacao"], proj["cobertura"]["ultima_publicacao"]) for proj in projecoes]
    cobertura = dict(base["cobertura"])
    cobertura.update(
        primeira_publicacao=min((d[0] for d in datas if d[0]), default=None), ultima_publicacao=max((d[1] for d in datas if d[1]), default=None),
        edicoes=sum(p["cobertura"]["edicoes"] for p in projecoes), paginas=sum(p["cobertura"]["paginas"] for p in projecoes),
        ausencia_tecnica_edicoes=sum(p["cobertura"]["ausencia_tecnica_edicoes"] for p in projecoes),
        inconclusivas=sum(p["cobertura"]["inconclusivas"] for p in projecoes))
    return {**base, "atualizado_em": datetime.now(timezone.utc).isoformat(), "cobertura": cobertura,
            "resumo": {c: _somar([p["resumo"][c] for p in projecoes]) for c in campos},
            "resumo_eixos": {e: {c: _somar([p["resumo_eixos"][e][c] for p in projecoes if e in p["resumo_eixos"]]) for c in campos} for e in eixos},
            "celulas": celulas}


def relatorio_de_cobertura(partes: dict[str, dict], inicio: date, hoje: date) -> dict:
    meses = []
    for mes in meses_do_periodo(inicio, hoje):
        p = partes.get(mes)
        if p is None:
            meses.append({"mes": mes, "situacao": "NAO_PROCESSADO", "edicoes": [], "listagem": None})
            continue
        meses.append({"mes": mes, "situacao": p["situacao"], "gerado_em_utc": p["gerado_em_utc"], "versao_regras": p["versao_regras"],
                      "listagem": p.get("listagem"), "edicoes": p["edicoes"], "erros": p.get("erros", [])})
    contagem = lambda s: sum(m["situacao"] == s for m in meses)
    todas = [e for m in meses for e in m["edicoes"]]
    lidas = [e for e in todas if e["leitura"] in ("LIDA", "LIDA_COM_PENDENCIAS")]
    return {
        "gerado_em_utc": _agora(), "periodo": {"inicio": inicio.isoformat(), "fim": hoje.isoformat(), "meses": len(meses)},
        "historico_completo": False, "fonte_oficial": "cge",
        "observacao": ("O histórico NÃO é declarado completo. Mês sem acesso, não processado ou parcial não foi verificado: ausência "
                       "de registro não comprova ausência de publicação. Dias sem edição na listagem da fonte (fins de semana, feriados) "
                       "não são tratados como lacuna nem como ausência confirmada."),
        "resumo": {"meses_completos": contagem("COMPLETO"), "meses_sem_edicoes_listadas": contagem("SEM_EDICOES_LISTADAS"),
                   "meses_parciais": contagem("PARCIAL"), "meses_sem_acesso": contagem("SEM_ACESSO"), "meses_nao_processados": contagem("NAO_PROCESSADO"),
                   "edicoes_no_acervo": len(todas), "edicoes_lidas": len(lidas),
                   "edicoes_lidas_com_pendencia": sum(e["leitura"] == "LIDA_COM_PENDENCIAS" for e in todas),
                   "edicoes_com_erro_de_leitura": sum(e["leitura"] == "ERRO" for e in todas),
                   "edicoes_com_ato_gediv": sum(e["tem_ato_gediv"] for e in todas),
                   "primeira_edicao": min((e["data"] for e in todas), default=None), "ultima_edicao": max((e["data"] for e in todas), default=None)},
        "meses": meses}


def pagina_de_cobertura(r: dict) -> str:
    e = html.escape
    linhas = "".join(
        f"<tr><td>{e(m['mes'])}</td><td>{e(m['situacao'])}</td><td>{len(m['edicoes'])}</td>"
        f"<td>{sum(x['leitura'] in ('LIDA', 'LIDA_COM_PENDENCIAS') for x in m['edicoes'])}</td>"
        f"<td>{sum(x['tem_ato_gediv'] for x in m['edicoes'])}</td><td>{e(((m.get('listagem') or {}).get('erro')) or '')[:120]}</td></tr>"
        for m in r["meses"])
    edicoes = "".join(
        f"<tr><td>{e(x['data'] or '')}</td><td>{e(str(x['numero_edicao'] or '—'))}</td><td>{e(str(x['leitura'] or '—'))}</td>"
        f"<td>{'sim' if x['tem_ato_gediv'] else 'não'}</td><td><code>{e((x['sha256'] or '')[:16])}</code></td>"
        f"<td><a href=\"{e(x['url'])}\" rel=\"noopener noreferrer\">fonte oficial</a></td></tr>"
        for m in r["meses"] for x in m["edicoes"])
    s = r["resumo"]
    return ("<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Cobertura e fontes · Painel de Publicações DOE-PB GEDIV</title>"
            "<style>body{font:15px/1.45 system-ui,sans-serif;margin:24px auto;max-width:1100px;padding:0 16px;color:#1b2430}"
            "table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border:1px solid #d8dde6;padding:5px 8px;text-align:left;font-size:13px}"
            "th{background:#eef2f8}.aviso{background:#fff6dd;border:1px solid #f0c24b;padding:10px 12px;border-radius:6px}code{font-size:12px}</style></head><body>"
            "<p><a href=\"./\">← Voltar ao Painel</a></p><h1>Cobertura do histórico e fontes</h1>"
            f"<p class=\"aviso\"><b>O histórico não é declarado completo.</b> {e(r['observacao'])}</p>"
            f"<p>Período: {e(r['periodo']['inicio'])} a {e(r['periodo']['fim'])} · fonte oficial: CGE · gerado em {e(r['gerado_em_utc'])} (UTC).</p>"
            f"<ul><li>Meses completos: {s['meses_completos']} · parciais: {s['meses_parciais']} · sem acesso: {s['meses_sem_acesso']} · não processados: {s['meses_nao_processados']}</li>"
            f"<li>Edições no acervo: {s['edicoes_no_acervo']} · lidas: {s['edicoes_lidas']} (com pendência: {s['edicoes_lidas_com_pendencia']}; erro: {s['edicoes_com_erro_de_leitura']}) · com ato da GEDIV: {s['edicoes_com_ato_gediv']}</li>"
            f"<li>Primeira e última edição: {e(str(s['primeira_edicao'] or '—'))} e {e(str(s['ultima_edicao'] or '—'))}</li></ul>"
            "<h2>Mês a mês</h2><table><tr><th>Mês</th><th>Situação</th><th>Edições</th><th>Lidas</th><th>Com ato GEDIV</th><th>Observação</th></tr>"
            f"{linhas}</table><h2>Edições (para conferir no documento oficial)</h2>"
            "<p>O SHA-256 identifica o arquivo lido. Cada linha leva ao PDF na fonte oficial.</p>"
            "<table><tr><th>Data</th><th>Nº</th><th>Leitura</th><th>Ato GEDIV</th><th>SHA-256 (início)</th><th>Documento</th></tr>"
            f"{edicoes}</table></body></html>")


def consolidar(pasta_partes, destino_dados_json, pasta_cobertura, hoje: date | None = None, inicio: date = INICIO_DO_HISTORICO) -> dict:
    hoje = hoje or date.today()
    partes = carregar_partes(Path(pasta_partes))
    projecao = consolidar_projecao(partes)
    _validador_publico().validar_snapshot(projecao)
    Path(destino_dados_json).write_text(json.dumps(projecao, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    relatorio = relatorio_de_cobertura(partes, inicio, hoje)
    pasta = Path(pasta_cobertura)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "cobertura.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (pasta / "cobertura.html").write_text(pagina_de_cobertura(relatorio), encoding="utf-8", newline="\n")
    return {"partes": len(partes), "celulas": len(projecao["celulas"]), "cobertura": projecao["cobertura"], "resumo_cobertura": relatorio["resumo"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="observatorio.operacao.painel_diario", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["planejar", "mes", "consolidar"])
    ap.add_argument("--partes")
    ap.add_argument("--mes")
    ap.add_argument("--dados", default="dados")
    ap.add_argument("--saida")
    ap.add_argument("--fonte", default="cge", choices=sorted(FONTES))
    ap.add_argument("--ate", type=date.fromisoformat)
    ap.add_argument("--inicio", type=date.fromisoformat, default=INICIO_DO_HISTORICO)
    ap.add_argument("--forcar", action="store_true")
    ap.add_argument("--dados-json")
    ap.add_argument("--cobertura")
    a = ap.parse_args(argv)
    if a.comando == "planejar":
        plano = planejar(a.partes or ".", a.ate, a.inicio, a.forcar)
        print(json.dumps(plano, ensure_ascii=False))
        return 0
    if a.comando == "mes":
        if not a.mes or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", a.mes) or not a.saida:
            ap.error("mes exige --mes AAAA-MM e --saida")
        parcial = processar_mes(a.mes, a.dados, a.fonte, a.ate)
        Path(a.saida).write_text(json.dumps(parcial, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps({k: parcial[k] for k in ("mes", "situacao", "listagem", "erros")} | {"edicoes": len(parcial["edicoes"]),
                                                                                           "lidas": sum(e["leitura"] in ("LIDA", "LIDA_COM_PENDENCIAS") for e in parcial["edicoes"]),
                                                                                           "com_ato_gediv": sum(e["tem_ato_gediv"] for e in parcial["edicoes"]),
                          "motivos": sorted({e["motivo"] for e in parcial["edicoes"] if e.get("motivo")})[:5]}, ensure_ascii=False))
        return 0 if parcial["situacao"] in ("COMPLETO", "SEM_EDICOES_LISTADAS", "MES_FUTURO") else 3
    if not a.partes or not a.dados_json or not a.cobertura:
        ap.error("consolidar exige --partes, --dados-json e --cobertura")
    print(json.dumps(consolidar(a.partes, a.dados_json, a.cobertura, a.ate, a.inicio), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
