"""Painel diário: planejamento, parcial mensal sem dados pessoais e consolidação."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from observatorio.gerencias.gediv import catalogo as C
from observatorio.operacao import aquisicao, demonstracao, painel_diario as P
from observatorio.painel import publicacao


def _resumo_falso():
    return {"fontes": {"manual": {"robots": "PERMITIDO", "varreduras": [{"ano": 2026, "mes": 10, "listadas": 3, "novas": 3}],
                                  "downloads": {"BAIXADA": 3}, "suspensa": None}}}


class PainelDiario(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dados = Path(cls.tmp.name) / "dados"
        demonstracao.criar(cls.dados, conferir=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def parcial(self):
        with mock.patch.object(aquisicao, "coletar", return_value=_resumo_falso()):
            return P.processar_mes("2026-10", self.dados, "manual", date(2026, 11, 1))

    def test_parcial_tem_edicoes_projecao_e_nenhum_dado_individual(self):
        p = self.parcial()
        self.assertEqual(p["situacao"], "COMPLETO", p["erros"])
        self.assertEqual(len(p["edicoes"]), 3)
        self.assertTrue(all(e["sha256"] and e["leitura"] == "LIDA" for e in p["edicoes"]))
        self.assertTrue(any(e["tem_ato_gediv"] for e in p["edicoes"]))
        self.assertTrue(p["projecao"]["celulas"])
        texto = json.dumps(p, ensure_ascii=False)
        self.assertNotRegex(texto, r"SAD-PSE|\d{3}\.\d{3}-\d")

    def test_planejar_refaz_so_o_necessario(self):
        with tempfile.TemporaryDirectory() as d:
            hoje = date(2026, 12, 3)
            plano = P.planejar(d, hoje)
            self.assertEqual(plano["meses"][0], "2025-01")
            self.assertEqual(len(plano["meses"]), 24)
            for mes in P.meses_do_periodo(date(2025, 1, 1), hoje):
                (Path(d) / f"{mes}.json").write_text(json.dumps(
                    {"esquema": 1, "mes": mes, "versao_regras": C.VERSAO_REGRAS, "situacao": "COMPLETO"}), encoding="utf-8")
            plano = P.planejar(d, hoje)
            self.assertEqual(plano["meses"], ["2026-11", "2026-12"])  # só os recentes
            (Path(d) / "2025-03.json").write_text(json.dumps(
                {"esquema": 1, "mes": "2025-03", "versao_regras": C.VERSAO_REGRAS, "situacao": "SEM_ACESSO"}), encoding="utf-8")
            self.assertIn("2025-03", P.planejar(d, hoje)["meses"])
            self.assertEqual(len(P.planejar(d, hoje, forcar=True)["meses"]), 24)

    def test_consolidar_valida_e_nunca_declara_historico_completo(self):
        p = self.parcial()
        with tempfile.TemporaryDirectory() as d:
            partes = Path(d) / "partes"
            partes.mkdir()
            (partes / "2026-10.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
            r = P.consolidar(partes, Path(d) / "dados.json", Path(d) / "cob", date(2026, 11, 1))
            dados = json.loads((Path(d) / "dados.json").read_text(encoding="utf-8"))
            self.assertEqual(dados["schema_version"], 1)
            self.assertEqual(dados["cobertura"]["inicio_historico"], "2025-01-01")
            cob = json.loads((Path(d) / "cob" / "cobertura.json").read_text(encoding="utf-8"))
            self.assertFalse(cob["historico_completo"])
            self.assertEqual(cob["resumo"]["meses_completos"], 1)
            self.assertEqual(cob["resumo"]["meses_nao_processados"], 22)
            self.assertIn("fonte oficial", (Path(d) / "cob" / "cobertura.html").read_text(encoding="utf-8"))
            self.assertEqual(r["partes"], 1)

    def test_soma_de_faixas_e_multiplo_de_cinco(self):
        a = {"valor": None, "minimo": 5, "maximo": 9, "rotulo": "5–9", "protegido": True}
        b = {"valor": None, "minimo": 10, "maximo": 14, "rotulo": "10–14", "protegido": True}
        s = P._somar([a, b])
        self.assertEqual((s["minimo"], s["maximo"]), (15, 24))
        self.assertEqual(P._somar([{"valor": 0, "minimo": 0, "maximo": 0}] * 2)["valor"], 0)


if __name__ == "__main__":
    unittest.main()


class PdfComCriptografiaDeProprietario(unittest.TestCase):
    def test_pdf_criptografado_com_senha_vazia_e_verificado(self):
        import io
        from pypdf import PdfReader, PdfWriter
        from observatorio.nucleo import pdf as P
        from observatorio.operacao import sintetico as S
        bruto = S.diario(date(2026, 10, 2), 18685, [], None)
        w = PdfWriter(clone_from=PdfReader(io.BytesIO(bruto)))
        w.encrypt("", owner_password="dono", algorithm="AES-256")
        buf = io.BytesIO(); w.write(buf)
        laudo = P.verificar(buf.getvalue(), len(buf.getvalue()))
        self.assertTrue(laudo.valido, laudo.motivo)
        self.assertGreater(laudo.paginas, 0)


class PdfComSenhaDeAbertura(unittest.TestCase):
    def _pdf(self):
        import io
        from pypdf import PdfReader, PdfWriter
        from observatorio.operacao import demonstracao
        w = PdfWriter(clone_from=PdfReader(io.BytesIO(demonstracao.documentos()[0][1])))
        w.encrypt("senha-de-teste", algorithm="AES-128")
        b = io.BytesIO(); w.write(b)
        return b.getvalue()

    def test_sem_a_senha_vai_para_quarentena_e_com_ela_e_lido(self):
        import os
        from observatorio.nucleo import pdf as P
        dados = self._pdf()
        os.environ.pop("PAINEL_SENHA_PDF", None)
        laudo = P.verificar(dados, len(dados))
        self.assertFalse(laudo.valido)
        self.assertEqual(laudo.motivo, "PDF_PROTEGIDO_POR_SENHA")
        with mock.patch.dict(os.environ, {"PAINEL_SENHA_PDF": "senha-de-teste"}):
            self.assertTrue(P.verificar(dados, len(dados)).valido)
