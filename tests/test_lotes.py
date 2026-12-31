"""Testes dos lotes e do dicionário, com textos inventados."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import _dicionario  # noqa: E402
import preparar_lotes  # noqa: E402


def rodar(*args):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
        codigo = preparar_lotes.main([str(a) for a in args])
    return codigo, saida.getvalue()


def ler(caminho):
    return json.loads(caminho.read_text(encoding="utf-8"))


class Lotes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.textos = self.d / "textos.jsonl"
        falas = [("a", "Break a leg, Zuleide!", "s1"), ("b", "Blue teapot.", "s1"), ("c", "", "s1"),
                 ("d", "The moon owes me money.", "s2"), ("e", "Blue teapot.", "s2")]
        self.textos.write_text("\n".join(json.dumps({"chave": i, "fala": t, "cena": c, "quem": "nó"})
                                         for i, t, c in falas), encoding="utf-8")
        self.pasta = self.d / "lotes"

    def preparar(self, *extra):
        return rodar("preparar", "--textos", self.textos, "--pasta", self.pasta, "--idioma", "pt-BR",
                     "--campo-id", "chave", "--campo-texto", "fala", "--cena", "cena", *extra)

    def lotes(self):
        return [ler(a) for a in sorted((self.pasta / "lotes").glob("*.json"))]

    def test_junta_repetidos_divide_e_filtra_dicionario(self):
        self.assertEqual(self.preparar("--letras-por-lote", 35)[0], 0)
        lotes = self.lotes()
        self.assertEqual([i["texto"] for x in lotes for i in x["itens"]],
                         ["Break a leg, Zuleide!", "Blue teapot.", "The moon owes me money."])
        self.assertEqual(len(lotes), 2)
        self.assertEqual(lotes[0]["itens"][1]["vezes"], 2)
        self.assertEqual(lotes[0]["itens"][0]["quem"], "nó")
        self.assertEqual([v["expressao"] for v in lotes[0]["dicionario"]], ["break a leg"])
        self.assertEqual(lotes[1]["dicionario"], [])
        self.assertIn("antes", lotes[1])

    def test_retoma_junta_e_avisa_o_que_falta(self):
        self.preparar()
        ids = [i["id"] for i in self.lotes()[0]["itens"]]
        feito = self.pasta / "traduzidos" / "lote-0001.json"
        feito.write_text(json.dumps({ids[0]: "Arrasa!", ids[1]: {"texto": "Blue teapot.", "manter": True},
                                     ids[2]: {"marca": "piada"}}), encoding="utf-8")
        saida = self.d / "pronto.json"
        codigo, texto = rodar("juntar", "--pasta", self.pasta, "--saida", saida)
        self.assertEqual(codigo, 1)
        self.assertIn("Esperando decisão: 1", texto)
        _, texto = self.preparar()  # retomar não perde o que já foi feito
        self.assertIn("2 de 3", texto)
        (self.pasta / "traduzidos" / "decisoes.json").write_text(
            json.dumps({ids[2]: "A lua me deve."}), encoding="utf-8")
        self.assertEqual(rodar("juntar", "--pasta", self.pasta, "--saida", saida)[0], 0)
        self.assertEqual(list(ler(saida)), ["a", "b", "c", "d", "e"])
        self.assertEqual(ler(saida)["e"], "Blue teapot.")
        self.assertEqual(ler(self.d / "pronto.manter.json"), ["b", "e"])

    def test_dicionario_local_vence(self):
        self.pasta.mkdir()
        verbete = {"expressao": "Break a Leg", "sentido": "s", "contexto": "c", "manter_original": "nunca",
                   "opcoes": [{"texto": "Meu termo", "quando": "sempre"}]}
        (self.pasta / "dicionario.json").write_text(
            json.dumps({"origem": "en", "idioma": "pt-BR", "verbetes": [verbete]}), encoding="utf-8")
        self.preparar()
        self.assertEqual(self.lotes()[0]["dicionario"][0]["opcoes"][0]["texto"], "Meu termo")

    def test_dicionarios_do_plugin_e_formato_errado(self):
        arquivos = list(_dicionario.GERAL.glob("*.json"))
        self.assertTrue(arquivos)
        for a in arquivos:
            self.assertEqual(rodar("conferir-dicionario", a)[0], 0, a.name)
        ruim = self.d / "ruim.json"
        ruim.write_text('{"origem": "en", "idioma": "pt-BR", "verbetes": [{"expressao": "x"}]}', encoding="utf-8")
        self.assertEqual(rodar("conferir-dicionario", ruim)[0], 1)

    def test_recusa_pasta_dentro_do_plugin(self):
        self.pasta = RAIZ / "nao-criar"
        self.assertEqual(self.preparar()[0], 1)
        self.assertFalse(self.pasta.exists())


if __name__ == "__main__":
    unittest.main()
