"""Gera o site público estático do Painel.

O site contém SOMENTE o que o perfil público da API já entrega: registros CONFERIDOS, sem nome,
matrícula, número de processo, lotação, cargo, trecho de texto ou PDF. Cada processo vira um número
de ordem sem relação com o número real, apenas para a contagem de processos distintos.
Funções restritas (pendências, revisão, dados individuais, exportação nominal) não existem no site:
continuam exigindo o servidor do Painel com a credencial da gerência.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .. import NOME, __version__
from ..gerencias.gediv import catalogo as C
from ..nucleo.banco import Banco
from ..painel import indicadores

ESTATICO = Path(__file__).resolve().parents[1] / "web" / "estatico"
CAMPOS_PROIBIDOS = ("servidor", "matricula", "processo", "lotacao", "cargo", "trecho", "texto", "detalhe", "revisor", "justificativa")


def dados_publicos(banco: Banco, relatorio_cobertura: dict | None = None) -> dict:
    linhas = [l for l in indicadores._linhas(banco) if l["validacao"] == "CONFERIDO"]
    atos: dict[str, int] = {}
    processos: dict[str, int] = {}
    cache: dict = {}
    publicas = []
    for l in linhas:
        fonte = indicadores._fonte(banco, cache, l["sha256"], l["pagina"])
        publicas.append({
            "a": atos.setdefault(l["ato_id"], len(atos) + 1), "r": l["resenha"], "sx": l["sufixo"], "d": l["data"], "pg": l["pagina"],
            "e": l["eixo"], "m": l["modalidade"], "c": l["condicao"], "g": l["grupo"], "s": l["subcategoria"], "t": l["tema_candidato"],
            "res": l["resultado"], "nat": l["natureza"], "v": l["vinculo"],
            "p": processos.setdefault(l["processo"], len(processos) + 1) if l["processo"] else None, "u": fonte["url_oficial"]})
    eventos = [{"tipo": e["tipo"], "subtipo": e["subtipo"], "d": e["data_publicacao"], "pg": e["pagina"], "mod": e["modificador"],
                "a": atos[e["ato_original_id"]]}
               for e in banco.con.execute("SELECT * FROM evento WHERE gerencia = 'GEDIV' AND estado = 'VALIDADO' ORDER BY data_publicacao, pagina")
               if e["ato_original_id"] in atos]
    base = indicadores.painel(banco, {}, indicadores.PUBLICO)
    return {
        "sistema": NOME, "versao": __version__, "versao_regras": C.VERSAO_REGRAS,
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aviso": "Dados agregados de registros conferidos por revisão humana. Não contém dados pessoais.",
        "catalogo": C.como_dicionario(), "linhas": publicas, "eventos": eventos,
        "outras": indicadores.outras_publicacoes(banco, indicadores.PUBLICO),
        "cobertura": base["meta"]["cobertura"], "apoio_base": base["apoio"],
        "historico": None if relatorio_cobertura is None else {
            "periodo": relatorio_cobertura["periodo"], "historico_completo": False, "fontes": relatorio_cobertura["fontes"],
            "resumo": {k: v for k, v in relatorio_cobertura["resumo"].items() if k != "decisoes_por_validacao"},
            "meses": [{"mes": m["mes"], "situacao": m["situacao"], "edicoes": m["edicoes_distintas_no_acervo"]} for m in relatorio_cobertura["meses"]]},
    }


def verificar_sem_dados_pessoais(dados: dict, banco: Banco) -> None:
    """Barreira final: recusa publicar se qualquer valor individual da base aparecer no arquivo público."""
    texto = json.dumps(dados, ensure_ascii=False)
    for campo in CAMPOS_PROIBIDOS:
        if re.search(rf'"{campo}"\s*:', texto):
            raise RuntimeError(f"campo individual '{campo}' no arquivo público; publicação recusada")
    for l in banco.con.execute("SELECT servidor, matricula, processo FROM decisao"):
        for valor in l:
            if valor and len(str(valor)) >= 6 and str(valor) in texto:
                raise RuntimeError("valor individual da base encontrado no arquivo público; publicação recusada")


def exportar(banco: Banco, destino: str | Path, relatorio_cobertura: dict | None = None) -> dict:
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    dados = dados_publicos(banco, relatorio_cobertura)
    verificar_sem_dados_pessoais(dados, banco)
    (destino / "dados.json").write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for nome in ("estilo.css", "app.js", "modo-estatico.js", "logo.png"):
        shutil.copyfile(ESTATICO / nome, destino / nome)
    pagina = (ESTATICO / "index.html").read_text(encoding="utf-8").replace("/estatico/", "")
    pagina = pagina.replace('<script src="app.js"></script>', '<script src="modo-estatico.js"></script>\n<script src="app.js"></script>')
    pagina = pagina.replace('<button id="btnAcesso" class="botao claro" type="button">Acesso da gerência</button>',
                            '<span id="btnAcesso" class="botao claro">Consulta pública · agregados conferidos</span>')
    (destino / "index.html").write_text(pagina, encoding="utf-8")
    (destino / ".nojekyll").write_text("", encoding="utf-8")
    if relatorio_cobertura is not None:
        from ..operacao import cobertura
        (destino / "cobertura.md").write_text(cobertura.em_markdown(relatorio_cobertura), encoding="utf-8")
    return {"pasta": str(destino), "decisoes_conferidas_publicadas": len(dados["linhas"]), "atos": len({l["a"] for l in dados["linhas"]}),
            "eventos_validados": len(dados["eventos"]), "bytes_de_dados": (destino / "dados.json").stat().st_size}
