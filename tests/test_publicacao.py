"""Site público estático, relatório de cobertura, contingência por cópias arquivadas e desistência educada.
Dados SINTÉTICOS e servidor SIMULADO: nada aqui prova o acesso às fontes reais nem ao arquivo da internet."""
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from observatorio.coleta.fontes import AUniao, Wayback
from observatorio.gerencias.gediv import processo
from observatorio.nucleo import banco as B
from observatorio.operacao import atualizacao, ciclo, cobertura
from observatorio.painel import indicadores
from observatorio.publicacao import site
from observatorio.revisao import servico
from tests import textos_doe as T
from tests.apoio import FonteLocal, Servidor, pdf_sintetico
from tests.test_painel import JUST, REVISOR, Base, carregar

NODE = shutil.which("node")
CONSULTAS = [{}, {"eixo": "PROGRESSAO"}, {"eixo": "TEMPO_SERVICO"}, {"modalidade": "HORIZONTAL"}, {"modalidade": "VERTICAL", "vinculo": "NAO_EXPRESSO"},
             {"grupo": "GAJ,MAG"}, {"grupo": "NAO_INFORMADO"}, {"subcategoria": "TS-01,TS-05"}, {"resultado": "INDEFERIDO"}, {"condicao": "NAO_INFORMADA"},
             {"inicio": "2026-10-15", "fim": "2026-10-15"}, {"inicio": "2026-10-09", "fim": "2026-10-09"}, {"cartao": "processos"},
             {"cartao": "deferidos"}, {"cartao": "indeferidos"}, {"cartao": "refeitos"}, {"cartao": "sem_efeito"}, {"tema": "ABONO_PERMANENCIA"},
             {"tema": "ABONO_PERMANENCIA", "cartao": "deferidos"}, {"eixo": "INVENTADO", "tema": "X", "cartao": "y"},
             {"eixo": "PROGRESSAO", "modalidade": "HORIZONTAL", "grupo": "MAG", "resultado": "INDEFERIDO", "inicio": "2026-01-01"}]


class BaseConferida(Base):
    def setUp(self):
        super().setUp()
        carregar(self.banco, "a", "2026-10-09", "\n".join([T.ANOTACAO, T.HORIZONTAL_GAJ, T.VERTICAL_SEM_GEDIV, T.INDEFERIDA_MAG, T.ABONO]),
                 "https://auniao.pb.gov.br/servicos/doe/2026/outubro/diario-oficial-09-10-2026-portal.pdf")
        carregar(self.banco, "b", "2026-10-15", "\n".join([T.PORTARIA_SEM_EFEITO, T.REPUBLICACAO, T.LICENCA_ESPECIAL, T.DESISTENCIA]))
        processo.classificar_pendentes(self.banco)
        for ato in self.banco.con.execute("SELECT id, vinculo, numero FROM ato WHERE tipo = 'RESENHA' AND natureza = 'ORIGINAL' AND numero <> '906/2026'").fetchall():
            servico.revisar_ato(self.banco, ato["id"], servico.CONFERIR, REVISOR, JUST, True, ato["vinculo"] != "EXPRESSO")   # a 906 fica pendente
        for evento in self.banco.con.execute("SELECT id FROM evento WHERE estado = 'SUGERIDO'").fetchall():
            servico.revisar_evento(self.banco, evento["id"], servico.VINCULAR, REVISOR, JUST, None, True)


