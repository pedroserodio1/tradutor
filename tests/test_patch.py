"""Patch de ponta a ponta com arquivos inventados. Nenhum jogo é aberto."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
RPY = 'translate portuguese strings:\n    old "Start"\n    new "Começar"\n'
ORIGINAL = {
    "jogo.exe": b"MZ programa inventado",
    "dados.bin": b"cabecalho\n" + b"texto original inventado\n" * 200,
    "game/base.rpa": b"arquivo do motor",
    "salvos/um.sav": b"progresso",
}


def escrever(raiz: Path, arquivos: dict) -> None:
    for rel, dados in arquivos.items():
        (raiz / rel).parent.mkdir(parents=True, exist_ok=True)
        (raiz / rel).write_bytes(dados)


def foto(raiz: Path) -> dict:
    return {p.relative_to(raiz).as_posix(): p.read_bytes() for p in raiz.rglob("*") if p.is_file()}


def patch(*args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "patch.py"), *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode, r.stdout + r.stderr


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.original, self.traduzido, self.jogo = (self.tmp / n for n in ("original", "traduzido", "meu jogo"))
        escrever(self.original, ORIGINAL)
        escrever(self.jogo, ORIGINAL)
        escrever(self.traduzido, ORIGINAL)
        escrever(self.traduzido, {
            "dados.bin": ORIGINAL["dados.bin"].replace(b"texto original", b"um texto traduzido bem mais comprido"),
            "game/tl/portuguese/fala.rpy": RPY.encode("utf-8"),
            "salvos/um.sav": b"mudou ao jogar",
            "log.txt": b"registro do motor",
            "sobra.txt": b"fora da lista",
        })
        self.info = {"jogo": {"nome": "Jogo Inventado"}, "idioma": "pt-BR", "idioma_original": "en",
                     "ignorar": ["salvos", "*.log"], "incluir": ["dados.bin", "game/tl"]}

    def criar(self, saida="pacote", *extra, info=None):
        caminho = self.tmp / "info.json"
        caminho.write_text(json.dumps(info or self.info), encoding="utf-8")
        return patch("criar", "--original", self.original, "--traduzido", self.traduzido,
                     "--info", caminho, "--saida", self.tmp / saida, *extra)

    def pacote(self):
        codigo, texto = self.criar()
        self.assertEqual(codigo, 0, texto)
        return self.tmp / "pacote"


class Patch(Base):
    def test_ciclo_completo(self):
        pacote = self.pacote()
        ops = json.loads((pacote / "patch.json").read_text(encoding="utf-8"))["operacoes"]
        self.assertEqual(sorted(o["arquivo"] for o in ops), ["dados.bin", "game/tl/portuguese/fala.rpy"])
        self.assertIn("não aplicado", patch("verificar", "--jogo", self.jogo, "--patch", pacote)[1])
        codigo, texto = patch("aplicar", "--jogo", self.jogo, "--patch", pacote)
        self.assertEqual(codigo, 0, texto)
        self.assertEqual((self.jogo / "dados.bin").read_bytes(), (self.traduzido / "dados.bin").read_bytes())
        self.assertIn("Situação: aplicado", patch("verificar", "--jogo", self.jogo, "--patch", pacote)[1])
        self.assertTrue((self.jogo / ".tradutor-backup" / "registro.json").is_file())
        # o "jogo" compila o .rpy: desfazer precisa apagar também
        escrever(self.jogo, {"game/tl/portuguese/fala.rpyc": b"compilado"})
        codigo, texto = patch("desfazer", "--jogo", self.jogo)
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(foto(self.jogo), ORIGINAL)
        self.assertFalse((self.jogo / "game" / "tl").exists())

    def test_atualizar_troca_a_versao_antiga(self):
        self.assertEqual(patch("aplicar", "--jogo", self.jogo, "--patch", self.pacote())[0], 0)
        escrever(self.traduzido, {"dados.bin": b"segunda versao"})
        self.assertEqual(self.criar("pacote2")[0], 0)
        codigo, texto = patch("aplicar", "--jogo", self.jogo, "--patch", self.tmp / "pacote2")
        self.assertEqual(codigo, 0, texto)
        self.assertEqual((self.jogo / "dados.bin").read_bytes(), b"segunda versao")
        self.assertEqual(patch("desfazer", "--jogo", self.jogo)[0], 0)
        self.assertEqual(foto(self.jogo), ORIGINAL)

    def test_versao_diferente_nao_altera_nada(self):
        pacote = self.pacote()
        (self.jogo / "dados.bin").write_bytes(b"outra versao")
        antes = foto(self.jogo)
        codigo, texto = patch("aplicar", "--jogo", self.jogo, "--patch", pacote)
        self.assertEqual(codigo, 1, texto)
        self.assertEqual(foto(self.jogo), antes)

    def test_pacote_danificado_nao_altera_nada(self):
        pacote = self.pacote()
        sorted((pacote / "dados").iterdir())[-1].write_bytes(b"estragado")
        self.assertEqual(patch("aplicar", "--jogo", self.jogo, "--patch", pacote)[0], 1)
        self.assertEqual(foto(self.jogo), ORIGINAL)

    def test_caminho_com_ponto_ponto(self):
        pacote = self.pacote()
        dados = json.loads((pacote / "patch.json").read_text(encoding="utf-8"))
        dados["operacoes"][0]["arquivo"] = "../fora.txt"
        (pacote / "patch.json").write_text(json.dumps(dados), encoding="utf-8")
        codigo, texto = patch("aplicar", "--jogo", self.jogo, "--patch", pacote)
        self.assertEqual(codigo, 1, texto)
        self.assertFalse((self.tmp / "fora.txt").exists())
        self.assertEqual(foto(self.jogo), ORIGINAL)

    def test_anticheat_bloqueia(self):
        pacote = self.pacote()
        escrever(self.jogo, {"EasyAntiCheat/EasyAntiCheat_Setup.exe": b"x"})
        codigo, texto = patch("aplicar", "--jogo", self.jogo, "--patch", pacote)
        self.assertEqual(codigo, 3, texto)

    def test_rpy_com_codigo_e_recusado(self):
        escrever(self.traduzido, {"game/tl/portuguese/fala.rpy": b'init python:\n    import os\n'})
        codigo, texto = self.criar()
        self.assertEqual(codigo, 1, texto)
        self.assertFalse((self.tmp / "pacote").exists())


@unittest.skipUnless(os.name == "nt", "o instalador é só para Windows")
class Instalador(Base):
    def rodar(self, bat):
        r = subprocess.run(f'cmd /s /c ""{bat}" -Jogo "{self.jogo}" -Silencioso"', capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    def test_zip_instala_e_desinstala(self):
        codigo, texto = self.criar("envio.zip", "--distribuir")
        self.assertEqual(codigo, 0, texto)
        zipfile.ZipFile(self.tmp / "envio.zip").extractall(self.tmp / "amigo")
        instalar = next((self.tmp / "amigo").rglob("INSTALAR.bat"))
        codigo, texto = self.rodar(instalar)
        self.assertEqual(codigo, 0, texto)
        self.assertEqual((self.jogo / "dados.bin").read_bytes(), (self.traduzido / "dados.bin").read_bytes())
        escrever(self.jogo, {"game/tl/portuguese/fala.rpyc": b"compilado"})
        codigo, texto = self.rodar(instalar.with_name("DESINSTALAR.bat"))
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(foto(self.jogo), ORIGINAL)


if __name__ == "__main__":
    unittest.main()
