"""Fechamento do painel: Abono de Permanência preservado fora dos dois eixos, histórico desde 01/01/2025,
preservação das decisões pendentes na atualização do banco e rotina de atualização sem pessoa presente.
Tudo com dados SINTÉTICOS e servidor SIMULADO: nada aqui prova o acesso às fontes reais."""
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from observatorio.coleta.fontes import AUniao, CGE
from observatorio.gerencias.gediv import catalogo as C
from observatorio.gerencias.gediv import processo
from observatorio.nucleo import banco as B
from observatorio.operacao import atualizacao
from observatorio.painel import exportacao, indicadores
from observatorio.revisao import servico
from tests import textos_doe as T
from tests.apoio import FonteLocal, Servidor, pdf_sintetico
from tests.test_painel import GER, JUST, REVISOR, Base, carregar

TEM_BIBLIOTECAS = all(importlib.util.find_spec(m) for m in ("pdfplumber", "reportlab"))


class TesteAbonoPreservado(Base):
    def setUp(self):
        super().setUp()
        carregar(self.banco, "a", "2026-10-09", "\n".join([T.ANOTACAO, T.ABONO, T.HORIZONTAL_GAJ]))
        self.resumo = processo.classificar_pendentes(self.banco)

    def abono(self):
        return self.banco.con.execute("SELECT * FROM ato WHERE tema_candidato = 'ABONO_PERMANENCIA'").fetchone()

    def test_dicionario_continua_com_dois_eixos_e_sete_subcategorias(self):
        d = C.como_dicionario()
        self.assertEqual((len(d["eixos"]), len(d["subcategorias"]), len(d["grupos"])), (2, 7, 16))
        self.assertEqual([t["codigo"] for t in d["temas_candidatos"]], ["ABONO_PERMANENCIA"])

    def test_abono_e_gravado_pendente_e_nao_entra_nos_indicadores_dos_eixos(self):
        ato = self.abono()
        self.assertEqual((ato["eixo"], ato["subcategoria"], ato["numero"]), (None, None, "908/2026"))
        self.assertEqual(self.banco.con.execute("SELECT validacao FROM decisao WHERE ato_id = ?", (ato["id"],)).fetchall()[0][0], "PENDENTE")
        eixos = self.painel(escopo="pendente")
        self.assertEqual(eixos["indicadores"]["decisoes"], 5)                       # 2 de anotação + 3 de progressão
        self.assertNotIn("908/2026", [r["resenha"] for r in eixos["resenhas"]])
        self.assertEqual(eixos["apoio"]["temas_candidatos"]["ABONO_PERMANENCIA"], {"nome": "Abono de Permanência", "pendentes": 1, "conferidas": 0})
        self.assertEqual(sum(x["total"] for x in eixos["series"]["por_subcategoria"]), 2)

    def test_visao_propria_do_abono(self):
        p = self.painel(escopo="pendente", tema="ABONO_PERMANENCIA")
        self.assertEqual((p["indicadores"]["decisoes"], p["indicadores"]["resenhas"], [r["resenha"] for r in p["resenhas"]]), (1, 1, ["908/2026"]))
        self.assertIn("fora dos dois eixos", p["meta"]["universo"])
        self.assertEqual(self.painel(escopo="pendente", tema="INVENTADO")["indicadores"]["decisoes"], 5)   # tema inexistente é ignorado

    def test_abono_conferido_conta_so_na_visao_do_abono(self):
        servico.revisar_ato(self.banco, self.abono()["id"], servico.CONFERIR, REVISOR, JUST, True)
        self.assertEqual(self.painel()["indicadores"]["decisoes"], 0)
        self.assertEqual(self.painel(tema="ABONO_PERMANENCIA")["indicadores"]["decisoes"], 1)
        publico = self.painel(indicadores.PUBLICO, tema="ABONO_PERMANENCIA")
        self.assertEqual((publico["indicadores"]["decisoes"], publico["linhas"]), (1, []))
        self.assertNotIn("PESSOA FICTICIA", json.dumps(publico, ensure_ascii=False))

    def test_exportacao_rotula_o_abono_como_fora_dos_eixos(self):
        linhas = exportacao.linhas_decisoes(self.painel(escopo="pendente", tema="ABONO_PERMANENCIA"))
        self.assertEqual(len(linhas), 2)
        self.assertIn("Fora dos dois eixos — tema candidato: Abono de Permanência", linhas[1])


