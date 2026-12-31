"""O Git não pode rastrear material de jogo nem arquivos de trabalho."""

import shutil
import subprocess
import unittest
from pathlib import Path, PurePosixPath

RAIZ = Path(__file__).resolve().parent.parent
PASTAS = {"receitas-locais", "trabalho", "traducoes"}
EXTENSOES = set("""
    rom iso bin img cue chd cso sfc smc fig nes gb gbc gba nds 3ds cia n64 z64 v64 md5rom gcm wbfs rvz
    nsp xci pbp psx gg sms pce ngp ws apk ipa exe dll msi com scr so dylib jar
    rpa rpy rpyc pak pck wad big dat arc assets bundle wolf lmu ldb lmt rxdata rvdata rvdata2
    bps ips ups xdelta zip 7z rar
""".split())


def proibidos(arquivos):
    return [a for a in arquivos if a and (PurePosixPath(a).parts[0].casefold() in PASTAS
                                          or PurePosixPath(a).suffix[1:].casefold() in EXTENSOES)]


class Repositorio(unittest.TestCase):
    def test_a_regra_pega_o_que_deve(self):
        ruins = ["trabalho/x/a.json", "receitas-locais/r.md", "tests/jogo.GBA", "a/b.exe", "x.rpyc"]
        self.assertEqual(proibidos(ruins + ["scripts/patch.py", "README.md"]), ruins)

    def test_nada_proibido_rastreado(self):
        if not shutil.which("git") or not (RAIZ / ".git").exists():
            self.skipTest("sem repositório Git (cópia em zip)")
        saida = subprocess.run(["git", "-C", str(RAIZ), "ls-files", "-z"], capture_output=True, check=True)
        self.assertEqual(proibidos(saida.stdout.decode("utf-8", "replace").split("\0")), [])


if __name__ == "__main__":
    unittest.main()
