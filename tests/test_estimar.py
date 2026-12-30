"""Estimativa de tokens, com textos inventados."""

import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import estimar_tokens as et  # noqa: E402


class Estimativa(unittest.TestCase):
    def setUp(self):
        self.s = json.loads(et.SUPOSICOES.read_text(encoding="utf-8"))

    def test_repetidos_contam_uma_vez(self):
        c = et.contar(["Open door", "Open door", "Bye"])
        self.assertEqual((c["textos"], c["repetidos"], c["unicos"], c["letras"]), (3, 1, 2, 12))

    def test_faixa(self):
        for perfil in self.s["perfis"]:
            e = et.estimar(50000, 1000, "en", "pt-BR", perfil, self.s)
            for minimo, maximo in e.values():
                self.assertTrue(0 < minimo < maximo)

    def test_piloto(self):
        minimo, maximo = et.janelas(110000, 10000, 5)  # resto: 10 pilotos de 5 pontos
        self.assertAlmostEqual(minimo, 0.375)
        self.assertAlmostEqual(maximo, 0.625)


if __name__ == "__main__":
    unittest.main()