class TesteSitePublico(BaseConferida):
    def test_arquivo_publico_so_tem_conferidos_e_nenhum_dado_individual(self):
        dados = site.dados_publicos(self.banco)
        texto = json.dumps(dados, ensure_ascii=False)
        for proibido in ("PESSOA FICTICIA", "SAD-PSE", "9000001", "900003-8", "SEC.EST", "POLICIAL PENAL", REVISOR):
            self.assertNotIn(proibido, texto)
        self.assertEqual(len(dados["linhas"]), self.banco.con.execute("SELECT COUNT(*) FROM decisao WHERE validacao = 'CONFERIDO'").fetchone()[0])
        self.assertNotIn("906/2026", {l["r"] for l in dados["linhas"]})          # pendente não é publicado
        self.assertEqual({l["t"] for l in dados["linhas"] if l["e"] is None}, {"ABONO_PERMANENCIA"})
        self.assertTrue(all(isinstance(l["p"], int) for l in dados["linhas"]))    # processo vira número de ordem
        site.verificar_sem_dados_pessoais(dados, self.banco)

    def test_barreira_recusa_publicar_se_um_valor_individual_vazar(self):
        dados = site.dados_publicos(self.banco)
        dados["linhas"][0]["obs"] = "PESSOA FICTICIA UM"
        with self.assertRaises(RuntimeError):
            site.verificar_sem_dados_pessoais(dados, self.banco)
        dados = site.dados_publicos(self.banco)
        dados["linhas"][0]["servidor"] = "x"
        with self.assertRaises(RuntimeError):
            site.verificar_sem_dados_pessoais(dados, self.banco)

    def test_exportacao_gera_site_completo_e_autocontido(self):
        destino = self.pasta / "site"
        resumo = site.exportar(self.banco, destino, cobertura.relatorio(self.banco, date(2026, 10, 1), date(2026, 10, 31)))
        self.assertEqual(sorted(p.name for p in destino.iterdir()),
                         [".nojekyll", "app.js", "cobertura.md", "dados.json", "estilo.css", "index.html", "logo.png", "modo-estatico.js"])
        pagina = (destino / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("/estatico/", pagina)
        self.assertNotIn("http://", pagina.replace("http://www.w3.org", ""))      # nenhum recurso externo
        self.assertIn('<script src="modo-estatico.js"></script>', pagina)
        self.assertIn("Consulta pública", pagina)
        self.assertEqual(resumo["decisoes_conferidas_publicadas"], len(json.loads((destino / "dados.json").read_text(encoding="utf-8"))["linhas"]))
        self.assertFalse(json.loads((destino / "dados.json").read_text(encoding="utf-8"))["historico"]["historico_completo"])

    @unittest.skipUnless(NODE, "requer Node.js para executar a projeção do site estático")
    def test_site_estatico_calcula_exatamente_o_que_a_api_publica_entrega(self):
        dados = site.dados_publicos(self.banco)
        roteiro = ("const {painel} = require(process.argv[1]); const fs = require('fs');"
                   "const e = JSON.parse(fs.readFileSync(0, 'utf8'));"
                   "console.log(JSON.stringify(e.consultas.map(c => painel(e.dados, c))));")
        modulo = str(site.ESTATICO / "modo-estatico.js")
        saida = subprocess.run([NODE, "-e", roteiro, modulo], input=json.dumps({"dados": dados, "consultas": CONSULTAS}),
                               capture_output=True, text=True, check=True).stdout
        for consulta, js in zip(CONSULTAS, json.loads(saida)):
            with self.subTest(consulta=consulta):
                py = indicadores.painel(self.banco, consulta, indicadores.PUBLICO)
                self.assertEqual(js["indicadores"], py["indicadores"])
                self.assertEqual(js["series"], py["series"])
                self.assertEqual(js["apoio"], py["apoio"])
                self.assertEqual(js["meta"]["universo"], py["meta"]["universo"])
                self.assertEqual(js["meta"]["filtros"], py["meta"]["filtros"])
                limpar = lambda r: {k: v for k, v in r.items() if k != "ato_id"}
                self.assertEqual([limpar(r) for r in js["resenhas"]], [limpar(r) for r in py["resenhas"]])
                self.assertEqual([(e["tipo"], e["data_publicacao"], e["estado"]) for e in js["eventos"]],
                                 [(e["tipo"], e["data_publicacao"], e["estado"]) for e in py["eventos"]])
        self.assertEqual(json.loads(saida)[0]["indicadores"]["decisoes"], 8)          # o cenário tem dados de fato


class TesteCobertura(Base):
    def test_base_vazia_nao_e_declarada_completa_nem_sem_publicacao(self):
        r = cobertura.relatorio(self.banco, date(2025, 1, 1), date(2025, 3, 31))
        self.assertEqual((r["historico_completo"], r["resumo"]["meses_nao_iniciados"], r["parecer"]["situacao"]), (False, 3, "SEM_COBERTURA_AUTOMATICA"))
        self.assertIn("não é declarado completo", cobertura.em_markdown(r))

    def test_mes_com_listagem_inacessivel_e_lacuna_e_mes_manual_e_parcial(self):
        self.banco.registrar_varredura("auniao", 2025, 1, None, "CONEXAO: sem resposta")
        self.banco.registrar_varredura("cge", 2025, 1, None, "CONEXAO: sem resposta")
        carregar(self.banco, "a", "2025-02-05", T.ANOTACAO)
        r = cobertura.relatorio(self.banco, date(2025, 1, 1), date(2025, 3, 31))
        self.assertEqual([m["situacao"] for m in r["meses"]], ["LACUNA_SEM_ACESSO", "PARCIAL", "NAO_INICIADO"])
        self.assertEqual((r["meses"][1]["manuais"], r["meses"][1]["lidas"], r["resumo"]["edicao_mais_recente"]), (1, 1, "2025-02-05"))
        self.assertNotIn("PESSOA", json.dumps(r, ensure_ascii=False))


class TesteContingenciaEDesistencia(unittest.TestCase):
    def setUp(self):
        self.s = Servidor()
        self.addCleanup(self.s.encerrar)
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)

    def test_indice_do_arquivo_e_lido_e_a_copia_mais_recente_de_cada_edicao_e_escolhida(self):
        w = Wayback()
        self.assertIn("url=auniao.pb.gov.br/servicos/doe/2025-1/marco/*", w.url_mes(2025, 3))
        indice = json.dumps([["timestamp", "original", "mimetype", "statuscode", "digest"],
                             ["20250310120000", "https://auniao.pb.gov.br/servicos/doe/2025-1/marco/diario-oficial-07-03-2025-portal.pdf", "application/pdf", "200", "A"],
                             ["20250401120000", "https://auniao.pb.gov.br/servicos/doe/2025-1/marco/diario-oficial-07-03-2025-portal.pdf/@@download/file", "application/pdf", "200", "A"],
                             ["20250311120000", "http://www.auniao.pb.gov.br/servicos/doe/2025-1/marco/diario-oficial-08-03-2025-portal-1.pdf", "application/pdf", "200", "B"],
                             ["20250311120000", "https://auniao.pb.gov.br/servicos/doe/2025-1/marco", "text/html", "200", "C"]])
        itens, paginas = w.extrair(indice, w.url_mes(2025, 3))
        self.assertEqual(paginas, [])
        self.assertEqual(sorted((i.data.isoformat(), i.ordem, i.fonte, i.url) for i in itens), [
            ("2025-03-07", 0, "wayback", "https://web.archive.org/web/20250401120000id_/https://auniao.pb.gov.br/servicos/doe/2025-1/marco/diario-oficial-07-03-2025-portal.pdf"),
            ("2025-03-08", 1, "wayback", "https://web.archive.org/web/20250311120000id_/https://auniao.pb.gov.br/servicos/doe/2025-1/marco/diario-oficial-08-03-2025-portal-1.pdf")])
        self.assertEqual(Wayback.endereco_oficial(itens[0].url)[:24], "https://auniao.pb.gov.br")
        self.assertEqual(w.extrair("", "x"), ([], []))
        with self.assertRaises(ValueError):
            w.extrair("<html>pagina de erro</html>", "x")

    def rodar(self, fontes, **extras):
        return atualizacao.atualizar(self.pasta, date(2025, 1, 1), date(2025, 6, 30), fontes=fontes, politica=self.s.politica(),
                                     dormir=lambda s: None, pausa_entre_lotes=0, ler_e_classificar=False, **extras)

    def test_fonte_sem_conexao_e_abandonada_apos_tres_falhas_seguidas(self):
        fechado = FonteLocal(AUniao(), self.s)
        fechado.url_mes = lambda ano, mes: f"http://127.0.0.1:9/servicos/doe/{ano}/{mes}"       # porta sem serviço: conexão recusada
        fechado.servidores = frozenset({"127.0.0.1:9"})
        r = self.rodar([fechado])
        parte = r["fontes"]["auniao"]
        self.assertEqual((parte["situacao"], parte["meses_com_erro"], parte["meses_nao_tentados"], parte["varredura_interrompida"], r["veredito"]),
                         ("SEM_ACESSO", 3, 3, True, "SEM_ACESSO_AS_FONTES"))
        banco = B.Banco(self.pasta / "observatorio.sqlite3")
        self.addCleanup(banco.fechar)
        self.assertEqual(len(banco.varreduras()), 3)                    # só o que foi tentado fica registrado como erro
        meses = cobertura.relatorio(banco, date(2025, 1, 1), date(2025, 6, 30))["meses"]
        self.assertEqual([m["situacao"] for m in meses], ["NAO_INICIADO"] * 3 + ["LACUNA_SEM_ACESSO"] * 3)

    def test_contingencia_so_entra_quando_nenhuma_fonte_oficial_responde_e_fica_marcada(self):
        oficial = FonteLocal(AUniao(), self.s)                           # nenhuma rota oficial publicada: 404 em tudo
        reserva = Wayback(base=self.s.base, oficial=AUniao())
        reserva.servidores = frozenset({self.s.endereco})
        for mes, nome in ((5, "maio"), (6, "junho")):
            linhas = [["timestamp", "original", "mimetype", "statuscode", "digest"]]
            for dia in (5, 6, 7):
                original = f"https://auniao.pb.gov.br/servicos/doe/2025-1/{nome}/diario-oficial-{dia:02d}-{mes:02d}-2025-portal.pdf"
                linhas.append(["20250801000000", original, "application/pdf", "200", f"{mes}{dia}"])
                self.s.rotas[f"/web/20250801000000id_/{original}"] = (200, "application/pdf", pdf_sintetico(f"w{mes}-{dia}"))
            consulta = reserva.url_mes(2025, mes).replace(self.s.base, "")
            self.s.rotas[consulta] = (200, "application/json", json.dumps(linhas).encode())
        sem = self.rodar([oficial])
        self.assertEqual((sem["veredito"], sem["contingencia_usada"], list(sem["fontes"])), ("SEM_ACESSO_AS_FONTES", False, ["auniao"]))
        com = self.rodar([oficial], contingencia=reserva)
        self.assertEqual((com["contingencia_usada"], com["fontes"]["wayback"]["situacao"], com["veredito"]), (True, "VALIDADA", "SOMENTE_COPIAS_ARQUIVADAS"))
        self.assertEqual(com["fontes"]["wayback"]["lotes"][0]["tentados"], 5)
        banco = B.Banco(self.pasta / "observatorio.sqlite3")
        self.addCleanup(banco.fechar)
        arquivo = banco.arquivos()[0]["sha256"]
        self.assertTrue(banco.so_copia_arquivada(arquivo))
        r = cobertura.relatorio(banco, date(2025, 1, 1), date(2025, 6, 30))
        self.assertEqual((r["resumo"]["edicoes_so_de_copia_arquivada"], r["meses"][4]["situacao"], r["historico_completo"]), (5, "PARCIAL", False))

    def test_ciclo_grava_relatorio_e_site_mesmo_sem_acesso(self):
        oficial = FonteLocal(AUniao(), self.s)
        r = ciclo.executar(self.pasta, date(2025, 1, 1), fontes=[oficial], politica=self.s.politica(), dormir=lambda s: None,
                           fim=date(2025, 2, 28), pasta_site=self.pasta / "site", pasta_relatorio=self.pasta / "rel")
        self.assertEqual((r["veredito"], r["site"]["decisoes_conferidas_publicadas"], r["cobertura"]["historico_completo"]), ("SEM_ACESSO_AS_FONTES", 0, False))
        self.assertTrue((self.pasta / "site" / "index.html").is_file() and (self.pasta / "rel" / "cobertura.md").is_file())
        publico = json.loads((self.pasta / "site" / "dados.json").read_text(encoding="utf-8"))
        self.assertEqual(publico["cobertura"]["ultima_execucao_da_rotina"]["veredito"], "SEM_ACESSO_AS_FONTES")