class TestePreservacaoDasPendentes(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.caminho = Path(pasta.name) / "observatorio.sqlite3"

    def test_banco_da_versao_4_ganha_a_coluna_sem_tocar_em_nenhuma_decisao(self):
        con = sqlite3.connect(self.caminho)
        for script in (B._ESQUEMA, B._ESQUEMA_V2, B._ESQUEMA_V3, B._ESQUEMA_V4):
            con.executescript(script)
        con.execute("PRAGMA user_version = 4")
        con.execute("INSERT INTO arquivo VALUES ('a', 1, 'a.pdf', 'x')")
        con.execute("INSERT INTO ato (id, gerencia, sha256, tipo, numero, pagina, pagina_final, vinculo, natureza, eixo, resultado, texto, versao_regras) "
                    "VALUES ('ato1', 'GEDIV', 'a', 'RESENHA', '1/2026', 1, 1, 'EXPRESSO', 'ORIGINAL', 'TEMPO_SERVICO', 'DEFERIDO', 't', 'v')")
        for i in range(49):                                           # a amostra real tem 49 decisões pendentes
            con.execute("INSERT INTO decisao (id, ato_id, sha256, pagina, processo, resultado, trecho) VALUES (?, 'ato1', 'a', 1, ?, 'DEFERIDO', 't')",
                        (f"d{i}", f"SAD-PSE-2026/9{i:04d}"))
        con.execute("UPDATE decisao SET validacao = 'CONFERIDO', revisor = 'Revisora' WHERE id = 'd0'")
        con.commit()
        con.close()
        banco = B.Banco(self.caminho)
        self.addCleanup(banco.fechar)
        self.assertEqual(banco.con.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(dict(banco.con.execute("SELECT validacao, COUNT(*) FROM decisao GROUP BY validacao").fetchall()), {"CONFERIDO": 1, "PENDENTE": 48})
        self.assertEqual(banco.con.execute("SELECT tema_candidato, eixo FROM ato").fetchone()[:], (None, "TEMPO_SERVICO"))
        self.assertEqual(processo.classificar_pendentes(banco)["arquivos"], 0)       # sem leitura registrada, nada é reclassificado
        self.assertEqual(banco.con.execute("SELECT COUNT(*) FROM decisao").fetchone()[0], 49)


class TesteReclassificacaoComNovaVersaoDasRegras(Base):
    def test_nova_versao_das_regras_mantem_as_mesmas_decisoes_pendentes_e_as_conferidas(self):
        from unittest import mock
        carregar(self.banco, "a", "2026-10-09", "\n".join([T.ANOTACAO, T.HORIZONTAL_GAJ, T.ABONO]))
        with mock.patch.object(C, "VERSAO_REGRAS", "versao-anterior"):
            processo.classificar_pendentes(self.banco)
        servico.revisar_ato(self.banco, self.ato("901/2026")["id"], servico.CONFERIR, REVISOR, JUST, True)
        antes = {l["id"]: l["validacao"] for l in self.banco.con.execute("SELECT id, validacao FROM decisao")}
        resumo = processo.classificar_pendentes(self.banco)             # agora com a versão atual das regras
        depois = {l["id"]: l["validacao"] for l in self.banco.con.execute("SELECT id, validacao FROM decisao")}
        self.assertEqual((resumo["arquivos"], antes), (1, depois))
        self.assertEqual(sorted(depois.values()).count("PENDENTE"), 4)


class TesteHistoricoDesde2025(unittest.TestCase):
    def test_inicio_padrao_do_historico(self):
        self.assertEqual(atualizacao.INICIO_DO_HISTORICO, date(2025, 1, 1))

    def test_enderecos_de_2025_nas_duas_fontes(self):
        self.assertEqual(AUniao().url_mes(2025, 3), "https://auniao.pb.gov.br/servicos/doe/2025-1/marco")     # pasta de 2025 é "2025-1"
        self.assertEqual(AUniao().url_mes(2026, 3), "https://auniao.pb.gov.br/servicos/doe/2026/marco")
        self.assertEqual(CGE().url_mes(2025, 1), "https://cge.pb.gov.br/gati/sap/sap26.asp?a=2025&m=01")     # NÃO verificado na fonte real

    def test_linha_de_comando_da_coleta_parte_de_2025(self):
        import contextlib
        import io
        from observatorio.coleta import __main__ as cli
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            cli.main(["inventario", "--dados", pasta, "--fim", "2025-01-03"])
        self.assertEqual([d["data"] for d in json.loads(saida.getvalue())["dias"]], ["2025-01-01", "2025-01-02", "2025-01-03"])


class TesteRotinaDeAtualizacao(unittest.TestCase):
    """Contra servidor SIMULADO. Comprova a lógica da rotina, não o acesso às fontes."""

    def setUp(self):
        self.s = Servidor()
        self.addCleanup(self.s.encerrar)
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.fonte = FonteLocal(AUniao(), self.s)

    def publicar(self, mes, nome_mes, dias, conteudo=None, ano=2025, pasta_ano="2025-1"):
        base = f"/servicos/doe/{pasta_ano}/{nome_mes}"
        html = "".join(f'<a href="{base}/diario-oficial-{d:02d}-{mes:02d}-{ano}-portal.pdf/view">x</a>' for d in dias)
        self.s.rotas[base] = (200, "text/html", html.encode())
        for d in dias:
            dados = conteudo(date(ano, mes, d)) if conteudo else pdf_sintetico(f"{ano}-{mes}-{d}")
            self.s.rotas[f"{base}/diario-oficial-{d:02d}-{mes:02d}-{ano}-portal.pdf"] = (200, "application/pdf", dados)

    def rodar(self, **extras):
        return atualizacao.atualizar(self.pasta, date(2025, 1, 1), date(2025, 2, 28), fontes=[self.fonte], politica=self.s.politica(),
                                     dormir=lambda s: None, pausa_entre_lotes=0, **extras)

    def test_sem_acesso_nao_inventa_nada_e_registra_a_execucao(self):
        r = self.rodar()
        self.assertEqual((r["veredito"], r["fontes"]["auniao"]["situacao"], r["fontes"]["auniao"]["meses_com_erro"]), ("SEM_ACESSO_AS_FONTES", "SEM_ACESSO", 2))
        banco = B.Banco(self.pasta / "observatorio.sqlite3")
        self.addCleanup(banco.fechar)
        ultima = indicadores.cobertura(banco)["ultima_execucao_da_rotina"]
        self.assertEqual((ultima["veredito"], ultima["fontes"]), ("SEM_ACESSO_AS_FONTES", {"auniao": "SEM_ACESSO"}))
        self.assertEqual(banco.con.execute("SELECT COUNT(*) FROM publicacao").fetchone()[0], 0)

    def test_primeira_execucao_faz_o_piloto_e_as_seguintes_avancam_em_lotes_ate_esgotar(self):
        self.publicar(1, "janeiro", range(2, 14))
        self.publicar(2, "fevereiro", range(3, 9))
        primeira = self.rodar(ler_e_classificar=False)
        lote = primeira["fontes"]["auniao"]["lotes"][0]
        self.assertEqual((lote["tipo"], lote["aprovado"], lote["tentados"], primeira["fontes"]["auniao"]["situacao"]), ("piloto", True, 5, "VALIDADA"))
        self.assertEqual(primeira["veredito"], "ATUALIZADO")
        def baixadas():
            con = sqlite3.connect(self.pasta / "observatorio.sqlite3")
            try:
                return con.execute("SELECT COUNT(*) FROM publicacao WHERE estado = 'BAIXADA'").fetchone()[0]
            finally:
                con.close()
        self.assertEqual(baixadas(), 5)
        segunda = self.rodar(ler_e_classificar=False, lotes_por_fonte=3)
        lotes = segunda["fontes"]["auniao"]["lotes"]                    # resto de janeiro, fevereiro e, por fim, nada pendente
        self.assertEqual([(l["tipo"], l["motivo"]) for l in lotes], [("historico", None), ("historico", None), (None, "NADA_PENDENTE")])
        self.assertEqual(baixadas(), 18)
        terceira = self.rodar(ler_e_classificar=False)
        self.assertEqual((terceira["fontes"]["auniao"]["lotes"][0]["motivo"], baixadas()), ("NADA_PENDENTE", 18))
        self.assertNotIn("PESSOA", json.dumps(terceira, ensure_ascii=False))

    def test_recusa_da_fonte_suspende_em_vez_de_insistir(self):
        self.publicar(1, "janeiro", range(2, 8))
        self.s.rotas["/servicos/doe/2025-1/fevereiro"] = (200, "text/html", b"<html></html>")
        for rota in [r for r in self.s.rotas if r.endswith(".pdf")]:
            self.s.rotas[rota] = (403, "text/plain", b"negado")
        r = self.rodar(ler_e_classificar=False)
        lote = r["fontes"]["auniao"]["lotes"][0]
        self.assertEqual((lote["estado"], lote["tentados"], r["veredito"]), ("INTERROMPIDO_RECUSA_DA_FONTE", 1, "PARCIAL"))
        self.assertEqual(sum(n for rota, n in self.s.acessos.items() if rota.endswith(".pdf")), 1)

    @unittest.skipUnless(TEM_BIBLIOTECAS, "requer pdfplumber e reportlab")
    def test_fluxo_completo_da_listagem_ate_decisoes_pendentes(self):
        from observatorio.operacao import sintetico as S
        self.publicar(1, "janeiro", (7, 8, 9), conteudo=lambda dia: S.diario(dia, 18500 + dia.day, [
            S.resenha_tempo(100 + dia.day, "02-01-2025", "ANOTAÇÃO DE TEMPO DE SERVIÇO / CONTRIBUIÇÃO", dia.day * 10, 2)]))
        self.s.rotas["/servicos/doe/2025-1/fevereiro"] = (200, "text/html", b"<html></html>")
        r = self.rodar()
        self.assertEqual((r["veredito"], r["leitura"]["LIDA"], r["classificacao"]["decisoes"], r["decisoes_por_validacao"]), ("ATUALIZADO", 3, 6, {"PENDENTE": 6}))
        banco = B.Banco(self.pasta / "observatorio.sqlite3")
        self.addCleanup(banco.fechar)
        p = indicadores.painel(banco, {"escopo": "pendente", "inicio": "2025-01-01", "fim": "2025-12-31"}, GER)
        self.assertEqual((p["indicadores"]["decisoes"], p["indicadores"]["resenhas"]), (6, 3))
        self.assertEqual(indicadores.painel(banco, {}, indicadores.PUBLICO)["indicadores"]["decisoes"], 0)      # nada é conferido pela rotina
        self.assertIsNone(p["linhas"][0]["url_oficial"])               # o servidor simulado não é https oficial: endereço não é inventado
        self.assertRegex(p["linhas"][0]["pdf_no_acervo"], r"^/api/pdf/[0-9a-f]{64}#page=1$")
        repetida = self.rodar()
        self.assertEqual((repetida["leitura"]["LIDA"], repetida["decisoes_por_validacao"]), (0, {"PENDENTE": 6}))


if __name__ == "__main__":
    unittest.main()
