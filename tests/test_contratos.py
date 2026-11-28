"""O Painel entende as rotas do Dossiê e do IG Intel no formato combinado (spec 016, item 4). Dados inventados.

tests/contratos/ tem cópias iguais aos contratos que o Dossiê e o IG Intel publicam em docs/contratos/
(saude.v1.json é o mesmo arquivo nos dois). Para cada rota:
o exemplo cumpre o contrato; a versão do contrato é uma que o leitor do Painel aceita; o leitor só exige campos que
o contrato garante; e o leitor de verdade entende o exemplo. Mudou o formato no Dossiê: atualize a cópia e o exemplo.
O script scripts/conferir_contratos.py confere as rotas reais no PC contra as mesmas cópias.
"""
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "tests"))
import contrato  # noqa: E402
import estoque_central  # noqa: E402
import instagram_estoque  # noqa: E402
import saude_geral  # noqa: E402
import vendas_rm  # noqa: E402
from conftest import carregar  # noqa: E402

EXEMPLOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contratos", "exemplos")


def exemplo(nome):
    with open(os.path.join(EXEMPLOS, nome), encoding="utf-8") as f:
        return json.load(f)


def resposta(dados):
    return io.BytesIO(json.dumps(dados).encode("utf-8"))


class ExemplosTests(unittest.TestCase):
    def test_cada_exemplo_cumpre_o_seu_contrato(self):
        for nome in ("estoque.v2.json", "estoque-historico.v1.json", "vendas-rm.v1.json", "inbox-respostas.v1.json",
                     "stock-vehicles.v1.json", "saude.v1.json"):
            with self.subTest(nome):
                self.assertEqual(contrato.validar(exemplo(nome), contrato.carregar(nome)), [])


class EstoqueTests(unittest.TestCase):
    def setUp(self):
        self.esquema = contrato.carregar("estoque.v2.json")

    def test_versao_do_contrato_e_aceita_pelo_leitor(self):
        self.assertIn(self.esquema["x-versao"], estoque_central.VERSOES_ACEITAS)

    def test_leitor_so_exige_campos_garantidos(self):
        self.assertLessEqual(set(estoque_central.CHAVES_RETRATO), set(self.esquema["required"]))

    def test_leitor_entende_o_exemplo(self):
        with patch.object(estoque_central.urllib.request, "urlopen", return_value=resposta(exemplo("estoque.v2.json"))):
            dados = estoque_central.retrato_api()
        self.assertEqual(dados["motos"][0]["codigo"], "MR29001")


class HistoricoTests(unittest.TestCase):
    def test_versao_do_contrato_e_aceita_pelo_leitor(self):
        self.assertIn(contrato.carregar("estoque-historico.v1.json")["x-versao"], estoque_central.VERSOES_HISTORICO)

    def test_leitor_exige_primeira_vez_e_o_contrato_garante(self):
        campos = contrato.carregar("estoque-historico.v1.json")["properties"]["motos"]["additionalProperties"]["required"]
        self.assertIn("primeira_vez", campos)

    def test_leitor_entende_o_exemplo(self):
        with patch.object(estoque_central.urllib.request, "urlopen",
                          return_value=resposta(exemplo("estoque-historico.v1.json"))):
            dados = estoque_central.historico_api()
        self.assertEqual(len(dados["motos"]), 1)


class VendasRmTests(unittest.TestCase):
    def test_versao_do_contrato_e_a_do_leitor(self):
        self.assertEqual(contrato.carregar("vendas-rm.v1.json")["x-versao"], vendas_rm.VERSAO_DOSSIE)

    def test_leitor_entende_o_exemplo(self):
        vendas, com_impressao = vendas_rm.ler_do_dossie(abrir=lambda url: resposta(exemplo("vendas-rm.v1.json")))
        self.assertTrue(com_impressao)
        venda, = vendas
        self.assertEqual((venda["data"], venda["codigo"], venda["tel"]), ("2026-10-20", "MR29000", "0123456789abcdef01234567"))


