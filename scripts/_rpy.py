"""Confere se um .rpy (Ren'Py) tem só tradução, sem código.

O Ren'Py executa .rpy como script. O pacote de patch não pode levar código,
então só passam: comentários, blocos `translate` com textos e falas, e a linha
que define config.language. instalador/instalar.ps1 tem a mesma lógica: mude os
dois juntos.
"""

from __future__ import annotations

import re

TEXTO = r'"(?:[^"\\]|\\.)*"'
NOME = r"[A-Za-z_][A-Za-z0-9_]*"

_CONTROLE = re.compile(r"[\x00-\x09\x0b-\x1f\x7f\x85\u2028\u2029]")
_VAZIA = re.compile(r"^ *(#.*)?$")
_IDIOMA = re.compile(rf'^define config\.language = ({TEXTO}|None) *(#.*)?$')
_BLOCO = re.compile(rf"^translate {NOME} ({NOME}(?:\.{NOME})*) *: *(#.*)?$")
_PAR = re.compile(rf"^ +(old|new) ({TEXTO}) *(#.*)?$")
_FALA = re.compile(rf"^ +(?:({NOME}(?:\.{NOME})*)((?: +-?{NOME})*) +)?({TEXTO})(?: +nointeract)?(?: +with +{NOME})? *(#.*)?$")
_SOLTAS = re.compile(rf"^ +(pass|nvl clear|voice sustain|voice {TEXTO}) *(#.*)?$")
# Variável simples: [nome], [obj.campo], [lista[0]], com !t e formato. Nada de expressão ou chamada.
_VARIAVEL = re.compile(rf"^{NOME}(?:\.{NOME}|\[[A-Za-z0-9_]+\])*(?:![a-z]+)?(?::[A-Za-z0-9_.,<>^+-]*)?$")
_COMANDOS = frozenset(
    "python init label jump call return if elif else while for show scene hide with play queue stop pause image "
    "define default screen style transform menu translate window nvl voice early rpy testcase camera layeredimage "
    "import from old new on at add use expression renpy input extend_python".split())


def _variaveis_simples(texto: str) -> bool:
    """O Ren'Py calcula o que está entre colchetes: só aceita nomes de variável."""
    t = texto.replace("[[", "")
    i = 0
    while (i := t.find("[", i)) >= 0:
        nivel, j = 0, i
        while j < len(t):
            nivel += (t[j] == "[") - (t[j] == "]")
            if nivel == 0:
                break
            j += 1
        if nivel or not _VARIAVEL.match(t[i + 1:j]):
            return False
        i = j + 1
    return True


def motivo_de_recusa(dados: bytes) -> str:
    """Texto vazio se o arquivo só tem tradução; senão, a linha e o motivo."""
    try:
        texto = dados.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return "não está em UTF-8"
    bloco = ""
    for n, linha in enumerate(texto.split("\n"), 1):
        if _CONTROLE.search(linha):
            return f"linha {n}: caractere de controle"
        if _VAZIA.match(linha):
            continue
        if not linha.startswith(" "):
            m = _BLOCO.match(linha)
            if m and m.group(1) not in ("python", "style"):
                bloco = "textos" if m.group(1) == "strings" else "falas"
                continue
            if _IDIOMA.match(linha):
                bloco = ""
                continue
            return f"linha {n}: só são aceitos blocos translate e config.language"
        if bloco == "textos":
            m = _PAR.match(linha)
            if not m:
                return f"linha {n}: esperava old ou new"
            if m.group(1) == "new" and not _variaveis_simples(m.group(2)):
                return f"linha {n}: expressão entre colchetes"
        elif bloco == "falas":
            if _SOLTAS.match(linha):
                continue
            m = _FALA.match(linha)
            if not m or m.group(1) in _COMANDOS:
                return f"linha {n}: não é uma fala"
            if not _variaveis_simples(m.group(3)):
                return f"linha {n}: expressão entre colchetes"
        else:
            return f"linha {n}: texto fora de um bloco"
    return ""
