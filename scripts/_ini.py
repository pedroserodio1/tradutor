"""Troca uma chave em arquivo INI sem mexer no resto (codificação, linhas, comentários).

instalador/instalar.ps1 tem a mesma lógica: mude os dois juntos.
"""

from __future__ import annotations

import re

_LINHAS = re.compile(r"[^\r\n]*(?:\r\n|\n|\r)|[^\r\n]+")
_SECAO = re.compile(r"^[ \t]*\[([^\]]*)\]")
_CHAVE = re.compile(r"^([ \t]*)([^;#=\[\s][^=]*?)([ \t]*=[ \t]*)(.*)$")
_BOMS = ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))


class ErroIni(Exception):
    pass


def _abrir(dados: bytes) -> tuple[bytes, str, str]:
    for bom, cod in _BOMS:
        if dados.startswith(bom):
            try:
                return bom, cod, dados[len(bom):].decode(cod)
            except UnicodeDecodeError as e:
                raise ErroIni("arquivo de configuração ilegível") from e
    try:
        return b"", "utf-8", dados.decode("utf-8")
    except UnicodeDecodeError:
        return b"", "latin-1", dados.decode("latin-1")


def _separar(linha: str) -> tuple[str, str]:
    corpo = linha.rstrip("\r\n")
    return corpo, linha[len(corpo):]


def _localizar(linhas: list[str], secao: str, chave: str) -> tuple[int, int]:
    """(índice da chave ou -1, onde inserir ou -1 se a seção não existe)."""
    dentro, inserir = secao == "", 0 if secao == "" else -1
    for i, linha in enumerate(linhas):
        corpo = _separar(linha)[0]
        m = _SECAO.match(corpo)
        if m:
            if dentro:
                break
            dentro = secao != "" and m.group(1).strip().lower() == secao.lower()
            if dentro:
                inserir = i + 1
            continue
        if not dentro:
            continue
        if corpo.strip():
            inserir = i + 1
        m = _CHAVE.match(corpo)
        if m and m.group(2).lower() == chave.lower():
            return i, inserir
    return -1, inserir


def ler(dados: bytes, secao: str, chave: str) -> str | None:
    linhas = _LINHAS.findall(_abrir(dados)[2])
    i = _localizar(linhas, secao, chave)[0]
    return None if i < 0 else _CHAVE.match(_separar(linhas[i])[0]).group(4)


def trocar(dados: bytes, secao: str, chave: str, valor: str | None) -> bytes:
    """Troca ou cria a chave. Com valor None, apaga a linha."""
    bom, cod, texto = _abrir(dados)
    linhas = _LINHAS.findall(texto)
    quebra = "\r\n" if "\r\n" in texto or "\n" not in texto else "\n"
    i, inserir = _localizar(linhas, secao, chave)
    if i >= 0 and valor is None:
        del linhas[i]
    elif i >= 0:
        corpo, fim = _separar(linhas[i])
        m = _CHAVE.match(corpo)
        linhas[i] = m.group(1) + m.group(2) + m.group(3) + valor + fim
    elif valor is not None:
        novas = [f"{chave}={valor}{quebra}"]
        if inserir < 0:
            inserir = len(linhas)
            novas.insert(0, f"[{secao}]{quebra}")
        if inserir > 0 and not _separar(linhas[inserir - 1])[1]:
            linhas[inserir - 1] += quebra
        linhas[inserir:inserir] = novas
    try:
        return bom + "".join(linhas).encode(cod)
    except UnicodeEncodeError as e:
        raise ErroIni("o valor novo não cabe na codificação do arquivo de configuração") from e
