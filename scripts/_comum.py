"""Partes compartilhadas pelos scripts. Só biblioteca padrão."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SAIDA_OK = 0
SAIDA_PROBLEMAS = 1
SAIDA_USO = 2
SAIDA_ANTICHEAT = 3


def preparar_saida() -> None:
    """Garante UTF-8 no terminal do Windows, sem quebrar com nomes estranhos."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError):
            pass


_ERROS_PT = (
    (r"the following arguments are required: ", "faltou informar: "),
    (r"unrecognized arguments: ", "opção desconhecida: "),
    (r"invalid choice: (.+?) \(choose from (.+)\)", r"valor inválido: \1 (use um destes: \2)"),
    (r"invalid \w+ value: ", "valor inválido: "),
    (r"expected one argument", "precisa de um valor"),
    (r"expected at least one argument", "precisa de pelo menos um valor"),
    (r"^argument ", "opção "),
)


class Argumentos(argparse.ArgumentParser):
    """ArgumentParser com ajuda e erros em português."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("formatter_class", argparse.RawDescriptionHelpFormatter)
        kwargs["add_help"] = False
        super().__init__(*args, **kwargs)
        self._positionals.title = "o que informar"
        self._optionals.title = "opções"
        self.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")

    def format_usage(self):
        return super().format_usage().replace("usage:", "uso:", 1)

    def format_help(self):
        return super().format_help().replace("usage:", "uso:", 1)

    def error(self, message):
        for padrao, troca in _ERROS_PT:
            message = re.sub(padrao, troca, message)
        self.exit(SAIDA_USO, f"Erro: {message}\nVeja como usar com --help.\n")


def erro(mensagem: str) -> None:
    print(f"Erro: {mensagem}", file=sys.stderr)


def tamanho_legivel(n: float) -> str:
    for unidade in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unidade == "GB":
            texto = f"{n:.0f}" if unidade == "bytes" else f"{n:.1f}".replace(".", ",")
            return f"{texto} {unidade}"
        n /= 1024
    return str(n)


def ler_dados(caminho):
    """Lê JSON (lista ou objeto) ou JSONL (uma linha por item)."""
    bruto = Path(caminho).read_text(encoding="utf-8-sig")
    try:
        dados = json.loads(bruto)
    except ValueError:
        dados = [json.loads(x) for x in bruto.split("\n") if x.strip()]
    if not isinstance(dados, (list, dict)):
        raise ValueError(f"{caminho}: esperava JSON (lista ou objeto) ou JSONL")
    return dados