class InstagramEstoqueTests(unittest.TestCase):
    """GET /api/stock/vehicles do IG Intel: o card de cada moto no estoque."""

    def test_leitor_so_usa_campos_garantidos(self):
        campos = set(contrato.carregar("stock-vehicles.v1.json")["properties"]["items"]["items"]["required"])
        self.assertLessEqual({"code", "best_post", "last_post_day", "days_without_post", "views", "reach", "posts", "ad_url"},
                             campos)

    def test_leitor_entende_o_exemplo(self):
        dados = instagram_estoque.normalizar(exemplo("stock-vehicles.v1.json"))
        moto = dados["motos"]["MR29001"]
        self.assertEqual((moto["posts"], moto["views"], moto["melhor_post"]), (2, 1500, "https://www.instagram.com/p/TESTE123/"))
        self.assertEqual(dados["estoque_lido_em"], "2026-11-03T12:00:00Z")


class RespostasInstagramTests(unittest.TestCase):
    """GET /api/inbox/respostas do IG Intel: as respostas dadas pelo app do Instagram, lidas pelo 00s_sellflux."""

    def setUp(self):
        self.sellflux = carregar(os.path.join(BASE, "scripts", "00s_sellflux.py"), "sellflux_contrato")

    def test_leitor_exige_o_que_o_contrato_garante(self):
        campos = contrato.carregar("inbox-respostas.v1.json")["properties"]["items"]["items"]["required"]
        self.assertLessEqual({"id", "participant_id", "created_at", "text", "attachments"}, set(campos))

    def test_leitor_entende_o_exemplo(self):
        from datetime import date
        cliente = self.sellflux.ClienteIgIntel("token-de-teste", "http://127.0.0.1:1/api",
                                               abrir=lambda req, timeout: resposta(exemplo("inbox-respostas.v1.json")))
        corpo = cliente.respostas(date(2026, 11, 1))
        self.assertEqual([i["id"] for i in corpo["items"]], ["msg-teste-1"])


class SaudeTests(unittest.TestCase):
    """GET /api/saude do Dossiê e do IG Intel: a tela de Saúde do Painel (saude_geral.py)."""

    def test_versao_do_contrato_e_a_do_leitor(self):
        self.assertEqual(contrato.carregar("saude.v1.json")["x-versao"], saude_geral.VERSAO)

    def test_leitor_entende_o_exemplo(self):
        limpo = saude_geral.limpar(exemplo("saude.v1.json"), "dossie")
        self.assertEqual([f["fonte"] for f in limpo["fontes"]], ["rodada", "revendamais", "fila"])
        self.assertEqual(contrato.validar(limpo, contrato.carregar("saude.v1.json")), [])


class ScriptTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, os.path.join(BASE, "scripts"))
        import conferir_contratos
        self.script = conferir_contratos

    def test_rota_fora_do_ar_vira_problema_sem_excecao(self):
        def cai(url):
            raise OSError("recusado")
        self.assertEqual(self.script.conferir("http://127.0.0.1:1/api/estoque", "estoque.v2.json", abrir=cai),
                         ["não respondeu (OSError)"])

    def test_problema_mostra_o_caminho_e_nunca_o_valor(self):
        dados = exemplo("vendas-rm.v1.json")
        dados["vendas"][0]["placa"] = "TST0A00"
        problemas = self.script.conferir("x", "vendas-rm.v1.json", abrir=lambda url: resposta(dados))
        self.assertTrue(problemas)
        self.assertFalse(any("TST0A00" in p for p in problemas), problemas)


class CopiasTests(unittest.TestCase):
    def test_toda_copia_tem_exemplo_versao_e_proibidos(self):
        for nome in sorted(os.listdir(contrato.PASTA)):
            if not nome.endswith(".json"):
                continue
            with self.subTest(nome):
                esquema = contrato.carregar(nome)
                self.assertTrue(os.path.exists(os.path.join(EXEMPLOS, nome)), "falta o exemplo")
                self.assertTrue(nome.endswith(f".v{esquema['x-versao']}.json"))
                self.assertIn("rm_id", esquema["x-proibidos"])


if __name__ == "__main__":
    unittest.main()