if __name__ == "__main__":
    unittest.main()


class TesteBarreiraDaDistribuicao(unittest.TestCase):
    def setUp(self):
        import importlib.util
        caminho = Path(__file__).resolve().parents[1] / "implantacao" / "scripts" / "verificar_distribuicao.py"
        if not caminho.is_file():
            self.skipTest("script de verificação ausente")
        spec = importlib.util.spec_from_file_location("verificar_distribuicao", caminho)
        self.modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.modulo)

    def test_arvore_atual_nao_tem_nada_que_nao_deva_ser_publico(self):
        self.assertEqual(self.modulo.verificar(Path(__file__).resolve().parents[1]), [])

    def test_barreira_detecta_o_que_deve_detectar(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            raiz = Path(pasta)
            (raiz / "ok.md").write_text("processo sintético SAD-PSE-2026/90001 de PESSOA FICTICIA", encoding="utf-8")
            (raiz / "a.md").write_text("contato: fulano.exemplo@" + "gmail.com", encoding="utf-8")
            (raiz / "b.md").write_text("processo SAD-PSE-2026/" + "23456 de alguém", encoding="utf-8")
            (raiz / "c.md").write_text("CPF 123.456." + "789-01", encoding="utf-8")
            (raiz / "d.md").write_text("https://drive.google.com/drive/folders/" + "A" * 28, encoding="utf-8")
            (raiz / "banco.sqlite3").write_bytes(b"x")
            (raiz / "diario.pdf").write_bytes(b"%PDF-")
            achados = sorted(a.split(":")[0] for a in self.modulo.verificar(raiz))
            self.assertEqual(achados, ["a.md", "b.md", "banco.sqlite3", "c.md", "d.md", "diario.pdf"])
