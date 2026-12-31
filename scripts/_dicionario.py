"""Dicionário de adaptação: ler, conferir o formato e achar verbetes num texto. Formato: glossaries/README.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

GERAL = Path(__file__).resolve().parent.parent / "glossaries" / "geral"
OBRIGATORIOS = ("expressao", "sentido", "contexto", "opcoes", "manter_original")
# Escritas sem espaço entre palavras: procura o trecho direto.
SEM_ESPACOS = re.compile("[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def _texto(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def conferir(dados) -> list[str]:
    """Lista de problemas de formato; vazia quando está tudo certo."""
    if not isinstance(dados, dict):
        return ["o arquivo precisa ser um objeto com origem, idioma e verbetes"]
    erros = [f"falta '{c}'" for c in ("origem", "idioma") if not _texto(dados.get(c))]
    verbetes = dados.get("verbetes")
    if not isinstance(verbetes, list):
        return erros + ["'verbetes' precisa ser uma lista"]
    vistos = set()
    for n, v in enumerate(verbetes, 1):
        if not isinstance(v, dict):
            erros.append(f"verbete {n}: precisa ser um objeto")
            continue
        nome = f"verbete {n} ({v.get('expressao', '?')})"
        for c in OBRIGATORIOS:
            if c != "opcoes" and not _texto(v.get(c)):
                erros.append(f"{nome}: falta '{c}'")
        opcoes = v.get("opcoes")
        if not isinstance(opcoes, list) or not opcoes or not all(
                isinstance(o, dict) and _texto(o.get("texto")) and _texto(o.get("quando")) for o in opcoes):
            erros.append(f"{nome}: 'opcoes' precisa ser uma lista de {{texto, quando}}")
        formas = v.get("formas", [])
        if not isinstance(formas, list) or not all(map(_texto, formas)):
            erros.append(f"{nome}: 'formas' precisa ser uma lista de textos")
        chave = str(v.get("expressao", "")).casefold()
        if chave in vistos:
            erros.append(f"{nome}: expressão repetida")
        vistos.add(chave)
    return erros


def ler(caminho) -> dict:
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"dicionário {caminho}: JSON inválido ({e})") from e
    problemas = conferir(dados)
    if problemas:
        raise ValueError(f"dicionário {caminho}: " + "; ".join(problemas[:5]))
    return dados


def carregar(origem: str, idioma: str, local=None, geral: Path = GERAL) -> list[dict]:
    """Verbetes do par de idiomas. O dicionário local vence o geral na mesma expressão."""
    par = f"{origem}-{idioma}.json".casefold()
    arquivos = [a for a in sorted(Path(geral).glob("*.json")) if a.name.casefold() == par]
    if local:
        dados = ler(local)
        if (dados["origem"].casefold(), dados["idioma"].casefold()) != (origem.casefold(), idioma.casefold()):
            raise ValueError(f"o dicionário local é de {dados['origem']} para {dados['idioma']}, "
                             f"não de {origem} para {idioma}")
        arquivos.append(Path(local))
    juntos = {}
    for a in arquivos:
        for v in ler(a)["verbetes"]:
            juntos[v["expressao"].casefold()] = v
    return list(juntos.values())


def presentes(verbetes: list[dict], textos: list[str]) -> list[dict]:
    """Só os verbetes cuja expressão (ou outra forma) aparece nos textos."""
    tudo = "\n".join(textos).casefold().replace("’", "'")
    achados = []
    for v in verbetes:
        for forma in [v["expressao"], *v.get("formas", [])]:
            f = forma.casefold().replace("’", "'")
            padrao = re.escape(f)
            if not SEM_ESPACOS.search(f):
                padrao = r"(?<!\w)" + padrao + r"(?!\w)"
            if re.search(padrao, tudo):
                achados.append(v)
                break
    return achados
