"""Testes do validador, com textos inventados."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validar_traducao  # noqa: E402


class Validar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def arquivo(self, nome, dados):
        (self.d / nome).write_text(json.dumps(dados), encoding="utf-8")
        return str(self.d / nome)

    def rodar(self, original, traducao, *extra):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            codigo = validar_traducao.main(["--original", self.arquivo("o.json", original), "--traducao",
                                            self.arquivo("t.json", traducao), "--idioma", "pt-BR", *extra])
        return codigo, saida.getvalue()

    def test_tudo_certo(self):
        codigo, texto = self.rodar({"a": "Hi [name], {b}%d{/b} geese\\n", "b": "100% sure"},
                                   {"a": "Oi [name], {b}%d{/b} gansos\\n", "b": "100% certo"})
        self.assertEqual((codigo, "Erros: 0" in texto, "Avisos: 0" in texto), (0, True, True), texto)

    def test_marca_de_contexto_nao_se_repete(self):
        codigo, texto = self.rodar({"a": "May{#month}"}, {"a": "Maio"})
        self.assertEqual(codigo, 0, texto)

    def test_erros(self):
        for o, t, tipo in (("Oi [x]", "Oi [y]", "variáveis"), ("%s e %s", "%s", "variáveis"),
                           ("a\\nb", "a b", "variáveis"), ("{i}a{/i}", "{i}a", "variáveis"), ("Oi", "  ", "vazio")):
            codigo, texto = self.rodar({"a": o}, {"a": t})
            self.assertEqual(codigo, 1, texto)
            self.assertIn(tipo, texto)
        codigo, texto = self.rodar({"a": "um", "b": "dois"}, {"a": "one", "c": "x"})
        self.assertEqual(codigo, 1)
        self.assertIn("id faltando", texto)
        self.assertIn("id a mais", texto)

    def test_limite_caracteres_e_padrao_extra(self):
        original = [{"id": "a", "texto": "Go", "limite": 3}]
        codigo, texto = self.rodar(original, {"a": "Vá já"}, "--codificacao", "ascii")
        self.assertEqual(codigo, 1)
        self.assertIn("5 de 3", texto)
        self.assertIn("U+00E1", texto)
        permitidos = self.d / "ok.txt"
        permitidos.write_text("Vai", encoding="utf-8")
        self.assertEqual(self.rodar({"a": "Go"}, {"a": "Vai!"}, "--permitidos", str(permitidos))[0], 1)
        self.assertEqual(self.rodar({"a": "<p> Go"}, {"a": "Vai"}, "--padrao", "<[^>]+>")[0], 1)

    def test_avisos_nao_mudam_a_saida(self):
        codigo, texto = self.rodar({"a": "Teapot", "b": "Teapot", "c": "Oi\nnós", "d": "Run"},
                                   {"a": "Teapot", "b": "Teapot", "c": "Oi nós", "d": "Saia correndo daqui"},
                                   "--manter", self.arquivo("m.json", ["b"]))
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Avisos: 3", texto)

    def test_pares_dentro_de_uma_lista(self):
        arquivo = self.arquivo("p.json", {"textos": [{"original": "Save {0}", "novo": "Salvar"}]})
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = validar_traducao.main(["--pares", arquivo, "--lista", "textos",
                                            "--campo-traducao", "novo", "--idioma", "pt-BR"])
        self.assertEqual(codigo, 1)
        self.assertIn("'{0}'", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
